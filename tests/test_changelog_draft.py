"""The git-cliff settings of cliff.toml: groups, hidden commits, entries and data entries."""

import re
import shutil
import subprocess

import pytest
from conftest import ROOT
from scratch_repo import CLIFF, commit_file, draft, new_repo, run_git

COMMITS = [
    "docs: describe z (#1)",
    "ci: pin an action (#2)",
    "test: add a test (#3)",
    "style: tidy a file (#4)",
    "chore: clean up (#5)",
    "data: refresh live sources",
    "Initial commit",
    "fix(x): handle null (#6)",
    "feat(x): remove the column q (#7)",
    "perf(x): drop a copy (#8)",
    (
        "feat(x): add the table z (#9)\n\nWhy.\n\nCloses #9\n"
        "Data-Version: 2.8.0 add the table z"
    ),
    "feat(x)!: add the column w (#10)\n\nWhy.\n\nData-Version: 2.9.0 add the column w",
    (
        "feat(x): rename the column a (#11)\n\nWhy.\n\n"
        "Data-Version: 3.0.0 rename the column a to b"
    ),
    "refactor(x)!: split the module (#12)",
    "refactor(y): tidy the module (#13)",
    "docs!: change the format of the file (#14)",
    "feat(x): add a plain thing (#15)",
]


@pytest.fixture(scope="module")
def drafted(tmp_path_factory):
    repo = new_repo(tmp_path_factory.mktemp("repo"))
    ids = {}
    for index, message in enumerate(COMMITS):
        ids[message] = commit_file(repo, f"f{index}.txt", "x\n", message)
    return draft(repo), ids


def entries(text):
    """The entries of each group of a draft, in order, with the group names."""
    groups = {}
    for line in text.splitlines():
        if line.startswith("### "):
            current = groups.setdefault(line[4:], [])
        elif line.startswith("- "):
            current.append(line[2:])
    return groups


def link(ids, message):
    full = ids[message]
    return f"([`{full[:7]}`](https://github.com/tryph0n/hybrid-tracker/commit/{full}))"


def test_the_groups_come_in_the_order_of_common_changelog(drafted):
    assert list(entries(drafted[0])) == ["Changed", "Added", "Removed", "Fixed"]


def test_a_heading_and_a_link_definition_frame_the_release(drafted):
    text = drafted[0]
    assert text.startswith("# Changelog\n\n## [0.2.0] - ")
    assert text.rstrip().endswith(
        "[0.2.0]: https://github.com/tryph0n/hybrid-tracker/releases/tag/v0.2.0"
    )


def test_a_hidden_type_and_a_commit_that_is_not_conventional_show_nothing(drafted):
    text = drafted[0].lower()
    hidden = ["describe z", "pin an action", "add a test", "tidy a file", "clean up"]
    hidden += ["refresh live sources", "initial commit"]
    assert [word for word in hidden if word in text] == []


def test_each_entry_ends_with_one_link_to_its_commit_and_has_no_number(drafted):
    text = drafted[0]
    shown = [entry for group in entries(text).values() for entry in group]
    assert len(shown) == 10
    for entry in shown:
        assert re.search(r"\(\[`[0-9a-f]{7}`\]\(\S+/commit/[0-9a-f]{40}\)\)$", entry)
        assert entry.count("/commit/") == 1
        assert not re.search(r"\(#\d+\)|^(feat|fix|refactor)", entry)


def test_a_breaking_change_of_any_type_comes_first_in_changed(drafted):
    text, ids = drafted
    assert entries(text)["Changed"] == [
        f"**Breaking:** change the format of the file {link(ids, 'docs!: change the format of the file (#14)')}",
        f"**Breaking:** split the module {link(ids, 'refactor(x)!: split the module (#12)')}",
        f"Tidy the module {link(ids, 'refactor(y): tidy the module (#13)')}",
    ]


def test_a_data_entry_replaces_the_entry_of_its_commit(drafted):
    text, ids = drafted
    card = "https://github.com/tryph0n/hybrid-tracker/blob/main/cards/versions-nc.md"
    added = entries(text)["Added"]
    assert added == [
        (
            f"**Breaking:** **[Data 3.0.0]({card}#300):** rename the column a to b "
            f"{link(ids, COMMITS[12])}"
        ),
        f"**[Data 2.9.0]({card}#290):** add the column w {link(ids, COMMITS[11])}",
        f"**[Data 2.8.0]({card}#280):** add the table z {link(ids, COMMITS[10])}",
        f"Add a plain thing {link(ids, 'feat(x): add a plain thing (#15)')}",
    ]
    assert "Add the table z" not in text


def test_a_remove_commit_goes_to_removed_and_a_fix_to_fixed(drafted):
    text, ids = drafted
    groups = entries(text)
    assert groups["Removed"] == [
        f"Drop a copy {link(ids, 'perf(x): drop a copy (#8)')}",
        f"Remove the column q {link(ids, 'feat(x): remove the column q (#7)')}",
    ]
    assert groups["Fixed"] == [f"Handle null {link(ids, 'fix(x): handle null (#6)')}"]


def test_the_draft_is_the_same_with_no_network(tmp_path):
    repo = new_repo(tmp_path)
    commit_file(repo, "a.txt", "x\n", "feat(x): add a thing (#1)")
    unshare = shutil.which("unshare")
    if unshare is None:
        pytest.skip("unshare is not available")
    offline = subprocess.run(
        [unshare, "-rn", str(CLIFF), "v0.1.0..HEAD", "--tag", "v0.2.0"],
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
    )
    if offline.returncode != 0:
        pytest.skip("a network namespace is not allowed here")
    assert offline.stdout == draft(repo)


def has_history():
    tags = run_git(ROOT, "tag", "-l", "v0.1.0")
    return (
        tags == "v0.1.0"
        and run_git(ROOT, "rev-parse", "--is-shallow-repository") == "false"
    )


PAST_PULLS = [128, 139, 163, 167, 186, 193, 220, 222]


def release_section(text, marker):
    """The release section of a draft that holds the marker."""
    sections = re.split(r"(?m)^(?=## )", text)
    return next(section for section in sections if marker in section)


def check_the_eight_data_entries(text):
    """Check the eight past data entries, their card links and their order."""
    past = {f"2.{minor}.0" for minor in range(8)}
    versions = re.findall(r"\*\*\[Data (\d\.\d\.\d)\]\(([^)]*)\)", text)
    assert sorted(v for v, _ in versions if v in past) == sorted(past)
    added = entries(release_section(text, "[Data 2.0.0]"))["Added"]
    position = next(i for i, entry in enumerate(added) if "[Data 2.0.0]" in entry)
    assert all(entry.startswith("**Breaking:**") for entry in added[: position + 1])
    assert added[position].startswith(
        "**Breaking:** **[Data 2.0.0](https://github.com/tryph0n/hybrid-tracker/"
        "blob/main/cards/versions-open.md#200):**"
    )
    for version, url in versions:
        if version in past and version != "2.0.0":
            assert url.endswith(f"/cards/versions-nc.md#{version.replace('.', '')}")


def test_the_eight_data_entries_stay_once_each_after_a_release(tmp_path):
    repo = new_repo(tmp_path)
    for number in PAST_PULLS:
        commit_file(
            repo, f"p{number}.txt", "x\n", f"feat(x): add p{number} (#{number})"
        )
    run_git(repo, "tag", "-a", "v0.2.0", "-m", "v0.2.0")
    commit_file(repo, "later.txt", "x\n", "feat(x): add a later thing")
    check_the_eight_data_entries(draft(repo, tag="v0.3.0"))


@pytest.mark.skipif(not has_history(), reason="needs the full git history")
def test_the_history_gives_the_eight_data_entries_once_each():
    check_the_eight_data_entries(draft(ROOT))
