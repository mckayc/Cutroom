"""Publishing info: final. Runs publish_info.py --final (chapters from the exported video). See publish_info.py."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import publish_info

if __name__ == "__main__":
    sys.argv.insert(2 if len(sys.argv) > 1 else 1, "--final")
    sys.exit(publish_info.main())
