"""changelg core — pure Conventional Commits parsing + CHANGELOG rendering.

No fs, no clock, no git, no network: every function is a pure transform of its
inputs, so it matches the Node port byte-for-byte and is fully unit-testable.
The CLI layer is what shells out to ``git log`` and stamps the date.
"""

import re

# Conventional Commit type -> changelog section heading. Also the section order.
TYPES = {
    "feat": "Features",
    "fix": "Bug Fixes",
    "perf": "Performance Improvements",
    "revert": "Reverts",
    "refactor": "Code Refactoring",
    "docs": "Documentation",
    "build": "Build System",
    "ci": "Continuous Integration",
    "test": "Tests",
    "style": "Styles",
    "chore": "Chores",
}
SECTION_ORDER = list(TYPES.keys())
# Shown by default; the rest only appear with all=True.
DEFAULT_TYPES = ["feat", "fix", "perf", "revert"]

_SUBJECT_RE = re.compile(r"^(\w+)(?:\(([^)]*)\))?(!)?:\s*(.+)$")
_BREAKING_RE = re.compile(r"^BREAKING[ -]CHANGE:\s*(.*)", re.MULTILINE | re.DOTALL)


def parse_commit(commit):
    """Parse one commit into its Conventional-Commit parts. A non-conforming
    subject yields ``type=None`` and is treated as an "other" change.
    """
    subject = str(commit.get("subject") or "").strip()
    body = str(commit.get("body") or "")
    type_, scope, breaking, description = None, None, False, subject

    m = _SUBJECT_RE.match(subject)
    if m:
        type_ = m.group(1).lower()
        scope = m.group(2).strip() if m.group(2) else None
        breaking = bool(m.group(3))
        description = m.group(4).strip()

    breaking_description = None
    bm = _BREAKING_RE.search(body)
    if bm:
        breaking = True
        first = re.split(r"\n\s*\n", bm.group(1).strip())[0].strip()
        breaking_description = first or None

    return {"hash": commit.get("hash"), "type": type_, "scope": scope,
            "breaking": breaking, "breakingDescription": breaking_description,
            "description": description, "subject": subject}


def group_commits(commits, all=False):
    """Group parsed commits into ordered changelog sections. Breaking changes
    get a dedicated leading section AND still appear under their own type.
    """
    sections = []
    breaking = [c for c in commits if c["breaking"]]
    if breaking:
        sections.append({"key": "breaking", "heading": "⚠ BREAKING CHANGES", "commits": breaking})

    visible = SECTION_ORDER if all else DEFAULT_TYPES
    for t in visible:
        lst = [c for c in commits if c["type"] == t]
        if lst:
            sections.append({"key": t, "heading": TYPES[t], "commits": lst})

    if all:
        other = [c for c in commits if (not c["type"]) or (c["type"] not in SECTION_ORDER)]
        if other:
            sections.append({"key": "other", "heading": "Other Changes", "commits": other})
    return sections


def _commit_line(c, repo_url, breaking_section):
    text = c["breakingDescription"] if (breaking_section and c["breakingDescription"]) else c["description"]
    scope = f"**{c['scope']}:** " if c["scope"] else ""
    line = f"- {scope}{text}"
    if c["hash"]:
        short = c["hash"][:7]
        if repo_url:
            line += f" ([{short}]({repo_url.rstrip('/')}/commit/{c['hash']}))"
        else:
            line += f" ({short})"
    return line


def render_markdown(sections, release="Unreleased", date=None, repo_url=None):
    """Render grouped sections as a Markdown changelog entry."""
    heading = f"## {release} ({date})" if date else f"## {release}"
    out = [heading, ""]
    if not sections:
        out += ["_No notable changes._", ""]
        return re.sub(r"\n+$", "\n", "\n".join(out))
    for s in sections:
        out += [f"### {s['heading']}", ""]
        for c in s["commits"]:
            out.append(_commit_line(c, repo_url, s["key"] == "breaking"))
        out.append("")
    return re.sub(r"\n+$", "\n", "\n".join(out))
