import argparse
import sys
import json
import os
import logging
from typing import Optional
from data_fetcher import CaseFetcher
from analyzer import CaseAnalyzer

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
        help="Path to the file containing Google Gemini API Key for analysis"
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

def handle_case_command(args, fetcher: CaseFetcher, analyzer: Optional[CaseAnalyzer]):
    """Handle the 'case' subcommand logic."""
    case_data = fetcher.fetch_single_case(args.case_number)
    
    if not case_data:
        print(f"Could not fetch case {args.case_number}")
        return

    # Analyze with Gemini if analyzer is configured
    if analyzer:
        try:
            analysis_result = analyzer.analyze_case(case_data)
            case_data['analysis'] = analysis_result
        except Exception as e:
            logger.error(f"Analysis failed: {e}")
            case_data['analysis_error'] = str(e)
    
    print(json.dumps(case_data, indent=4, default=str))

def main():
    args = parse_arguments()
    
    # Validate token file
    validate_file_path(args.sso_offline_token, "Token")
    
    try:
        # Initialize Fetcher
        fetcher = CaseFetcher(token_file_path=args.sso_offline_token)
        
        # Initialize Analyzer (optional)
        analyzer = None
        if args.gemini_api_key:
            validate_file_path(args.gemini_api_key, "API Key")
            try:
                analyzer = CaseAnalyzer(api_key_path=args.gemini_api_key)
            except Exception as e:
                logger.error(f"Failed to initialize analyzer, proceeding without analysis: {e}")

        # Dispatch commands
        if args.command == "case":
            handle_case_command(args, fetcher, analyzer)
            
    except ValueError as e:
        print(f"Configuration Error: {e}", file=sys.stderr)
        sys.exit(1)
    except ConnectionError as e:
        print(f"Connection Error: {e}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"An unexpected error occurred: {e}", file=sys.stderr)
        sys.exit(1)

if __name__ == "__main__":
    main()