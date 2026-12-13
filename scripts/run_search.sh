#!/usr/bin/env bash
# Run a public funding search from any working directory.
set -u
project_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd -- "$project_dir" || exit 1

# Use the project virtual environment when it exists. Otherwise use the system Python.
python="python3"
if [ -x "$project_dir/.venv/bin/python3" ]; then
    python="$project_dir/.venv/bin/python3"
fi
if ! command -v "$python" >/dev/null 2>&1; then
    echo "Python 3 is required. See README.md for setup."
    exit 1
fi
if ! "$python" -c 'import requests, bs4' >/dev/null 2>&1; then
    echo "Python packages are missing. See requirements.txt and README.md."
    exit 1
fi
if ! command -v pdftotext >/dev/null 2>&1; then
    echo "Warning: pdftotext is not installed. PDF source checks will fail. Install poppler-utils."
fi

if [ "$#" -eq 0 ]; then
    echo "Starting the funding search. A live search can take several minutes."
fi
"$python" -u scripts/funding_search.py "$@"
search_exit=$?
if [ "$search_exit" -eq 2 ]; then
    echo "Check the messages above. If a report path is shown, open that report."
elif [ "$search_exit" -ne 0 ]; then
    echo "The search did not complete. Read the error shown above."
fi
exit "$search_exit"
