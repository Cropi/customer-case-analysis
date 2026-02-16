import gspread
import logging
import os
import time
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
        if not service_account_path or not os.path.exists(service_account_path):
            raise ValueError(f"Service account file not found at: {service_account_path}")

        try:
            self.gc = gspread.service_account(filename=service_account_path)
            self.sh = self.gc.open(spreadsheet_name)
            # Access the worksheet by name
            self.worksheet = self.sh.worksheet(worksheet_name)
            logger.info(f"Connected to Google Sheet: {spreadsheet_name} -> {worksheet_name}")
            
            # Ensure Reason column (index 1) is wider
            self._set_column_width(1, 200)

        except Exception as e:
            logger.error(f"Failed to connect to Google Sheets: {e}")
            raise

    def case_exists(self, case_number: str) -> bool:
        """
        Checks if a case number already exists in the Case Number column (column 3).

        Args:
            case_number (str): The case number to check.

        Returns:
            bool: True if the case number exists, False otherwise.
        """
        try:
            existing_cases = self.worksheet.col_values(3)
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
            values = self.worksheet.col_values(3)
            return set(str(v) for v in values)
        except Exception as e:
            logger.error(f"Failed to retrieve existing case numbers: {e}")
            return set()

    def ensure_headers(self):
        """
        Ensures that the worksheet has the correct headers if it is empty.
        """
        if not self.worksheet.row_values(1):
            headers = [
                "Component",
                "Reason",
                "Case Number",
                "SBR Group",
                "Summary",
                "Product",
                "Version",
                "Jiras",
                "Tags"
            ]
            self.worksheet.append_row(headers)
            self.worksheet.freeze(rows=1)

    def _format_jiras(self, jiras: Any) -> str:
        """Format Jiras with hyperlinks."""
        # Normalize to list
        if not isinstance(jiras, list):
            jiras = [jiras] if jiras else []

        keys = []
        for j in jiras:
            # Extract key - try common fields if it's a dict
            key = str(j)
            if isinstance(j, dict):
                # prioritize 'key', then 'id', then values
                key = j.get('key') or j.get('id') or j.get('issue_key') or str(j)
            
            if key and key.strip():
                 keys.append(key.strip())
        
        # Remove duplicates while preserving order
        keys = list(dict.fromkeys(keys))

        if not keys:
            return ""

        if len(keys) == 1:
            key = keys[0]
            url = f"https://issues.redhat.com/browse/{key}"
            safe_key = key.replace('"', '""')
            return f'=HYPERLINK("{url}", "{safe_key}")'
        else:
            # Multiple keys: create distinct links is tricky in one cell formula,
            # so we create a JQL link to searching all of them.
            label = ", ".join(keys)
            safe_label = label.replace('"', '""')
            jql_keys = ",".join(keys)
            url = f"https://issues.redhat.com/issues/?jql=key%20in%20({jql_keys})"
            return f'=HYPERLINK("{url}", "{safe_label}")'

    def _format_tags(self, tags: Any) -> str:
        """Format tags as a comma-separated string."""
        if isinstance(tags, list):
            return ", ".join([str(t) for t in tags])
        return str(tags) if tags else ""

    def _create_row_from_case(self, case_data: Dict[str, Any]) -> List[Any]:
        """
        Helper method to create a row for the spreadsheet from case data.

        Args:
            case_data (Dict): The dictionary containing case data with analysis results.

        Returns:
            List: A list of values representing a row in the spreadsheet.
        """
        case_number = case_data.get('caseNumber', '')
        case_link = f'=HYPERLINK("https://access.redhat.com/support/cases/#/case/{case_number}", "{case_number}")'

        jiras_str = self._format_jiras(case_data.get('jiras', []))
        tags_str = self._format_tags(case_data.get('tags', []))

        row = [
            case_data.get('component', 'unknown'),
            case_data.get('reason', 'unknown'),
            case_link,
            case_data.get('sbrGroup', ''),
            case_data.get('summary', ''),
            case_data.get('product', ''),
            case_data.get('version', ''),
            jiras_str,
            tags_str
        ]

        return row

    def _set_column_width(self, col_index: int, width: int):
        """
        Sets the width of a specific column based on 0-based index.
        """
        requests = [{
            "updateDimensionProperties": {
                "range": {
                    "sheetId": self.worksheet.id,
                    "dimension": "COLUMNS",
                    "startIndex": col_index,
                    "endIndex": col_index + 1
                },
                "properties": {
                    "pixelSize": width
                },
                "fields": "pixelSize"
            }
        }]
        
        try:
            self.sh.batch_update({'requests': requests})
        except Exception as e:
            logger.warning(f"Failed to set column width: {e}")

    def _set_row_height(self, start_index: int, end_index: int, height: int = 35):
        """
        Sets the row height for the specified range of rows using batch_update.
        start_index: 0-based start row index (inclusive)
        end_index: 0-based end row index (exclusive)
        """
        requests = [{
            "updateDimensionProperties": {
                "range": {
                    "sheetId": self.worksheet.id,
                    "dimension": "ROWS",
                    "startIndex": start_index,
                    "endIndex": end_index
                },
                "properties": {
                    "pixelSize": height
                },
                "fields": "pixelSize"
            }
        }]
        
        try:
            self.sh.batch_update({'requests': requests})
        except Exception as e:
            logger.warning(f"Failed to set row height: {e}")

    def write_analysis(self, case_data: Dict[str, Any]):
        """
        Writes the case analysis to the Google Sheet.

        Args:
            case_data (Dict): The dictionary containing case data and analysis results.
        """
        try:
            self.ensure_headers()
            
            # Determine insertion point (0-based index)
            start_index = len(self.worksheet.col_values(3))
            
            row = self._create_row_from_case(case_data)
            self.worksheet.append_row(row, value_input_option='USER_ENTERED')
            
            # Reset row height for the newly added row
            self._set_row_height(start_index, start_index + 1)
            
            logger.info(f"Successfully wrote case {case_data.get('caseNumber')} to sheet.")
            time.sleep(1)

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
            
            # Determine insertion point
            start_index = len(self.worksheet.col_values(3))
            
            rows = [self._create_row_from_case(case_data) for case_data in case_data_list]
            self.worksheet.append_rows(rows, value_input_option='USER_ENTERED')
            
            # Reset row height for the newly added rows
            self._set_row_height(start_index, start_index + len(rows))
            
            logger.info(f"Successfully batch wrote {len(rows)} cases to sheet.")
            time.sleep(1)

        except Exception as e:
            logger.error(f"Failed to batch write to sheet: {e}")
            raise
