import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[3] / "_wiki" / "tools"
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))
