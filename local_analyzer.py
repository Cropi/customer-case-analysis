import logging
import requests
import json
import sys
from typing import Dict, Any, List

logger = logging.getLogger(__name__)

SYSTEM_INSTRUCTION = """You are an expert Red Hat Enterprise Linux (RHEL) Support Analyzer.

Analyze the provided support case to identify the affected RHEL component and the reason for the issue.

Output must be a valid JSON object with exactly two fields:
1. "component": The specific RHEL component involved (e.g., systemd, fapolicyd, kernel, sudo, NetworkManager, sssd, glibc, coreutils, util-linux, dnf, rpm, subscription-manager, SElinux, podman). Ideally one component, but return a comma-separated list if multiple are involved. If unknown, use "unknown".
2. "reason": The broad category of the issue. Must be one of: config_error, bug_product, doc_issue, environment, other."""


class LocalAnalyzer:
    def __init__(self, model: str = "llama3.1", port: int = 11434):
        self.model = model
        self.base_url = f"http://localhost:{port}"

        try:
            response = requests.get(self.base_url)
            if response.status_code != 200:
                logger.error("Ollama server is not running or returned non-200 status.")
                sys.exit(1)
            logger.info(f"Connected to Ollama server at port {port}, using model '{model}'.")
        except requests.exceptions.ConnectionError:
            logger.error(f"Could not connect to Ollama server at localhost:{port}. Please ensure it is running.")
            sys.exit(1)

    def _format_comments(self, comments: Any) -> str:
        if not isinstance(comments, list):
            return str(comments) if comments else ""
        bodies = []
        for c in comments:
            if isinstance(c, dict):
                body = c.get('comment_body', '')
            else:
                body = getattr(c, 'comment_body', str(c))
            if body:
                bodies.append(str(body))
        return "\n---\n".join(bodies)

    def _create_prompt(self, case_data: Dict[str, Any]) -> str:
        summary = case_data.get('summary', '') or ''
        description = case_data.get('description', '') or ''
        comments_str = self._format_comments(case_data.get('comments', []))

        return f"""Analyze the following RHEL support case.

SUMMARY:
{summary}

DESCRIPTION:
{description}

COMMENTS:
{comments_str}"""

    def analyze_case(self, case_data: Dict[str, Any]) -> Dict[str, Any]:
        payload = {
            "model": self.model,
            "system": SYSTEM_INSTRUCTION,
            "prompt": self._create_prompt(case_data),
            "format": "json",
            "stream": False
        }

        try:
            logger.info(f"Sending case data to Ollama ({self.model})...")
            response = requests.post(f"{self.base_url}/api/generate", json=payload)
            raw_response = response.json().get("response")
            return json.loads(raw_response)
        except Exception as e:
            logger.error(f"Error calling local Ollama API: {e}")
            return {"component": "error", "reason": "api_error"}
