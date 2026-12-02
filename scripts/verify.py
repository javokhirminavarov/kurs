"""Offline evidence plus real PostgreSQL checks; persist honest command output."""
import os
import subprocess
import sys
from pathlib import Path

root = Path(__file__).resolve().parent.parent
target = root / "verification"
target.mkdir(exist_ok=True)
env = os.environ | {"PYTHONIOENCODING": "utf-8"}
commands = [
    ("research-tests.txt", [sys.executable, "-m", "unittest", "discover", "-s", "research", "-p", "test_*.py", "-v"]),
    ("core-tests.txt", [sys.executable, "-m", "pytest", "-q", "--tb=short"]),
]
failed = False
for name, command in commands:
    result = subprocess.run(command, cwd=root, env=env, text=True, encoding="utf-8", stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    (target / name).write_text(result.stdout, encoding="utf-8")
    print(result.stdout)
    failed |= result.returncode != 0
sys.exit(1 if failed else 0)
