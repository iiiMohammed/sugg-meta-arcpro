# SPDX-License-Identifier: Apache-2.0
"""Fail when the repository, new commit messages or a pull request text contain private details.

    python scripts/check_public.py                 # scan tracked files
    python scripts/check_public.py origin/main HEAD   # also scan new commit messages; use it before a push
    python scripts/check_public.py HEAD             # also scan every commit message up to HEAD

In a pull request workflow it also scans the title and description, read from the file that
GITHUB_EVENT_PATH names. A finding there is already visible: edit the text at once, delete the
old revision from the "edited" menu, and replace a secret that was in it.

It reads files as they are now, not as they were in each commit: a detail that a later commit
removed is still published by a push. Review changes to this file by hand, it skips itself.

Looks for links to AI coding sessions, private and Tailscale IP addresses,
Tailscale host names, 1Password references and personal home folders.
The repository is public: keep machine names, portals, accounts and paths
out of code, docs, screenshots, commit messages and pull requests.
Standard library only.
"""
import json
import os
import re
import subprocess
import sys

PATTERNS = {
    "AI session link": r"(?i)claude\.(ai|com)/(code|chat|project|share|artifact|public)"
                       r"|(chatgpt\.com|chat\.openai\.com)/(codex|share|c|s|g/[^/\s]+/c)/",
    "AI session trailer": r"(?im)^[ \t]*Claude-Session:",
    "Tailscale IP": r"\b100\.(6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.\d{1,3}\.\d{1,3}\b|(?i:\bfd7a:115c:a1e0:)",
    "private IP": r"\b(10\.\d{1,3}\.\d{1,3}\.\d{1,3}|192\.168\.\d{1,3}\.\d{1,3}|172\.(1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3})\b",
    "Tailscale host": r"(?i)\.ts\.net\b",
    "1Password reference": r"\bop://",
    # /home/ is also part of every ArcGIS portal address, such as /home/item.html
    "home folder": r"(?i:[A-Z]:[\\/]+Users[\\/]+(?!(?:Public|runneradmin)(?![\w.-]))[\w.-]+)"
                   r"|/Users/(?!Shared(?![\w.-]))[\w.-]+"
                   r"|(?<![\w.-])/home/(?!(?:runner|arcgis|item|webmap|webscene|search|content|user|group|gallery"
                   r"|index|signin)(?![\w-]))[\w.-]+",
}
# Only in pull request texts, where project tools add it
ATTRIBUTION = re.compile(r"(?im)^(?:[^\w\n]|_)*Requested by \*\*")
SKIP_EXT = (".png",)
# Invented values that a test needs, each for one file only
ALLOWED = {("tests/unit/test_toolbox.py", "10.1.2.3"), ("tests/unit/test_toolbox.py", "C:\\\\Users\\\\someone")}
SELF = "scripts/check_public.py"


def scan(text):
    text = text.replace("](https://claude.ai/code)", "]")  # the plain product link of a footer is allowed
    return [(name, m.group(0)) for name, rx in PATTERNS.items() for m in re.finditer(rx, text)]


def scan_pull_request(event):
    """Findings in the title and description.

    Dependabot quotes release notes of others in the description, so only its title is read.
    """
    pr = event.get("pull_request") or {}
    bot = (pr.get("user") or {}).get("login") == "dependabot[bot]"
    problems = []
    for part in ("title",) if bot else ("title", "body"):
        text = pr.get(part) or ""
        problems += ["pull request %s: %s" % (part, name) for name, _ in scan(text)]
        if ATTRIBUTION.search(text):
            problems.append("pull request %s: attribution line" % part)
    return problems


def git(*args):
    return subprocess.run(("git",) + args, check=True, capture_output=True, text=True,
                          encoding="utf-8", errors="replace").stdout


def main(argv):
    problems = []
    os.chdir(git("rev-parse", "--show-toplevel").strip())
    if os.environ.get("GITHUB_EVENT_PATH"):
        with open(os.environ["GITHUB_EVENT_PATH"], encoding="utf-8") as f:
            event = json.load(f)
        problems += scan_pull_request(event)
        if (event.get("pull_request") or {}).get("state") == "closed":
            argv = []  # an edit after the merge: the commits may be gone and were checked before
    for path in git("ls-files", "-z").split("\0"):
        if not path or path == SELF:
            continue
        problems += ["%s: file name: %s" % (path, n) for n, _ in scan(path)]
        if os.path.islink(path):
            text = os.readlink(path)
        elif path.lower().endswith(SKIP_EXT):
            continue
        else:
            try:
                with open(path, "rb") as f:  # without NUL, UTF-16 letters can be read too
                    text = f.read().replace(b"\0", b"").decode("utf-8")
            except (OSError, UnicodeDecodeError):
                problems.append("%s: not readable as UTF-8 text, so it was not checked" % path)
                continue
        for i, line in enumerate(text.splitlines(), 1):
            problems += ["%s:%d: %s: %s" % (path, i, n, v) for n, v in scan(line) if (path, v) not in ALLOWED]
    if argv:
        for sha in git("rev-list", "..".join(argv)).split():
            problems += ["commit %s: %s: %s" % (sha[:9], n, v) for n, v in scan(git("log", "-1", "--format=%B", sha))]
    for p in problems:
        print(p)
    if problems:
        print("\nRemove these private details before you continue.")
        return 1
    print("No private details found.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
