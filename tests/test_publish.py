"""Publish to the public datasets: commits, read-back and tags, with a fake HfApi."""

import hashlib
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest
from huggingface_hub import CommitOperationAdd, CommitOperationDelete
from huggingface_hub.errors import HfHubHTTPError

from tracker import sources
from tracker.errors import UserError
from tracker.pipeline import publish
from tracker.sources import family_sources

pytestmark = pytest.mark.disable_socket

OPEN = publish.DATASETS["open"]
NC = publish.DATASETS["nc"]
VERSION = f"v{publish.SCHEMA_VERSION}"


def http_error(status: int) -> HfHubHTTPError:
    response = SimpleNamespace(status_code=status, headers={}, request=None)
    return HfHubHTTPError(f"HTTP {status}", response=response)


class FakeHfApi:
    """In-memory Hub: files of `main`, one snapshot per commit, and tags.

    `delete_tag` fails the test, so a run that calls it is caught.
    """

    def __init__(self, tmp_path: Path) -> None:
        self.tmp_path = tmp_path
        self.main: dict[str, dict[str, bytes]] = {}
        self.snapshots: dict[str, dict[str, bytes]] = {}
        self.tags: dict[str, dict[str, str]] = {}
        self.tag_calls: list[tuple[str, str, str]] = []
        self.tag_error: Exception | None = None
        self.corrupt: str | None = None
        self.skip: str | None = None
        self.keep: str | None = None
        self.messages: list[str] = []
        self.no_lfs: set[str] = set()

    def get_paths_info(self, repo_id, paths, *, repo_type):
        assert repo_type == "dataset"
        files = self.main.get(repo_id, {})
        return [
            SimpleNamespace(
                path=path,
                lfs=None
                if path in self.no_lfs
                else SimpleNamespace(sha256=hashlib.sha256(files[path]).hexdigest()),
            )
            for path in paths
            if path in files
        ]

    def list_repo_files(self, repo_id, *, repo_type, revision=None):
        assert repo_type == "dataset"
        files = self.snapshots[revision] if revision else self.main.get(repo_id, {})
        return sorted(files)

    def create_commit(self, *, repo_id, repo_type, operations, commit_message):
        assert repo_type == "dataset"
        self.messages.append(commit_message)
        files = dict(self.main.get(repo_id, {}))
        for op in operations:
            if isinstance(op, CommitOperationAdd):
                if op.path_in_repo != self.skip:
                    files[op.path_in_repo] = (
                        b"corrupt"
                        if op.path_in_repo == self.corrupt
                        else op.path_or_fileobj
                    )
            else:
                assert isinstance(op, CommitOperationDelete)
                if op.path_in_repo != self.keep:
                    del files[op.path_in_repo]
        oid = f"{repo_id}@{len(self.snapshots) + 1}"
        self.main[repo_id] = files
        self.snapshots[oid] = files
        return SimpleNamespace(oid=oid)

    def hf_hub_download(self, repo_id, filename, *, revision, repo_type, cache_dir):
        assert repo_type == "dataset"
        target = Path(cache_dir) / filename
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(self.snapshots[revision][filename])
        return str(target)

    def list_repo_refs(self, repo_id, *, repo_type):
        assert repo_type == "dataset"
        names = self.tags.get(repo_id, {})
        return SimpleNamespace(tags=[SimpleNamespace(name=name) for name in names])

    def create_tag(self, repo_id, *, tag, revision, repo_type, exist_ok):
        assert repo_type == "dataset"
        assert exist_ok is False
        self.tag_calls.append((repo_id, tag, revision))
        if self.tag_error:
            raise self.tag_error
        self.tags.setdefault(repo_id, {})[tag] = revision

    def delete_tag(self, *args, **kwargs):
        raise AssertionError("delete_tag must never be called")


@pytest.fixture
def api(tmp_path):
    return FakeHfApi(tmp_path)


@pytest.fixture
def build(tmp_path):
    folder = tmp_path / "build"
    for family in ("open", "nc"):
        (folder / family).mkdir(parents=True)
        for name in ("events.parquet", "events.csv"):
            (folder / family / name).write_bytes(f"{family} {name}".encode())
        pd.DataFrame({"source": family_sources(family)}).to_parquet(
            folder / family / "sources.parquet"
        )
    return folder


def publish_both(api, build):
    for family in ("open", "nc"):
        publish.run(family, build, api)


def test_a_new_schema_version_creates_one_tag_per_dataset(api, build):
    publish_both(api, build)

    assert [(repo, tag) for repo, tag, _ in api.tag_calls] == [
        (OPEN, VERSION),
        (NC, VERSION),
    ]
    for repo in (OPEN, NC):
        assert api.snapshots[api.tags[repo][VERSION]] == api.main[repo]


def test_the_card_credits_only_the_sources_of_the_sources_table(api, build):
    left_out = sources.SOURCES["leiden"]
    kept = sources.SOURCES["eodi"]
    pd.DataFrame({"source": ["eodi"]}).to_parquet(build / "open" / "sources.parquet")

    publish.run("open", build, api)

    card = api.main[OPEN]["README.md"].decode("utf-8")
    assert kept.citation in card
    assert left_out.citation not in card
    assert left_out.homepage not in card


def test_the_same_schema_version_creates_no_tag_and_moves_none(api, build):
    publish_both(api, build)
    tags = {repo: dict(tags) for repo, tags in api.tags.items()}
    api.tag_calls.clear()
    (build / "open" / "events.parquet").write_bytes(b"newer rows")

    publish_both(api, build)

    assert api.tag_calls == []
    assert api.tags == tags
    assert api.main[OPEN]["events.parquet"] == b"newer rows"


def test_a_refused_tag_warns_and_writes_the_tag_and_the_commit(
    api, build, tmp_path, monkeypatch, caplog
):
    api.tag_error = http_error(403)
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))

    publish_both(api, build)

    assert api.tags == {}
    text = summary.read_text(encoding="utf-8")
    for repo in (OPEN, NC):
        assert f"Could not create the tag {VERSION} on {repo}" in text
    assert "read-back passed" in text
    assert any(record.levelname == "WARNING" for record in caplog.records)
    oids = [oid for _, _, oid in api.tag_calls]
    assert all(oid in text for oid in oids)


def test_a_failed_tag_list_warns_and_creates_nothing(api, build, tmp_path, monkeypatch):
    def refuse(*args, **kwargs):
        raise http_error(500)

    api.list_repo_refs = refuse
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))

    publish.run("open", build, api)

    assert api.tag_calls == []
    assert "Could not list the tags" in summary.read_text(encoding="utf-8")


def test_the_first_open_publish_removes_the_legacy_csv_files(api, build):
    api.main[OPEN] = {
        "eodi.csv": b"old",
        "leiden.csv": b"old",
        ".gitattributes": b"attributes",
    }
    api.snapshots["old-v2"] = dict(api.main[OPEN])

    publish.run("open", build, api)

    assert sorted(api.main[OPEN]) == [
        ".gitattributes",
        "README.md",
        "events.csv",
        "events.parquet",
        "sources.parquet",
    ]
    assert api.snapshots["old-v2"]["eodi.csv"] == b"old"


def test_a_second_publish_has_no_delete(api, build):
    publish.run("open", build, api)
    deleted = []
    create = api.create_commit

    def spy(**kwargs):
        deleted.extend(
            op for op in kwargs["operations"] if isinstance(op, CommitOperationDelete)
        )
        return create(**kwargs)

    api.create_commit = spy
    publish.run("open", build, api)

    assert deleted == []


def test_the_nc_dataset_gets_no_legacy_delete(api, build):
    api.main[NC] = {"eodi.csv": b"old file"}

    publish.run("nc", build, api)

    assert api.main[NC]["eodi.csv"] == b"old file"
    assert "README.md" in api.main[NC]


def test_the_read_back_fails_on_a_file_that_differs_on_the_hub(api, build):
    api.corrupt = "events.parquet"

    with pytest.raises(UserError, match="events.parquet differs"):
        publish.run("open", build, api)

    assert api.tag_calls == []


def test_the_read_back_fails_on_a_file_that_the_upload_skipped(api, build):
    api.skip = "sources.parquet"

    with pytest.raises(UserError, match="sources.parquet is missing"):
        publish.run("open", build, api)


def test_a_build_folder_without_the_events_table_stops(api, build):
    (build / "nc" / "events.parquet").unlink()

    with pytest.raises(UserError, match="events.parquet"):
        publish.run("nc", build, api)

    assert api.main == {}


def test_the_read_back_fails_on_a_legacy_file_that_is_still_there(api, build):
    api.main[OPEN] = {"eodi.csv": b"old", "leiden.csv": b"old"}
    api.keep = "eodi.csv"

    with pytest.raises(UserError, match="eodi.csv is still in"):
        publish.run("open", build, api)


def test_a_missing_build_folder_stops_with_the_build_hint(api, tmp_path):
    with pytest.raises(UserError, match="run `tracker build`"):
        publish.run("open", tmp_path / "nonexistent", api)

    assert api.main == {}


def test_the_commit_message_gives_the_code_commit_and_the_run_link(
    api, build, monkeypatch
):
    monkeypatch.setenv("GITHUB_SHA", "a" * 40)
    monkeypatch.setenv("GITHUB_SERVER_URL", "https://github.com")
    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/repo")
    monkeypatch.setenv("GITHUB_RUN_ID", "123")

    publish.run("open", build, api)

    message = (
        f"data: publish schema {publish.SCHEMA_VERSION}\n\nCode: {'a' * 40}\n"
        "Run: https://github.com/owner/repo/actions/runs/123"
    )
    assert api.messages == [message]


def test_outside_a_run_the_commit_message_is_the_schema_line(api, build, monkeypatch):
    for variable in (
        "GITHUB_SHA",
        "GITHUB_SERVER_URL",
        "GITHUB_REPOSITORY",
        "GITHUB_RUN_ID",
    ):
        monkeypatch.delenv(variable, raising=False)

    publish.run("open", build, api)

    assert api.messages == [f"data: publish schema {publish.SCHEMA_VERSION}"]


MONTH_FILES = ("gnss_interference/2026-10.parquet", "gnss_interference/2026-11.parquet")


def add_months(build, family="nc"):
    (build / family / "gnss_interference").mkdir(exist_ok=True)
    for name in MONTH_FILES:
        (build / family / name).write_bytes(b"month " + name.encode())


def sent_paths(api):
    paths = []
    create = api.create_commit

    def spy(**kwargs):
        paths.append([op.path_in_repo for op in kwargs["operations"]])
        return create(**kwargs)

    api.create_commit = spy
    return paths


def test_a_publish_sends_only_the_month_files_that_changed(api, build):
    add_months(build)
    paths = sent_paths(api)
    publish.run("nc", build, api)
    assert set(MONTH_FILES) <= set(paths[0])

    (build / "nc" / MONTH_FILES[1]).write_bytes(b"november changed")
    publish.run("nc", build, api)

    assert [name for name in paths[1] if "/" in name] == [MONTH_FILES[1]]
    assert api.main[NC][MONTH_FILES[0]] == b"month " + MONTH_FILES[0].encode()
    assert api.main[NC][MONTH_FILES[1]] == b"november changed"


def test_the_nc_card_declares_the_month_files_when_the_commit_sends_none(api, build):
    add_months(build)
    publish.run("nc", build, api)
    paths = sent_paths(api)

    publish.run("nc", build, api)

    assert [name for name in paths[0] if "/" in name] == []
    assert set(MONTH_FILES) <= set(api.main[NC])
    card = api.main[NC]["README.md"].decode("utf-8")
    assert "  - config_name: gnss_interference\n" in card
    assert "        path: gnss_interference/*.parquet\n" in card


def test_a_hidden_sub_folder_of_the_build_folder_is_not_sent(api, build):
    add_months(build)
    (build / "nc" / ".hidden").mkdir()
    (build / "nc" / ".hidden" / "y.parquet").write_bytes(b"hidden")
    paths = sent_paths(api)

    publish.run("nc", build, api)

    assert ".hidden/y.parquet" not in paths[0]
    assert ".hidden/y.parquet" not in api.main[NC]


def test_a_month_file_that_the_hub_keeps_with_no_lfs_hash_is_sent_again(api, build):
    add_months(build)
    publish.run("nc", build, api)
    api.no_lfs.add(MONTH_FILES[0])
    paths = sent_paths(api)

    publish.run("nc", build, api)

    assert [name for name in paths[0] if "/" in name] == [MONTH_FILES[0]]


def add_many_months(build, count, family="nc"):
    (build / family / "gnss_interference").mkdir(exist_ok=True)
    for index in range(count):
        name = f"gnss_interference/2020-{index:03d}.parquet"
        (build / family / name).write_bytes(b"month " + name.encode())


def months_of(commit):
    return [name for name in commit if "/" in name]


@pytest.mark.parametrize(
    ("family", "deletes", "extra_months", "commits"),
    [
        ("open", 2, 0, 1),
        ("open", 2, 1, 2),
        ("open", 2, 11, 3),
    ],
    ids=["at-limit", "one-over", "months-fill-two-commits"],
)
def test_a_publish_splits_into_commits_only_over_the_limit(
    api, build, family, deletes, extra_months, commits
):
    limit = 10
    api.main[publish.DATASETS[family]] = {"eodi.csv": b"old", "leiden.csv": b"old"}
    tables = 4
    add_many_months(build, limit - tables - deletes + extra_months, family)
    sent = sent_paths(api)

    publish.publish_family(api, family, build / family, limit=limit)

    assert len(sent) == commits
    assert all(len(commit) <= limit for commit in sent)
    assert {"events.parquet", "events.csv", "sources.parquet", "README.md"} <= set(
        sent[-1]
    )
    assert all(months_of(commit) == commit for commit in sent[:-1])
    repo = publish.DATASETS[family]
    assert api.main[repo]["gnss_interference/2020-000.parquet"] == (
        b"month gnss_interference/2020-000.parquet"
    )
    assert set(api.main[repo]) >= {n for c in sent for n in c} - {
        "eodi.csv",
        "leiden.csv",
    }
    assert "eodi.csv" not in api.main[repo]
    assert api.tags[repo][VERSION] == f"{repo}@{commits}"
    assert api.tag_calls == [(repo, VERSION, f"{repo}@{commits}")]


def test_a_last_commit_over_the_limit_stops_before_any_commit(api, build):
    with pytest.raises(UserError, match="4 files in the last commit: the limit is 3"):
        publish.publish_family(api, "nc", build / "nc", limit=3)

    assert api.main == {}


def test_a_failed_second_commit_stops_with_no_tag_and_the_next_run_finishes(api, build):
    limit = 10
    add_many_months(build, 8, "nc")
    create = api.create_commit
    calls = []

    def failing(**kwargs):
        calls.append(kwargs)
        if len(calls) == 2:
            raise http_error(500)
        return create(**kwargs)

    api.create_commit = failing

    with pytest.raises(HfHubHTTPError):
        publish.publish_family(api, "nc", build / "nc", limit=limit)

    assert len(calls) == 2
    assert api.tag_calls == []
    assert "README.md" not in api.main[NC]
    first = set(api.main[NC])
    assert len(first) == 8

    api.create_commit = create
    sent = sent_paths(api)
    publish.publish_family(api, "nc", build / "nc", limit=limit)

    assert len(sent) == 1
    assert set(sent[0]) == {
        "events.parquet",
        "events.csv",
        "sources.parquet",
        "README.md",
    }
    assert api.tag_calls == [(NC, VERSION, f"{NC}@2")]


def test_a_failed_read_back_of_the_first_commit_makes_no_second_commit(api, build):
    add_many_months(build, 8, "nc")
    api.corrupt = "gnss_interference/2020-000.parquet"
    sent = sent_paths(api)

    with pytest.raises(UserError, match="2020-000.parquet differs"):
        publish.publish_family(api, "nc", build / "nc", limit=10)

    assert len(sent) == 1
    assert api.tag_calls == []
