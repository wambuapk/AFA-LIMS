"""Export a clean local project. Never copy databases, environments or user files."""

import sys
from pathlib import Path
from subprocess import check_output, run
from zipfile import ZIP_DEFLATED, ZipFile

root = Path(__file__).resolve().parents[2]
out = Path(sys.argv[1]).resolve()
out.mkdir(parents=True, exist_ok=True)
run([sys.executable, root / "scripts/check_secrets.py"], cwd=root, check=True)
preview = out / "Malaba-LIMS.html"
run([sys.executable, root / "edition/scripts/build.py", preview], check=True)
allowed = {
    "intake",
    "staff",
    "templates",
    "config",
    "science",
    "catalogue",
    "static",
    "edition",
    "docs",
    "scripts",
    "manage.py",
    "requirements.txt",
    "requirements-dev.txt",
    ".gitignore",
    "launch.py",
    "Open LIMS.cmd",
    "Open LIMS.sh",
    "Open LIMS.command",
    "Setup-Malaba.cmd",
    "Setup-Malaba.command",
}
files = (
    check_output(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
        cwd=root,
    )
    .decode()
    .split("\0")
)
with ZipFile(out / "Malaba-LIMS.zip", "w", ZIP_DEFLATED) as archive:
    for name in sorted(set(files) - {""}):
        p = root / name
        if Path(name).parts[0] not in allowed or p.is_symlink() or not p.is_file():
            continue
        dst = "Malaba-LIMS/" + name
        if p.suffix == ".cmd":
            archive.writestr(dst, p.read_text().replace("\n", "\r\n"))
        else:
            archive.write(p, dst)
    archive.write(preview, "Malaba-LIMS/Malaba-LIMS.html")
    archive.write(root / "edition/README.md", "Malaba-LIMS/README.md")
