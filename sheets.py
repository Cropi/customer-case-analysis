import gspread
import logging
from typing import Dict, Any, List

logger = logging.getLogger(__name__)

class SheetWriter:
    def __init__(self, service_account_path: str, spreadsheet_name: str = "RHEL Case Analysis Report", worksheet_name: str = "llama3"):
        """
        Initialize the Google Sheet Writer.

        Args:
            service_account_path (str): Path to the service account JSON file.
            spreadsheet_name (str): The name of the spreadsheet to open.
            worksheet_name (str): The name of the worksheet to open.
        """
        try:
            self.gc = gspread.service_account(filename=service_account_path)
            self.sh = self.gc.open(spreadsheet_name)
            # Access the worksheet by name
            self.worksheet = self.sh.worksheet(worksheet_name)
            logger.info(f"Connected to Google Sheet: {spreadsheet_name} -> {worksheet_name}")
        except Exception as e:
            logger.error(f"Failed to connect to Google Sheets: {e}")
            raise

    def case_exists(self, case_number: str) -> bool:
        """
        Checks if a case number already exists in the first column of the worksheet.

        Args:
            case_number (str): The case number to check.

        Returns:
            bool: True if the case number exists, False otherwise.
        """
        try:
            # Get all values from the first column (Case Number column)
            existing_cases = self.worksheet.col_values(1)
            return str(case_number) in existing_cases
        except Exception as e:
            logger.error(f"Failed to check if case exists: {e}")
            return False

    def get_existing_case_numbers(self) -> set:
        """
        Retrieves all case numbers currently in the spreadsheet.

        Returns:
            set: A set of case numbers (strings).
        """
        try:
            # Get all values from the first column.
            # col_values(1) returns the entire column including the header.
            # We assume header is first, so we might get "Case Number" in the set, which is fine as it won't match a digit-only case number.
            values = self.worksheet.col_values(1)
            return set(str(v) for v in values)
        except Exception as e:
            logger.error(f"Failed to retrieve existing case numbers: {e}")
            return set()

    def ensure_headers(self):
        """
        Ensures that the worksheet has the correct headers if it is empty.
        """
        # If this is the first row, add headers
        if not self.worksheet.row_values(1):
            headers = [
                "Case Number",
                "Summary",
                "Component",
                "Reason",
                "Explanation",
                "Jira Ticket?",
                "Product",
                "Version"
            ]
            self.worksheet.append_row(headers)

    def _create_row_from_case(self, case_data: Dict[str, Any]) -> List[Any]:
        """
        Helper method to create a row for the spreadsheet from case data.
        
        Args:
            case_data (Dict): The dictionary containing case data and analysis results.
            
        Returns:
            List: A list of values representing a row in the spreadsheet.
        """
        analysis = case_data.get('analysis', {})
        has_jiras = "Yes" if case_data.get('jiras') else "No"
        case_number = case_data.get('caseNumber', '')
        case_link = f'=HYPERLINK("https://access.redhat.com/support/cases/#/case/{case_number}", "{case_number}")'

        return [
            case_link,
            case_data.get('summary', ''),
            analysis.get('component', ''),
            analysis.get('reason', ''),
            analysis.get('explanation', ''),
            has_jiras,
            case_data.get('product', ''),
            case_data.get('version', '')
        ]

    def write_analysis(self, case_data: Dict[str, Any]):
        """
        Writes the case analysis to the Google Sheet.

        Args:
            case_data (Dict): The dictionary containing case data and analysis results.
        """
        try:
            self.ensure_headers()
            row = self._create_row_from_case(case_data)

            self.worksheet.append_row(row, value_input_option='USER_ENTERED')
            logger.info(f"Successfully wrote case {case_data.get('caseNumber')} to sheet.")

        except Exception as e:
            logger.error(f"Failed to write to sheet: {e}")
            raise

    def batch_write_analysis(self, case_data_list: List[Dict[str, Any]]):
        """
        Writes a batch of case analyses to the Google Sheet.

        Args:
            case_data_list (List[Dict]): A list of dictionaries containing case data and analysis results.
        """
        if not case_data_list:
            return

        try:
            self.ensure_headers()
            rows = [self._create_row_from_case(case_data) for case_data in case_data_list]

            self.worksheet.append_rows(rows, value_input_option='USER_ENTERED')
            logger.info(f"Successfully batch wrote {len(rows)} cases to sheet.")

        except Exception as e:
            logger.error(f"Failed to batch write to sheet: {e}")
            raise
