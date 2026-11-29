#!/usr/bin/env bash
# Sobe o Portal de Identidade simulado em http://localhost:8000 com as credenciais do .env.
set -euo pipefail
cd "$(dirname "$0")/.."
set -a; source .env; set +a
exec .venv/bin/python -m uvicorn portal.app:criar_app --factory --host 0.0.0.0 --port 8000
