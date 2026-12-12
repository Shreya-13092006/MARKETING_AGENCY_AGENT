"""Entry point: `python3 code/main.py` regenerates output.csv at the repository root.

Subcommands: run (default) | extract-creatives | evaluate. See README.md."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from marketing_agent.__main__ import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
