import logging
import requests
import json
import sys
from typing import Dict, Any

logger = logging.getLogger(__name__)

class LocalAnalyzer:
    def __init__(self):
        try:
            response = requests.get("http://localhost:11434")
            if response.status_code != 200:
                logger.error("Ollama server is not running or returned non-200 status.")
                sys.exit(1)
            logger.info("Successfully connected to Ollama server.")
        except requests.exceptions.ConnectionError:
            logger.error("Could not connect to Ollama server at localhost:11434. Please ensure it is running.")
            sys.exit(1)

    @property
    def system_instruction(self) -> str:
        return """
        You are an expert Red Hat Enterprise Linux (RHEL) Support Analyzer.
        
        Your task is to analyze the provided support case content (Description and Comments) to identify the affected technical component and explain the core issue.
        
        Output must be a valid JSON object with the following fields:
        1. "component": The specific RHEL component involved (e.g., systemd, fapolicyd, kernel, sudo, NetworkManager, sssd, glibc, coreutils, util-linux, dnf, rpm, subscription-manager, SElinux, podman). Ideally one component, but return a space-separated list if multiple are involved. If unknown, use 'unknown'.
        2. "explanation": A 2-4 sentence explanation of the technical problem and what was the root cause, based on the provided information.
        3. "reason": The broad category of the issue (e.g., 'config_error', 'bug_product', 'doc_issue', 'environment', 'other').
        """

    def _preprocess_case_data(self, case_data: Dict[str, Any]) -> Dict[str, str]:
        """
        Preprocess case data and extract relevant info.
        
        Args:
            case_data (Dict): The case data dictionary.
            
        Returns:
            Dict: Dictionary with preprocessed strings.
        """
        summary = case_data.get('summary', 'N/A')
        case_summary = case_data.get('caseSummary', 'N/A')
        description = case_data.get('description', 'N/A')
        comments = case_data.get('comments', [])
        
        comments_str = ""
        if isinstance(comments, list):
             # Extract comment_body from the first 5 comments (assuming they are sorted most recent first)
             recent_comments = comments[:5]
             comments_str = "\n".join(str(c.get('comment_body', '')) for c in recent_comments if isinstance(c, dict))
        else:
             comments_str = str(comments)

        return {
            "summary": summary,
            "case_summary": case_summary,
            "description": description,
            "comments": comments_str
        }

    def _create_prompt(self, preprocessed_data: Dict[str, str]) -> str:
        case_summary = preprocessed_data.get('case_summary', 'N/A')
        
        if case_summary and case_summary != 'N/A' and case_summary.strip():
            return f"""
Analyze the following RHEL support case to identify the affected component and explain the problem.

SUMMARY:
{preprocessed_data['summary']}

CASE SUMMARY:
{preprocessed_data['case_summary']}
"""
        else:
            return f"""
Analyze the following RHEL support case to identify the affected component and explain the problem.

SUMMARY:
{preprocessed_data['summary']}

DESCRIPTION:
{preprocessed_data['description']}

COMMENTS (Technical interaction):
{preprocessed_data['comments']}
"""

    def analyze_case(self, case_data: Dict[str, Any]) -> Dict[str, Any]:
        preprocessed = self._preprocess_case_data(case_data)
        
        payload = {
            "model": "llama3.1",
            "system": self.system_instruction,
            "prompt": self._create_prompt(preprocessed),
            "format": "json",
            "stream": False
        }
        
        print(f"DEBUG PAYLOAD:\n{json.dumps(payload, indent=2)}\n")
        
        try:
            logger.info("Sending case data to local Ollama (llama3)...")
            response = requests.post("http://localhost:11434/api/generate", json=payload)
            
            # Ollama returns the result inside a 'response' key as a string
            raw_response = response.json().get("response")
            return json.loads(raw_response)
        except Exception as e:
            logger.error(f"Error calling local Ollama API: {e}")
            return {
                "component": "error",
                "reason": "api_error",
                "details": str(e)
            }
