import argparse
import sys
import json
import os
import logging
from typing import Optional
from data_fetcher import CaseFetcher
from analyzer import CaseAnalyzer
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
        required=True,
        help="Path to the file containing Google Gemini API Key for analysis"
    )
    parser.add_argument(
        "--service-account",
        help="Path to the Google Service Account JSON file for Sheets integration"
    )
    
    subparsers = parser.add_subparsers(dest="command", required=True)
    
    # Command: case
    parser_case = subparsers.add_parser("case", help="Fetch a single case")
    parser_case.add_argument("case_number", help="The case number to fetch")
    
    return parser.parse_args()

def validate_file_path(path: str, name: str) -> None:
    """Validate that a file exists at the given path."""
    if not os.path.exists(path):
        print(f"Error: {name} file '{path}' does not exist.", file=sys.stderr)
        sys.exit(1)

def handle_case_command(args, fetcher: CaseFetcher, analyzer: CaseAnalyzer, sheet_writer: Optional[SheetWriter]):
    """Handle the 'case' subcommand logic."""
    case_data = fetcher.fetch_single_case(args.case_number)
    
    if not case_data:
        logger.error(f"Could not fetch case {args.case_number}")
        return

    # Analyze with Gemini
    try:
        analysis_result = analyzer.analyze_case(case_data)
        case_data['analysis'] = analysis_result
    except Exception as e:
        logger.error(f"Analysis failed: {e}")
        case_data['analysis_error'] = str(e)
    
    # Write to Sheets if configured
    if sheet_writer and 'analysis' in case_data:
        try:
            sheet_writer.write_analysis(case_data)
        except Exception as e:
             logger.error(f"Failed to write to Google Sheets: {e}")

    print(json.dumps(case_data, indent=4, default=str))

def main():
    args = parse_arguments()
    
    # Validate file paths
    validate_file_path(args.sso_offline_token, "SSO Token")
    validate_file_path(args.gemini_api_key, "Gemini API Key")
    if args.service_account:
        validate_file_path(args.service_account, "Service Account")
    
    try:
        # Initialize Components
        fetcher = CaseFetcher(token_file_path=args.sso_offline_token)
        analyzer = CaseAnalyzer(api_key_path=args.gemini_api_key)
        
        sheet_writer = None
        if args.service_account:
            try:
                sheet_writer = SheetWriter(service_account_path=args.service_account)
            except Exception as e:
                logger.error(f"Failed to initialize SheetWriter: {e}")
                # We can continue without writing to sheets if it fails

        # Dispatch commands
        if args.command == "case":
            handle_case_command(args, fetcher, analyzer, sheet_writer)
            
    except Exception as e:
        logger.critical(f"Application failed: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()