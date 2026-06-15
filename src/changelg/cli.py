"""changelg command-line interface — generates a CHANGELOG from git history."""

import datetime
import os
import re
import subprocess
import sys

from . import core

VERSION = "0.1.0"

_COLOR = sys.stdout.isatty() and not os.environ.get("NO_COLOR") and "--no-color" not in sys.argv


def _c(code, s):
    return f"\x1b[{code}m{s}\x1b[0m" if _COLOR else s


def red(s): return _c("31", s)
def bold(s): return _c("1", s)
def dim(s): return _c("2", s)


HELP = f"""{bold('changelg')} — generate a CHANGELOG from your git history (Conventional Commits).

{bold('Usage')}
  changelg                       Changes since the latest tag -> HEAD
  changelg v1.2.0                Changes since v1.2.0 (-> HEAD)
  changelg v1.2.0..v1.3.0        Changes in an explicit range
  changelg --release v1.3.0      Set the heading version
  changelg >> CHANGELOG.md       It's just Markdown on stdout

{bold('Options')}
  --since <ref>      Start ref (alternative to a range argument)
  --release <name>   Heading version (default: the target tag, else "Unreleased")
  --all              Include docs/refactor/build/ci/test/style/chore + other
  --repo-url <url>   Base repo URL for commit links (auto-detected from origin)
  --no-links         Don't link commit hashes
  -o, --output <f>   Write to a file instead of stdout
  --no-color
  -v, --version
  -h, --help

{bold('Sections')}  feat->Features · fix->Bug Fixes · perf->Performance · "!"/BREAKING CHANGE->⚠
{bold('Exit')}  0 ok · 2 not a git repo / bad range / usage error
"""


def fail(msg):
    sys.stderr.write(red(f"changelg: {msg}\n"))
    sys.exit(2)


def git(args):
    try:
        r = subprocess.run(["git"] + args, capture_output=True, text=True)
    except FileNotFoundError:
        raise RuntimeError("could not run git (not found)")
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip() or f"git {args[0]} failed")
    return r.stdout


def try_git(args):
    try:
        r = subprocess.run(["git"] + args, capture_output=True, text=True)
    except FileNotFoundError:
        return None
    return r.stdout.strip() if r.returncode == 0 else None


def normalize_remote(url):
    if not url:
        return None
    u = url.strip()
    if u.endswith(".git"):
        u = u[:-4]
    ssh = re.match(r"^git@([^:]+):(.+)$", u)
    if ssh:
        u = f"https://{ssh.group(1)}/{ssh.group(2)}"
    u = re.sub(r"^ssh://git@", "https://", u)
    return u if re.match(r"^https?://", u) else None


def get_commits(range_):
    args = ["log", "--no-merges", "--pretty=format:%H%x1f%s%x1f%b%x1e"]
    if range_:
        args.insert(1, range_)
    raw = git(args)
    commits = []
    for rec in raw.split("\x1e"):
        t = rec.lstrip()
        if not t:
            continue
        parts = t.split("\x1f")
        commits.append({"hash": parts[0], "subject": parts[1] if len(parts) > 1 else "",
                        "body": parts[2] if len(parts) > 2 else ""})
    return commits


def parse_args(argv):
    opts = {"all": False, "links": True, "since": None, "release": None,
            "repo_url": None, "output": None}
    range_ = None
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--all":
            opts["all"] = True
        elif a == "--no-links":
            opts["links"] = False
        elif a == "--no-color":
            pass
        elif a == "--since":
            i += 1
            opts["since"] = argv[i]
        elif a == "--release":
            i += 1
            opts["release"] = argv[i]
        elif a == "--repo-url":
            i += 1
            opts["repo_url"] = argv[i]
        elif a in ("-o", "--output"):
            i += 1
            opts["output"] = argv[i]
        elif a.startswith("-"):
            fail(f"unknown option: {a}")
        elif range_ is None:
            range_ = a
        else:
            fail(f"unexpected argument: {a}")
        i += 1
    return opts, range_


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if "-h" in argv or "--help" in argv:
        sys.stdout.write(HELP)
        return 0
    if "-v" in argv or "--version" in argv:
        sys.stdout.write(VERSION + "\n")
        return 0

    opts, range_arg = parse_args(argv)

    if try_git(["rev-parse", "--is-inside-work-tree"]) != "true":
        fail("not a git repository")

    to_ref = "HEAD"
    if range_arg and ".." in range_arg:
        range_ = range_arg
        to_ref = range_arg.split("..")[-1] or "HEAD"
    elif range_arg:
        range_ = f"{range_arg}..HEAD"
    elif opts["since"]:
        range_ = f"{opts['since']}..HEAD"
    else:
        latest = try_git(["describe", "--tags", "--abbrev=0"])
        range_ = f"{latest}..HEAD" if latest else None

    try:
        commits = get_commits(range_)
    except RuntimeError as e:
        fail(str(e))

    release = opts["release"] or (to_ref if to_ref and to_ref != "HEAD" else "Unreleased")
    date = datetime.date.today().isoformat()
    repo_url = None
    if opts["links"]:
        repo_url = opts["repo_url"] or normalize_remote(try_git(["remote", "get-url", "origin"]))

    parsed = [core.parse_commit(c) for c in commits]
    sections = core.group_commits(parsed, all=opts["all"])
    md = core.render_markdown(sections, release=release, date=date, repo_url=repo_url)
    if not md.endswith("\n"):
        md += "\n"

    if opts["output"]:
        try:
            with open(opts["output"], "w", encoding="utf-8") as fh:
                fh.write(md)
        except OSError as e:
            fail(f"cannot write {opts['output']}: {e}")
        sys.stderr.write(dim(f"wrote {len(commits)} commit(s) to {opts['output']}\n"))
    else:
        sys.stdout.write(md)
    return 0
