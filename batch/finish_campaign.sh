#!/usr/bin/env bash
set -euo pipefail
project=$1
shift
exec "$project/.cache/coffea-2026.4/bin/python" "$project/scripts/finish_campaign.py" "$@"
