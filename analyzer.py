from google import genai
from pydantic import BaseModel, Field
import logging
import json
import os
from typing import Dict, Any, Optional, Literal

logger = logging.getLogger(__name__)

class AnalysisResult(BaseModel):
    component: str = Field(description="The specific RHEL component involved (e.g., systemd, fapolicyd, kernel). If unknown, use 'unknown'.")
    reason: Literal[
        "doc_missing",       # No docs exist for this
        "doc_incomplete",    # Docs exist but lack specific details for this environment/version
        "doc_misleading",    # Docs are wrong or contradictory
        "doc_ignored",       # Customer did not search or read the docs (standard "how-to" issue)
        "doc_misunderstood", # Customer read the docs, tried, but was confused by complexity
        "bug_product",       # Defect in code
        "rfe",               # New feature request
        "config_error",      # User error not related to documentation quality
        "environment",       # Issues with hardware/network/cloud provider
        "other"
    ] = Field(description="The precise underlying root cause category for the case.")
    new_reason_suggestion: Optional[str] = Field(description="If reason is 'other', suggest a new short category label (snake_case). Otherwise null.")
    explanation: str = Field(description="A 2-3 sentence explanation citing specific evidence from the case summary or comments that supports the chosen component and reason.")

class GeminiAnalyzer:
    def __init__(self, api_key_path: str):
        """
        Initialize the Gemini Analyzer.
        
        Args:
            api_key_path (str): Path to the file containing Google Gemini API Key.
        """
        
        if not api_key_path or not os.path.exists(api_key_path):
             raise ValueError(f"API Key file not found at: {api_key_path}")
        
        try:
            with open(api_key_path, 'r') as f:
                self.api_key = f.read().strip()

            self.client = genai.Client(api_key=self.api_key)
            logger.info("Successfully initialized Gemini Analyzer.")
        except Exception as e:
            logger.error(f"Failed to configure Gemini API: {e}")
            raise

    @property
    def system_instruction(self) -> str:
        return """
        You are a Red Hat Support Case Auditor. Your goal is to identify if a case was preventable.
        
        Differentiating Documentation Issues:
        1. 'doc_ignored': Use this if the customer asks a basic question answered in the main product docs, 
           or if the agent simply sends a link and the customer says 'thanks, that worked'.
        2. 'doc_misunderstood': Use this if the customer quotes a doc, or says 'I tried the steps in the portal but...', 
           indicating the documentation exists but is too complex or lacks clarity for their skill level.
        3. 'doc_incomplete': Use this if the customer is doing something advanced (e.g., FIPS mode with a 
           specific third-party plugin) and our docs only cover the basic setup.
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
        description = case_data.get('description', 'N/A')
        comments = case_data.get('comments', [])
        
        comments_str = ""
        if isinstance(comments, list):
             # Simple join of comments
             comments_str = "\n".join(str(c) for c in comments)
        else:
             comments_str = str(comments)

        return {
            "summary": summary,
            "description": description,
            "comments": comments_str
        }

    def _create_prompt(self, preprocessed_data: Dict[str, str]) -> str:
        return f"""
You are an expert Red Hat Enterprise Linux (RHEL) system analyzer.
Analyze the following support case.

Summary: {preprocessed_data['summary']}
Description: {preprocessed_data['description']}
Comments: 
{preprocessed_data['comments']}
"""

    def analyze_case(self, case_data: Dict[str, Any]) -> Dict[str, str]:
        """
        Analyze a case to determine component and reason.
        
        Args:
            case_data (Dict): The case data dictionary.
            
        Returns:
            Dict: A dictionary containing 'component' and 'reason'.
        """
        preprocessed_data = self._preprocess_case_data(case_data)
        prompt = self._create_prompt(preprocessed_data)
        
        try:
             logger.info("Sending case data to Gemini for analysis...")
             
             # Using gemini-2.0-flash as it is a good balance of speed and capability for this task
             # and supports structured output well.
             response = self.client.models.generate_content(
                model="gemini-2.0-flash",
                contents=prompt,
                config={
                    "response_mime_type": "application/json",
                    "response_schema": AnalysisResult,
                    "system_instruction": self.system_instruction
                }
             )
             
             try:
                # The response.text should be a JSON string matching the schema
                result = AnalysisResult.model_validate_json(response.text)
                return result.model_dump()
             except Exception as e:
                 # Fallback if validation fails, though with schema enforcement it shouldn't
                 logger.error(f"Failed to validate response JSON: {e}. Text: {response.text}")
                 return json.loads(response.text)
             
        except Exception as e:
             logger.error(f"Error calling Gemini API: {e}")
             return {
                 "component": "error",
                 "reason": "api_error",
                 "details": str(e)
             }
