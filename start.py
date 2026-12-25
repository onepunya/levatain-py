import importlib.util
import os
import subprocess
import sys

if importlib.util.find_spec("uv") is None:
    subprocess.check_call([sys.executable, "-m", "pip", "install", "--user", "uv"])

os.execv(sys.executable, [sys.executable, "-m", "uv", "run", "--no-dev", "index.py"])
