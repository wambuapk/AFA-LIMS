"""Bootstrap the local development edition with Python 3.12 on desktop systems."""

import argparse
import hashlib
import os
import subprocess
import sys
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENV = ROOT / ".venv"
PYTHON = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action",
        nargs="?",
        choices=["start", "check", "setup", "stop"],
        default="start",
    )
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    if sys.version_info[:2] != (3, 12):
        sys.exit("Install Python 3.12 from python.org and use it to run launch.py.")
    os.chdir(ROOT)
    os.umask(0o077)
    if not PYTHON.is_file():
        if args.action in ("stop", "setup"):
            sys.exit("Start LIMS from the installed folder first.")
        print("Preparing the private Python environment...", flush=True)
        venv.EnvBuilder(with_pip=True).create(VENV)

    python = [str(PYTHON), "-I"]
    if args.action in ("start", "check"):
        marker = VENV / "lims-dependencies"
        version = hashlib.sha256(
            Path("requirements.txt").read_bytes()
            + Path("requirements-dev.txt").read_bytes()
        ).hexdigest()
        if not marker.exists() or marker.read_text() != version:
            subprocess.run(
                [*python, "-m", "pip", "install", "-r", "requirements-dev.txt"],
                check=True,
            )
            subprocess.run([*python, "-m", "pip", "check"], check=True)
            marker.write_text(version)
    cmd = [*python, "edition/scripts/workstation.py", args.action]
    if args.no_browser:
        cmd.append("--no-browser")
    if os.name == "nt":
        sys.exit(subprocess.call(cmd))
    os.execv(cmd[0], cmd)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
    except (OSError, subprocess.CalledProcessError) as error:
        sys.exit(
            f"Local start failed. Check Python 3.12, venv and the messages above. {error}"
        )
