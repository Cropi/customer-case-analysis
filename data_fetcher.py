import os
import logging
import json
from typing import Dict, Optional, List, Any
from hydra import HydraApi, RedHatSSOAuth, throw_if_no_token  # type: ignore
from hydra.sso import get_offline_token

logger = logging.getLogger(__name__)

class CaseFetcher:
    def __init__(self, token_file_path: str):
        """
        Initialize the CaseFetcher with Red Hat Offline Token from a file.
        
        Args:
            token_file_path (str): Path to the file containing the Red Hat SSO Offline Token.
        """
        if not token_file_path or not os.path.exists(token_file_path):
            raise ValueError(f"Token file not found at: {token_file_path}")

        try:
            with open(token_file_path, 'r') as f:
                offline_token = f.read().strip()
        except IOError as e:
            raise ValueError(f"Could not read token file: {e}")

        try:
            # Exchange offline token for access token
            jwt = get_offline_token(offline_token)
            
            # Validation
            throw_if_no_token(jwt)
            
            # Extract access token
            access_token = jwt.get("access_token")
            
            # Initialize Authentication
            auth = RedHatSSOAuth(access_token)
            
            # Initialize API
            self.api = HydraApi(auth=auth)
            
        except Exception as e:
            logger.error(f"Failed to initialize HydraApi: {e}")
            raise ConnectionError(f"Authentication failure or connection error: {e}")

    def fetch_cases(self, start_date: str, end_date: str, product: str) -> List[str]:
        """
        Fetch cases created between start_date and end_date.
        
        Args:
            start_date (str): Start date (YYYY-MM-DD).
            end_date (str): End date (YYYY-MM-DD).
            product (str): Product to filter by.
            
        Returns:
            List[str]: List of case numbers.
        """
        logger.info(f"Fetching cases from {start_date} to {end_date} (product: {product})...")
        try:
            # Format dates for Solr: [YYYY-MM-DDTHH:MM:SSZ TO YYYY-MM-DDTHH:MM:SSZ]
            # Assuming inputs are YYYY-MM-DD
            solr_start = f"{start_date}T00:00:00Z"
            solr_end = f"{end_date}T23:59:59Z"

            all_case_numbers = []
            start = 0
            rows = 500

            while True:
                parameters = {
                    "fl": ["case_number"],
                    "start": start,
                    "rows": rows,
                    "case_createdDate": f'[{solr_start} TO {solr_end}]',
                    "case_product": [product],
                    "case_language": ["en"]
                }
                
                logger.info(f"Fetching batch starting at offset {start}...")
                response = self.api.search_cases(**parameters)
                
                # Extract case numbers from the response structure
                docs = response.get("response", {}).get("docs", [])
                
                if not docs:
                    break

                batch_count = 0
                for doc in docs:
                    cn = doc.get("case_number")
                    if cn:
                        all_case_numbers.append(cn)
                        batch_count += 1
                        
                # If we received fewer rows than requested, we've reached the end
                if len(docs) < rows:
                    break
                    
                start += rows

            return all_case_numbers
                
        except Exception as e:
            logger.error(f"Failed to fetch cases: {e}")
            return []

    def _extract_case_data(self, case, comments=None, jiras=None) -> Dict:
        """
        Extract relevant fields from a raw case object.
        
        Args:
            case: The raw case object returned by pyhydra.
            comments: The list of comments for the case.
            jiras: The list of Jiras for the case.
            
        Returns:
            Dict: Extracted case data.
        """
        # Note: These field accessors are assumptions based on common API structures.
        # They may need adjustment based on the actual pyhydra case object structure.
        return {
            "status": getattr(case, 'status', None) or case.get('status'),
            "product": getattr(case, 'product', None) or case.get('product'),
            "version": getattr(case, 'version', None) or case.get('version'),
            "caseType": getattr(case, 'caseType', None) or case.get('caseType'),
            "caseNumber": getattr(case, 'caseNumber', None) or case.get('caseNumber'),
            "isClosed": getattr(case, 'isClosed', None) or case.get('isClosed'),
            "summary": getattr(case, 'summary', None) or case.get('summary'),
            "caseSummary": getattr(case, 'caseSummary', None) or case.get('caseSummary'),
            "sbrGroup": getattr(case, 'sbrGroup', None) or case.get('sbrGroup'),
            "description": getattr(case, 'description', None) or case.get('description'),
            "tags": getattr(case, 'tags', None) or case.get('tags'),
            "comments": comments,
            "jiras": jiras
        }

    def fetch_single_case(self, case_number: str) -> Optional[Dict]:
        """
        Fetch a specific case by its ID.
        
        Args:
            case_number (str): The case number to fetch.
            
        Returns:
            Dict: processed case data or None if not found/error.
        """
        try:
            logger.info(f"Fetching case {case_number}...")
            # specific method name 'get_case' is assumed
            case = self.api.get_case_details(case_number)
            # print(f"{json.dumps(case, indent=2, default=str)}\n")
            # print(getattr(case, 'sbrGroup', None) or case.get('sbrGroup'))
            # return None
            
            if not case:
                logger.warning(f"Case {case_number} not found.")
                return None
            # Fetch comments separately as requested
            try:
                comments = self.api.get_case_comments(case_number, include_bug_comments=True)
            except Exception as e:
                logger.warning(f"Could not fetch comments for case {case_number}: {e}")
                comments = []

            # Fetch external trackers (Jiras)
            try:
                jiras = self.api.get_case_jiras(case_number)
            except Exception as e:
                logger.warning(f"Could not fetch jiras for case {case_number}: {e}")
                jiras = []

            return self._extract_case_data(case, comments, jiras)
        
        except Exception as e:
            logger.error(f"Error fetching case {case_number}: {e}")
            return None