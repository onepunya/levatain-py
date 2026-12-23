import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.config import config_ref  # noqa: E402
from src.tools.plugin_check import check_plugins  # noqa: E402

config_ref()
arguments = sys.argv[1:]
only = next((a.lower() for a in arguments if not a.startswith("--")), "")
report, failed = asyncio.run(check_plugins(only, "--no-probe" not in arguments))
print(report)
sys.exit(1 if failed else 0)
