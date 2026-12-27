"""The rules of scripts/check_changelog.py, on fixed texts (no git history needed)."""

import importlib.util

import pytest
from conftest import ROOT
from scratch_repo import PYPROJECT, commit_file, new_repo, run_git

spec = importlib.util.spec_from_file_location(
    "check_changelog", ROOT / "scripts" / "check_changelog.py"
)
check_changelog = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check_changelog)

FULL = "a" * 40
LINK = f"([`aaaaaaa`](https://github.com/tryph0n/hybrid-tracker/commit/{FULL}))"
DATA = "**[Data 2.7.0](https://github.com/tryph0n/hybrid-tracker/blob/main/cards/versions-nc.md#270):**"


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ('X = 1\nSCHEMA_VERSION = "10.0.1"  # note\n', "10.0.1"),
        ("COLUMNS = []\n", None),
        ('    SCHEMA_VERSION = "2.7.0"\n', None),
    ],
)
def test_schema_version_reads_the_literal_assignment(source, expected):
    assert check_changelog.schema_version(source) == expected


def test_missing_data_versions_names_each_version_with_no_entry_sorted():
    text = f"- {DATA} add a table {LINK}\n- **Breaking:** **[Data 3.0.0](x):** y\n"
    missing = check_changelog.missing_data_versions({"2.7.0", "2.10.0", "2.9.0"}, text)
    assert missing == ["2.9.0", "2.10.0"]


def test_a_plain_mention_of_a_version_is_not_a_data_entry():
    text = "- Schema 2.7.0: a new table\n- Add the page [Data 2.7.0](x)\n"
    assert check_changelog.missing_data_versions({"2.7.0"}, text) == ["2.7.0"]


def changelog(entry, release="0.2.0"):
    return (
        f"# Changelog\n\n## [{release}] - 2026-12-01\n\n### Added\n\n{entry}\n\n"
        f"[{release}]: https://github.com/tryph0n/hybrid-tracker/releases/tag/v{release}\n"
    )


def test_a_wrapped_entry_is_read_as_one_entry():
    wrapped = f"- Add a long\n  line {LINK}"
    assert check_changelog.entries_without_commit_link(changelog(wrapped)) == []


@pytest.mark.parametrize(
    "entry",
    [
        "- Add x",
        f"- Add x {LINK} and more",
        "- Add x ([`aaaaaaa`](https://github.com/tryph0n/hybrid-tracker/pull/5))",
        f"- Add x ([`bbbbbbb`](https://github.com/tryph0n/hybrid-tracker/commit/{FULL}))",
    ],
)
def test_an_entry_with_no_commit_link_at_its_end_is_reported(entry):
    assert check_changelog.entries_without_commit_link(changelog(entry)) == [entry[2:]]


def test_only_release_sections_newer_than_0_1_0_are_checked():
    old = changelog("- Written by hand", release="0.1.0")
    unreleased = old.replace("## [0.1.0] - 2026-12-01", "## [Unreleased]")
    assert check_changelog.entries_without_commit_link(old) == []
    assert check_changelog.entries_without_commit_link(unreleased) == []


def schema_commit(repo, version, message):
    return commit_file(
        repo, "src/tracker/schema.py", f'SCHEMA_VERSION = "{version}"\n', message
    )


def release_commit(repo, version, text):
    (repo / "CHANGELOG.md").write_text(text, encoding="utf-8")
    commit_file(repo, "pyproject.toml", PYPROJECT.format(version), "build: release")


def test_a_data_version_with_a_trailer_passes_before_any_release(tmp_path):
    repo = new_repo(tmp_path)
    schema_commit(repo, "2.0.0", "feat(x): add y\n\nData-Version: 2.0.0 add y")
    assert check_changelog.problems(repo) == []


def test_a_data_version_with_no_trailer_fails(tmp_path):
    repo = new_repo(tmp_path)
    schema_commit(repo, "2.0.0", "feat(x): add y\n\nCloses #4")
    (found,) = check_changelog.problems(repo)
    problem, _, fix = found.partition(" Fix: ")
    assert problem == "Data 2.0.0: no data entry in the git-cliff draft."
    assert "`Data-Version: 2.0.0 <change>`" in fix
    assert "`commit_preprocessors` line of cliff.toml" in fix


def test_the_release_needs_the_data_entries_up_to_its_commit(tmp_path):
    repo = new_repo(tmp_path)
    schema_commit(repo, "2.0.0", "feat(x): add y\n\nData-Version: 2.0.0 add y")
    release_commit(repo, "0.2.0", "# Changelog\n")
    (found,) = check_changelog.problems(repo)
    problem, _, fix = found.partition(" Fix: ")
    assert problem == "Data 2.0.0: no data entry in CHANGELOG.md."
    assert "uv run git-cliff v0.1.0..HEAD" in fix
    release_commit(
        repo, "0.2.1", f"# Changelog\n\n- {DATA.replace('2.7.0', '2.0.0')}\n"
    )
    assert check_changelog.problems(repo) == []


def test_an_entry_of_a_release_with_no_commit_link_gets_the_form_of_the_link(tmp_path):
    repo = new_repo(tmp_path)
    release_commit(repo, "0.2.0", changelog("- Add x"))
    (found,) = check_changelog.problems(repo)
    problem, _, fix = found.partition(" Fix: ")
    assert problem == 'No commit link at the end of the entry "Add x".'
    assert "https://github.com/tryph0n/hybrid-tracker/commit/<" in fix


def test_a_data_version_after_the_release_waits_for_the_next_one(tmp_path):
    repo = new_repo(tmp_path)
    schema_commit(repo, "2.0.0", "feat(x): add y\n\nData-Version: 2.0.0 add y")
    release_commit(
        repo, "0.2.0", f"# Changelog\n\n- {DATA.replace('2.7.0', '2.0.0')}\n"
    )
    schema_commit(repo, "2.1.0", "feat(x): add z\n\nData-Version: 2.1.0 add z")
    assert check_changelog.problems(repo) == []


@pytest.mark.parametrize(
    ("trailer_on_2_0_0", "later_commit", "expected"),
    [
        (True, False, []),
        (True, True, []),
        (False, False, ["Data 2.0.0: no data entry in the git-cliff draft."]),
    ],
)
def test_the_draft_rule_reads_every_commit_after_v0_1_0_whatever_the_tags(
    tmp_path, trailer_on_2_0_0, later_commit, expected
):
    repo = new_repo(tmp_path)
    message = "feat(x): add y\n\n"
    message += "Data-Version: 2.0.0 add y" if trailer_on_2_0_0 else "Closes #4"
    schema_commit(repo, "2.0.0", message)
    release_commit(
        repo, "0.2.0", f"# Changelog\n\n- {DATA.replace('2.7.0', '2.0.0')}\n"
    )
    run_git(repo, "tag", "-a", "v0.2.0", "-m", "v0.2.0")
    if later_commit:
        schema_commit(repo, "2.1.0", "feat(x): add z\n\nData-Version: 2.1.0 add z")
    found = [p.partition(" Fix: ")[0] for p in check_changelog.problems(repo)]
    assert found == expected


@pytest.mark.parametrize(
    ("trailer", "right"),
    [
        ("Data-Version: 2.8.0 add y", True),
        ("Data-Version: 2.8.0", False),
        ("Data-Version: 2.8.0 ", False),
        ("Data-Version:2.8.0 add y", False),
        ("Data-Version: v2.8.0 add y", False),
        ("Data-Version: 2.8 add y", False),
    ],
)
def test_a_trailer_needs_a_colon_a_space_three_numbers_and_a_change(trailer, right):
    reason = check_changelog.form_problem(trailer)
    assert (reason is None) == right
    assert right or trailer in reason


@pytest.mark.parametrize(
    ("message", "fixes"),
    [
        ("feat(x): add y\n\nWhy.\n\nCloses #4\nData-Version: 2.8.0 add y", []),
        ("feat(x): add y\n\nData-Version: 2.8.0 add y\n\nWhy.", ["move it there."]),
        (
            "feat(x): add y\n\nData-Version: 2.8.0 add y\nData-Version: 2.8.0 add other",
            ["keep one."],
        ),
        ("feat(x): add y\n\nSee the line Data-Version: 2.8.0 add y in it.", []),
        ("feat(x): add y\n\nWhy.\nData-Version: 2.8.0 add y", []),
    ],
)
def test_the_trailers_of_a_message_are_alone_in_its_last_paragraph(message, fixes):
    found = check_changelog.layout_problems(message)
    assert [problem.partition(" Fix: ")[2] for problem in found] == fixes


@pytest.mark.parametrize(
    ("before", "after", "right"),
    [
        ("2.7.0", "2.8.0", True),
        (None, "2.8.0", True),
        ("2.8.0", "2.8.0", False),
        ("2.7.0", "2.9.0", False),
    ],
)
def test_a_trailer_needs_a_commit_that_sets_its_version(before, after, right):
    reason = check_changelog.place_problem("2.8.0", before, after)
    assert (reason is None) == right


@pytest.fixture
def three_commits(tmp_path):
    repo = new_repo(tmp_path)
    first = schema_commit(repo, "2.8.0", "feat(x): set the schema")
    second = commit_file(
        repo, "other.txt", "x\n", "fix(x): note\n\nData-Version: 2.8.0 add y"
    )
    third = schema_commit(repo, "2.9.0", "feat(x): add z\n\nData-Version: 2.9.0 add z")
    return repo, first, second, third


@pytest.mark.parametrize(
    ("base", "tag", "fix"),
    [
        (None, False, "`commit_preprocessors` line in cliff.toml"),
        ("first^", False, None),
        ("first", False, "in the trailer and in src/tracker/schema.py"),
        (None, True, "move the trailer to the commit that sets 2.8.0"),
    ],
)
def test_the_branch_rule_judges_the_commits_after_the_base_as_one_change(
    three_commits, base, tag, fix
):
    repo, first, second, third = three_commits
    if tag:
        run_git(repo, "tag", "-a", "v0.2.0", "-m", "v0.2.0", third)
    revision = {None: None, "first^": f"{first}^", "first": first}[base]
    base_id = revision and run_git(repo, "rev-parse", revision)
    found = check_changelog.problems(repo, base_id)
    if fix:
        assert len(found) == 1
        assert found[0].startswith(f"Commit {second[:7]}: trailer `Data-Version: 2.8.0")
        assert fix in found[0].partition(" Fix: ")[2]
    else:
        assert found == []


def test_the_check_reads_a_trailer_that_a_commit_preprocessor_adds(tmp_path):
    repo = new_repo(tmp_path)
    cliff = repo / "cliff.toml"
    line = (
        "    { pattern = '(?s)\\A([^\\n]*\\(#7\\).*)\\z',"
        ' replace = "${1}\\n\\nData-Version: 2.8.0 add y" },\n'
    )
    start = "commit_preprocessors = [\n"
    cliff.write_text(cliff.read_text().replace(start, start + line))
    other = commit_file(repo, "other.txt", "x\n", "fix(x): note (#7)")
    found = check_changelog.problems(repo)
    assert len(found) == 1
    assert found[0].startswith(
        f"Commit {other[:7]}: trailer `Data-Version: 2.8.0 add y`"
    )


@pytest.mark.parametrize(
    ("argv", "base_ref", "missing"),
    [(["nonexist"], None, "nonexist"), ([], "nobranch", "origin/nobranch")],
)
def test_a_base_that_the_clone_lacks_gives_one_message_not_a_traceback(
    tmp_path, monkeypatch, capsys, argv, base_ref, missing
):
    monkeypatch.setattr(check_changelog, "ROOT", new_repo(tmp_path))
    monkeypatch.setattr("sys.argv", ["check_changelog.py", *argv])
    monkeypatch.delenv("GITHUB_BASE_REF", raising=False)
    if base_ref:
        monkeypatch.setenv("GITHUB_BASE_REF", base_ref)
    assert check_changelog.main() == 1
    assert capsys.readouterr().out == (
        f"Cannot find the base of the pull request: {missing}; "
        "fetch it or pass a revision.\n"
    )


def test_a_commit_with_two_trailer_faults_gets_the_layout_reason_then_the_form_reason(
    tmp_path,
):
    repo = new_repo(tmp_path)
    sha = commit_file(
        repo, "other.txt", "x\n", "fix(x): note\n\nData-Version: 2.8 add y\n\nWhy."
    )
    found = check_changelog.problems(repo)
    assert len(found) == 2
    assert found[0].startswith(f"Commit {sha[:7]}: ")
    assert "last paragraph" in found[0]
    assert found[1].startswith(f"Commit {sha[:7]}: trailer `Data-Version: 2.8 add y`")


def test_main_prints_the_problem_and_fails_for_a_data_version_with_no_trailer(
    tmp_path, monkeypatch, capsys
):
    repo = new_repo(tmp_path)
    schema_commit(repo, "2.0.0", "feat(x): add y\n\nCloses #4")
    monkeypatch.setattr(check_changelog, "ROOT", repo)
    monkeypatch.setattr("sys.argv", ["check_changelog.py"])
    monkeypatch.delenv("GITHUB_BASE_REF", raising=False)
    assert check_changelog.main() == 1
    out = capsys.readouterr().out
    assert "Data 2.0.0: no data entry in the git-cliff draft" in out
    assert "The changelog check passed." not in out


@pytest.mark.parametrize(
    ("footers", "is_trailer"),
    [
        ("BREAKING CHANGE: the column x is removed\n", True),
        ("BREAKING-CHANGE: the column x is removed\n", True),
        ("BREAKING CHANGE: the column x\nis removed\n", True),
        ("Refs: the column x\nis removed\n", True),
        ("Why the column x is removed.\n", False),
        ("Refs the column x.\n", False),
        ("The column x is removed.\nNote: see y\n", False),
    ],
    ids=[
        "after-breaking-change",
        "after-breaking-hyphen",
        "after-breaking-value-on-two-lines",
        "after-value-on-two-lines",
        "after-text",
        "after-text-that-starts-with-a-word",
        "after-a-footer-form-inside-text",
    ],
)
def test_a_data_version_line_is_a_trailer_after_a_footer_and_its_lines_only(
    footers, is_trailer
):
    message = f"feat(x): remove y\n\n{footers}Data-Version: 3.0.0 remove the column x"

    assert [line for line, _ in check_changelog.find_trailers(message)] == (
        ["Data-Version: 3.0.0 remove the column x"] if is_trailer else []
    )


def test_a_trailer_after_breaking_change_gets_the_form_and_place_checks(tmp_path):
    repo = new_repo(tmp_path)
    other = commit_file(
        repo,
        "other.txt",
        "x\n",
        "feat(x): remove y\n\nBREAKING CHANGE: the column x is removed\n"
        "Data-Version: 3.0.0",
    )

    (found,) = check_changelog.problems(repo)
    assert found.startswith(
        f"Commit {other[:7]}: trailer `Data-Version: 3.0.0` has a wrong form, "
        "expected `Data-Version: X.Y.Z <change>`"
    )
