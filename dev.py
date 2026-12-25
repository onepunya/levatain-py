import sys

from watchfiles import PythonFilter, run_process

if __name__ == "__main__":
    run_process(
        "src", "plugins", "index.py", "magic.py",
        target=f"{sys.executable} index.py",
        watch_filter=PythonFilter(),
    )
