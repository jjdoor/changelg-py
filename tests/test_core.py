from changelg import core


def test_parse_commit_basic():
    c = core.parse_commit({"hash": "abc1234def", "subject": "feat(api): add pagination"})
    assert (c["type"], c["scope"], c["breaking"], c["description"]) == ("feat", "api", False, "add pagination")

    bang = core.parse_commit({"subject": "feat(db)!: drop legacy column"})
    assert bang["breaking"] is True
    assert bang["scope"] == "db"


def test_parse_commit_breaking_footer():
    c = core.parse_commit({
        "subject": "refactor: rework config loading",
        "body": "Some context here.\n\nBREAKING CHANGE: config is now YAML, not JSON.\n\nmore footer",
    })
    assert c["breaking"] is True
    assert c["breakingDescription"] == "config is now YAML, not JSON."


def test_parse_commit_non_conventional():
    c = core.parse_commit({"subject": "just some commit", "hash": "deadbeef0"})
    assert c["type"] is None
    assert c["description"] == "just some commit"


COMMITS = [
    core.parse_commit({"hash": "a000001", "subject": "feat(api): add pagination"}),
    core.parse_commit({"hash": "b000002", "subject": "fix: handle empty response"}),
    core.parse_commit({"hash": "c000003", "subject": "docs: update README"}),
    core.parse_commit({"hash": "d000004", "subject": "feat!: new auth flow",
                       "body": "BREAKING CHANGE: tokens now expire in 1h."}),
    core.parse_commit({"hash": "e000005", "subject": "chore: bump deps"}),
    core.parse_commit({"hash": "f000006", "subject": "wire things up"}),
]


def test_group_default_hides_minor_types():
    keys = [s["key"] for s in core.group_commits(COMMITS)]
    assert keys == ["breaking", "feat", "fix"]


def test_group_all_includes_everything():
    keys = [s["key"] for s in core.group_commits(COMMITS, all=True)]
    assert keys == ["breaking", "feat", "fix", "docs", "chore", "other"]


def test_render_markdown_entry():
    md = core.render_markdown(core.group_commits(COMMITS), release="v1.2.0", date="2026-06-15")
    assert md.startswith("## v1.2.0 (2026-06-15)")
    assert "### ⚠ BREAKING CHANGES\n\n- tokens now expire in 1h. (d000004)" in md
    assert "### Features\n\n- **api:** add pagination (a000001)" in md
    assert "### Bug Fixes\n\n- handle empty response (b000002)" in md


def test_render_markdown_links():
    md = core.render_markdown(core.group_commits([COMMITS[0]]), release="x", repo_url="https://github.com/u/r/")
    assert "([a000001](https://github.com/u/r/commit/a000001))" in md


def test_render_markdown_empty():
    md = core.render_markdown(core.group_commits([]), release="Unreleased")
    assert "## Unreleased\n\n_No notable changes._" in md
