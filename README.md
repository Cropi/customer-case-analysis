# Root Cause Analysis

CLI tool that fetches Red Hat customer support cases from the Hydra API, analyzes each case with a local Ollama LLM to identify the affected RHEL component and root-cause category, and writes the results to a Google Sheet.

## Prerequisites

- Python 3.10+
- [Ollama](https://ollama.com/) running locally with a pulled model (default: `llama3.1`)
- Red Hat SSO offline token (saved to a file)
- Google Cloud service account JSON with access to the target spreadsheet

## Installation

```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

The `pyhydra` dependency is installed from the internal Red Hat GitLab, so you need network access to `gitlab.cee.redhat.com`.

## Usage

The tool has two commands: `case` (single case) and `cases` (batch by date range).

### Process a single case

```bash
python rca.py \
  --sso-offline-token /path/to/token \
  --service-account /path/to/service-account.json \
  case 01234567
```

### Process cases in a date range

```bash
python rca.py \
  --sso-offline-token /path/to/token \
  --service-account /path/to/service-account.json \
  cases 2025-01-01 2025-01-31 --product "Red Hat Enterprise Linux"
```

### Global options

| Flag | Default | Description |
|---|---|---|
| `--sso-offline-token` | *(required)* | Path to file containing the Red Hat SSO offline token |
| `--service-account` | *(required)* | Path to Google service account JSON file |
| `--spreadsheet-name` | `RHEL Case Analysis Report` | Name of the Google Spreadsheet |
| `--worksheet-name` | `llama3` | Worksheet tab name inside the spreadsheet |
| `--model` | `llama3.1` | Ollama model to use for analysis |
| `--port` | `11434` | Ollama server port |
| `--verbose` | off | Print full case JSON to stdout |

## How it works

1. **Fetch** -- `data_fetcher.py` authenticates with the Red Hat SSO token and queries the Hydra API for case details, comments, and linked Jiras.
2. **Analyze** -- `local_analyzer.py` sends the case summary, description, and all comments to the local Ollama model. The model returns a JSON object with two fields:
   - `component` -- the affected RHEL component (e.g. `kernel`, `systemd`, `NetworkManager`)
   - `reason` -- root-cause category (`config_error`, `bug_product`, `doc_issue`, `environment`, `other`)
3. **Write** -- `sheets.py` appends one row per case to Google Sheets. Duplicate cases are skipped automatically. Batch processing writes in groups of 100.

## Spreadsheet columns

| Column | Source |
|---|---|
| Component | Local LLM analysis |
| Reason | Local LLM analysis |
| Case Number | Hydra (hyperlinked to Red Hat support portal) |
| SBR Group | Hydra |
| Summary | Hydra |
| Product | Hydra |
| Version | Hydra |
| Jiras | Hydra (hyperlinked to issues.redhat.com) |
| Tags | Hydra |

## Project structure

```
rca.py              # CLI entry point and orchestration
data_fetcher.py     # Red Hat Hydra API client (cases, comments, Jiras)
local_analyzer.py   # Ollama LLM integration for case analysis
sheets.py           # Google Sheets writer
requirements.txt    # Python dependencies
```
