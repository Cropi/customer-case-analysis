import gspread
import logging
from typing import Dict, Any

logger = logging.getLogger(__name__)

class SheetWriter:
    def __init__(self, service_account_path: str, spreadsheet_name: str = "RHEL Case Analysis Report"):
        """
        Initialize the Google Sheet Writer.

        Args:
            service_account_path (str): Path to the service account JSON file.
            spreadsheet_name (str): The name of the spreadsheet to open.
        """
        try:
            self.gc = gspread.service_account(filename=service_account_path)
            self.sh = self.gc.open(spreadsheet_name)
            self.worksheet = self.sh.sheet1  # Assuming writing to the first sheet
            logger.info(f"Connected to Google Sheet: {spreadsheet_name}")
        except Exception as e:
            logger.error(f"Failed to connect to Google Sheets: {e}")
            raise

    def write_analysis(self, case_data: Dict[str, Any]):
        """
        Writes the case analysis to the Google Sheet.

        Args:
            case_data (Dict): The dictionary containing case data and analysis results.
        """
        try:
            analysis = case_data.get('analysis', {})
            
            # Fields:
            # 1. The customer case number
            # 2. Summary field
            # 3. analysis.component
            # 4. analysis.reason
            # 5. analysis.explanation
            # 6. Was there a jira ticket for engineering created?
            # 7. product
            # 8. productVersion
            
            has_jiras = "Yes" if case_data.get('jiras') else "No"
            
            row = [
                case_data.get('caseNumber', ''),
                case_data.get('summary', ''),
                analysis.get('component', ''),
                analysis.get('reason', ''),
                analysis.get('explanation', ''),
                has_jiras,
                case_data.get('product', ''),
                case_data.get('version', '')
            ]

            self.worksheet.append_row(row)
            logger.info(f"Successfully wrote case {case_data.get('caseNumber')} to sheet.")

        except Exception as e:
            logger.error(f"Failed to write to sheet: {e}")
            raise
