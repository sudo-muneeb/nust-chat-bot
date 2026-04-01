#!/usr/bin/env bash
set -euo pipefail

source venv/bin/activate
cd backend
echo "Backend server is running at http://127.0.0.1:8000/ui/index.html"

if [[ "${DEV_RELOAD:-0}" == "1" ]]; then
	uvicorn app:app --reload --host 127.0.0.1 --port 8000
else
	uvicorn app:app --host 127.0.0.1 --port 8000
fi


