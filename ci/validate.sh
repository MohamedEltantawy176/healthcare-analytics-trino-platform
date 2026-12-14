#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
python3 - <<'PY'
import ast
from pathlib import Path
for folder in ('api','analytics-api','warehouse','security','observability','ci'):
    for path in Path(folder).rglob('*.py'):
        if any(p in ('.venv','target','runtime','__pycache__') for p in path.parts):
            continue
        ast.parse(path.read_text(), filename=str(path))
        print('PASS Python syntax:', path)
PY
for dir in scripts warehouse security ci; do
  while IFS= read -r -d '' script; do
    bash -n "$script"
    echo "PASS Bash syntax: $script"
  done < <(find "$dir" -name '*.sh' -not -path '*/runtime/*' -print0)
done
docker compose version
bash security/compose.sh config --quiet
echo 'PASS Compose validation (including security overlay)'
