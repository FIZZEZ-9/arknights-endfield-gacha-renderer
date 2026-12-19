"""Set up only this folder's Python environment and render cards.json."""

from pathlib import Path
import subprocess
import sys
import venv


root = Path(__file__).resolve().parent
env = root / ".venv"
python = env / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
wheel, = root.glob("pull_stage-*.whl")

if sys.version_info < (3, 11):
    raise SystemExit("Please install Python 3.12 from https://www.python.org/downloads/")
if not python.exists():
    print("Creating .venv ...", flush=True)
    venv.EnvBuilder(with_pip=True).create(env)
installed = env / (wheel.name + ".installed")
if not installed.exists():
    subprocess.run([str(python), "-m", "pip", "install", "--only-binary=:all:", str(wheel)], check=True)
    installed.touch()

subprocess.run([str(python), "-m", "pull_stage", "cards.json", "-o", "result.png"], cwd=root, check=True)
