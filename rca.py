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
        "--service-account",
        required=True,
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
    
    parser.add_argument(
        "--model",
        default="llama3.1",
        help="Ollama model to use for analysis (default: llama3.1)"
    )
    parser.add_argument(
        "--port",
        type=int,
        default=11434,
        help="Ollama server port (default: 11434)"
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Print detailed case output to stdout"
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

def process_case(case_number: str, fetcher: CaseFetcher, analyzer: LocalAnalyzer, verbose: bool = False):
    """
    Process a single case: fetch, analyze with local LLM, and return enriched data.

    Returns:
        dict: The processed case data with analysis results if successful, None otherwise.
    """

    case_data = fetcher.fetch_single_case(case_number)

    if not case_data:
        logger.error(f"Could not fetch case {case_number}")
        return None

    # Analyze the case with local Ollama LLM
    try:
        analysis = analyzer.analyze_case(case_data)
        case_data['component'] = analysis.get('component', 'unknown')
        case_data['reason'] = analysis.get('reason', 'unknown')
        logger.info(f"Case {case_number} analyzed: component={case_data['component']}, reason={case_data['reason']}")
    except Exception as e:
        logger.error(f"Failed to analyze case {case_number}: {e}")
        case_data['component'] = 'error'
        case_data['reason'] = 'analysis_failed'

    if verbose:
        print(json.dumps(case_data, indent=4, default=str))
    return case_data

def handle_case_command(args, fetcher: CaseFetcher, analyzer: LocalAnalyzer, sheet_writer: SheetWriter):
    """Handle the 'case' subcommand logic."""
    if sheet_writer.case_exists(args.case_number):
         logger.info(f"Case {args.case_number} already exists in the sheet. Skipping.")
         return

    case_data = process_case(args.case_number, fetcher, analyzer, verbose=args.verbose)
    
    # Write to Sheets
    if case_data:
        try:
            sheet_writer.write_analysis(case_data)
        except Exception as e:
             logger.error(f"Failed to write to Google Sheets: {e}")

def handle_cases_command(args, fetcher: CaseFetcher, analyzer: LocalAnalyzer, sheet_writer: SheetWriter):
    """Handle the 'cases' subcommand logic."""
    try:
        case_numbers = fetcher.fetch_cases(args.start_date, args.end_date, args.product)
        if args.verbose:
            print(f"DEBUG CASE LIST: {json.dumps(case_numbers, indent=4, default=str)}")
        logger.info(f"Found {len(case_numbers)} cases.")

        existing_cases = sheet_writer.get_existing_case_numbers()
        logger.info(f"Loaded {len(existing_cases)} existing cases from sheet.")

        cases_to_write = []
        BATCH_SIZE = 100
        total_cases = len(case_numbers)

        for i, case_number in enumerate(case_numbers, 1):
            if str(case_number) in existing_cases:
                logger.info(f"Case {case_number} already exists in the sheet. Skipping.")
                continue

            logger.info(f"Processing case: {case_number}")
            case_data = process_case(case_number, fetcher, analyzer, verbose=args.verbose)
            
            if case_data:
                cases_to_write.append(case_data)
                
                if len(cases_to_write) >= BATCH_SIZE:
                    logger.info(f"Batch limit reached. Writing {len(cases_to_write)} cases to sheet...")
                    sheet_writer.batch_write_analysis(cases_to_write)
                    cases_to_write = []
                    logger.info(f"Progress: Processed {i}/{total_cases}. Remaining: {total_cases - i}")
            
            # Since we processed this case, we can add it to our local set to avoid re-processing 
            # if the same case appears twice in the list for some reason.
            existing_cases.add(str(case_number))

        # Write any remaining cases
        if cases_to_write:
            logger.info(f"Writing remaining {len(cases_to_write)} cases to sheet...")
            sheet_writer.batch_write_analysis(cases_to_write)
            logger.info(f"Progress: Processed {total_cases}/{total_cases}. Remaining: 0")

    except Exception as e:
        logger.error(f"Failed to fetch or process cases: {e}")

def main():
    args = parse_arguments()
    
    # Validate file paths
    validate_file_path(args.sso_offline_token, "SSO Token")
    validate_file_path(args.service_account, "Service Account")
    
    try:
        # Initialize Components
        fetcher = CaseFetcher(token_file_path=args.sso_offline_token)
        analyzer = LocalAnalyzer(model=args.model, port=args.port)
        sheet_writer = SheetWriter(
            service_account_path=args.service_account,
            spreadsheet_name=args.spreadsheet_name,
            worksheet_name=args.worksheet_name
        )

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