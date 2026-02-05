import argparse
import sys
import json
import os
import logging
from typing import Optional
from data_fetcher import CaseFetcher
from local_analyzer import LocalAnalyzer
from sheets import SheetWriter

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

def parse_arguments():
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(description="Root Cause Analysis Tool for Red Hat customer cases.")
    parser.add_argument(
        "--sso-offline-token", 
        required=True, 
        help="Path to the file containing the Red Hat SSO Offline Token"
    )
    parser.add_argument(
        "--gemini-api-key", 
        required=False,
        help="Path to the file containing Google Gemini API Key for analysis (Optional for local analysis)"
    )
    parser.add_argument(
        "--service-account",
        help="Path to the Google Service Account JSON file for Sheets integration"
    )
    parser.add_argument(
        "--spreadsheet-name",
        default="RHEL Case Analysis Report",
        help="The name of the Google Spreadsheet to write to"
    )
    parser.add_argument(
        "--worksheet-name",
        default="llama3",
        help="The name of the worksheet inside the spreadsheet"
    )
    
    subparsers = parser.add_subparsers(dest="command", required=True)
    
    # Command: case
    parser_case = subparsers.add_parser("case", help="Fetch a single case")
    parser_case.add_argument("case_number", help="The case number to fetch")

    # Command: cases
    parser_cases = subparsers.add_parser("cases", help="Fetch multiple cases")
    parser_cases.add_argument("start_date", help="Start date (YYYY-MM-DD)")
    parser_cases.add_argument("end_date", help="End date (YYYY-MM-DD)")
    parser_cases.add_argument("--product", required=True, help="Filter by product")
    
    return parser.parse_args()

def validate_file_path(path: str, name: str) -> None:
    """Validate that a file exists at the given path."""
    if not os.path.exists(path):
        print(f"Error: {name} file '{path}' does not exist.", file=sys.stderr)
        sys.exit(1)

def process_case(case_number: str, fetcher: CaseFetcher, analyzer: LocalAnalyzer, sheet_writer: Optional[SheetWriter], write_to_sheet: bool = True):
    """
    Process a single case: fetch, analyze, and optionally write to sheet.
    
    Returns:
        dict: The processed case data if successful, None otherwise.
    """
    
    case_data = fetcher.fetch_single_case(case_number)
    # print(f"DEBUG FETCHED CASE DATA:\n{json.dumps(case_data, indent=2, default=str)}\n")
    
    if not case_data:
        logger.error(f"Could not fetch case {case_number}")
        return None

    # Analyze with Gemini
    try:
        analysis_result = analyzer.analyze_case(case_data)
        case_data['analysis'] = analysis_result
    except Exception as e:
        logger.error(f"Analysis failed: {e}")
        case_data['analysis_error'] = str(e)
    
    # Write to Sheets if configured and requested
    if write_to_sheet and sheet_writer and 'analysis' in case_data:
        try:
            sheet_writer.write_analysis(case_data)
        except Exception as e:
             logger.error(f"Failed to write to Google Sheets: {e}")

    print(json.dumps(case_data, indent=4, default=str))
    return case_data

def handle_case_command(args, fetcher: CaseFetcher, analyzer: LocalAnalyzer, sheet_writer: Optional[SheetWriter]):
    """Handle the 'case' subcommand logic."""
    if sheet_writer and sheet_writer.case_exists(args.case_number):
         logger.info(f"Case {args.case_number} already exists in the sheet. Skipping.")
         return
    process_case(args.case_number, fetcher, analyzer, sheet_writer)

def handle_cases_command(args, fetcher: CaseFetcher, analyzer: LocalAnalyzer, sheet_writer: Optional[SheetWriter]):
    """Handle the 'cases' subcommand logic."""
    try:
        case_numbers = fetcher.fetch_cases(args.start_date, args.end_date, args.product)
        print(f"DEBUG CASE LIST: {json.dumps(case_numbers, indent=4, default=str)}")
        logger.info(f"Found {len(case_numbers)} cases.")
        
        existing_cases = set()
        if sheet_writer:
             existing_cases = sheet_writer.get_existing_case_numbers()
             logger.info(f"Loaded {len(existing_cases)} existing cases from sheet.")

        cases_to_write = []
        BATCH_SIZE = 1

        for case_number in case_numbers:
            if sheet_writer and str(case_number) in existing_cases:
                logger.info(f"Case {case_number} already exists in the sheet. Skipping.")
                continue

            logger.info(f"Processing case: {case_number}")
            case_data = process_case(case_number, fetcher, analyzer, sheet_writer, write_to_sheet=False)
            
            if case_data and 'analysis' in case_data:
                cases_to_write.append(case_data)
                
                if sheet_writer and len(cases_to_write) >= BATCH_SIZE:
                    logger.info(f"Batch limit reached. Writing {len(cases_to_write)} cases to sheet...")
                    sheet_writer.batch_write_analysis(cases_to_write)
                    cases_to_write = []
            
            # Since we processed this case, we can add it to our local set to avoid re-processing 
            # if the same case appears twice in the list for some reason.
            if sheet_writer:
                existing_cases.add(str(case_number))

        # Write any remaining cases
        if sheet_writer and cases_to_write:
            logger.info(f"Writing remaining {len(cases_to_write)} cases to sheet...")
            sheet_writer.batch_write_analysis(cases_to_write)

    except Exception as e:
        logger.error(f"Failed to fetch or process cases: {e}")

def main():
    args = parse_arguments()
    
    # Validate file paths
    validate_file_path(args.sso_offline_token, "SSO Token")
    if args.gemini_api_key:
        validate_file_path(args.gemini_api_key, "Gemini API Key")

    if args.service_account:
        validate_file_path(args.service_account, "Service Account")
    
    try:
        # Initialize Components
        fetcher = CaseFetcher(token_file_path=args.sso_offline_token)
        # analyzer = CaseAnalyzer(api_key_path=args.gemini_api_key)
        analyzer = LocalAnalyzer()
        
        sheet_writer = None
        if args.service_account:
            try:
                sheet_writer = SheetWriter(
                    service_account_path=args.service_account,
                    spreadsheet_name=args.spreadsheet_name,
                    worksheet_name=args.worksheet_name
                )
            except Exception as e:
                logger.error(f"Failed to initialize SheetWriter: {e}")
                # We can continue without writing to sheets if it fails

        # Dispatch commands
        if args.command == "case":
            handle_case_command(args, fetcher, analyzer, sheet_writer)
        elif args.command == "cases":
            handle_cases_command(args, fetcher, analyzer, sheet_writer)
            
    except Exception as e:
        logger.critical(f"Application failed: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()