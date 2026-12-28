"""Fail without printing candidate values. Scan the Git worktree file set before export."""

import re
import subprocess
from pathlib import Path

files = (
    subprocess.check_output(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"]
    )
    .decode()
    .split("\0")
)
tokens = re.compile(
    rb"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----|(?:gh[pousr]_|github_pat_|sk-(?:proj-)?|xox[baprs]-)[A-Za-z0-9_\-]{24,}|AKIA[A-Z0-9]{16}|(?:postgres(?:ql)?|https?)://[^/\s:]+:[^/@\s]+@|(?i:\b(?:api[_-]?key|secret[_-]?key|password|access[_-]?token)\s*=\s*['\"][^'\"]{12,}['\"])"
)
blocked = {
    ".key",
    ".pem",
    ".p12",
    ".pfx",
    ".gpg",
    ".dump",
    ".sqlite",
    ".sqlite3",
    ".sql",
    ".env",
    ".har",
    ".log",
    ".backup",
    ".zip",
}
findings = []
for name in filter(None, files):
    p = Path(name)
    if p.is_symlink():
        findings.append(name)
        continue
    if not p.is_file():
        continue
    if (
        p.suffix.lower() in blocked
        or (p.name.startswith(".env") and p.name != ".env.example")
        or {".local", ".venv", "node_modules"}.intersection(p.parts)
        or tokens.search(p.read_bytes())
    ):
        findings.append(name)
if findings:
    raise SystemExit(
        "Review sensitive files before commit or export: " + ", ".join(findings)
    )
print(
    "No matching secret patterns or private files in",
    len(files) - 1,
    "candidate files.",
)
