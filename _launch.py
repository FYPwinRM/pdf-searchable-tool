import sys
from pathlib import Path

_LOG = Path(__file__).resolve().parent / "tool.log"
_log_file = open(_LOG, "w", encoding="utf-8", buffering=1)
sys.stderr = _log_file
sys.stdout = _log_file
print(f"Python {sys.version.split()[0]} - starting PDF Searchable Tool")

import app
