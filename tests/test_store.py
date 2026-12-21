"""The raw store client: local back end, and the Hugging Face back end with a fake API."""

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import httpx2
import pandas as pd
import pytest
from huggingface_hub import CommitOperationAdd, RepoFile, RepoFolder
from huggingface_hub.errors import (
    HfHubHTTPError,
    LocalEntryNotFoundError,
    RemoteEntryNotFoundError,
)
from huggingface_hub.file_download import repo_folder_name

from tracker import clock, store
from tracker.layout import month_path
from tracker.store import (
    HfBackend,
    LocalBackend,
    Payload,
    Store,
    StoreError,
    StoreQuotaError,
    hub_gave_no_answer,
    open_store,
)

pytestmark = pytest.mark.disable_socket

URL = "https://example.org/register.csv"


def payload(
    content: bytes = b"a,b\n1,2\n", source: str = "eodi", name: str = "register.csv"
):
    return Payload(source=source, name=name, content=content, url=URL, status=200)


def set_clock(monkeypatch, stamp: str) -> None:
    now = pd.Timestamp(stamp, tz="UTC")
    monkeypatch.setattr(clock, "utc_now", lambda: now)


@pytest.fixture(autouse=True)
def fixed_clock(monkeypatch):
    set_clock(monkeypatch, "2026-03-05 10:00:00")


@pytest.fixture
def local(tmp_path):
    return Store(LocalBackend(tmp_path))


def manifest_lines(
    root: Path, source: str = "eodi", month: str = "2026/03"
) -> list[dict]:
    text = (root / "raw" / source / month / "manifest.jsonl").read_text()
    return [json.loads(row) for row in text.splitlines()]


def test_save_writes_payload_and_manifest_line(local, tmp_path):
    line = local.save(payload())
    assert (tmp_path / "raw/eodi/2026/03/05/register.csv").read_bytes() == b"a,b\n1,2\n"
    (written,) = manifest_lines(tmp_path)
    assert written == line
    assert written["source"] == "eodi"
    assert written["name"] == "register.csv"
    assert written["sha256"] == hashlib.sha256(b"a,b\n1,2\n").hexdigest()
    assert written["url"] == URL
    assert written["fetched_at"] == "2026-03-05T10:00:00+00:00"
    assert written["status"] == 200
    assert written["stored"] is True


def test_same_bytes_write_no_payload_but_a_check_line(local, tmp_path, monkeypatch):
    local.save(payload())
    set_clock(monkeypatch, "2026-03-06 10:00:00")
    line = local.save(payload())
    assert not (tmp_path / "raw/eodi/2026/03/06").exists()
    first, check = manifest_lines(tmp_path)
    assert check == line
    assert check["stored"] is False
    assert check["sha256"] == first["sha256"]
    assert check["fetched_at"] == "2026-03-06T10:00:00+00:00"
    assert check["path"] == first["path"]


def test_changed_bytes_are_stored_again_and_latest_is_the_new_one(local, monkeypatch):
    local.save(payload(b"v1"))
    set_clock(monkeypatch, "2026-03-06 10:00:00")
    local.save(payload(b"v2"))
    assert local.latest("eodi", "register.csv") == b"v2"
    assert [line["stored"] for line in local.manifest("eodi")] == [True, True]


def test_reverting_to_older_bytes_is_stored_again(local, monkeypatch):
    local.save(payload(b"v1"))
    set_clock(monkeypatch, "2026-03-06 10:00:00")
    local.save(payload(b"v2"))
    set_clock(monkeypatch, "2026-03-07 10:00:00")
    local.save(payload(b"v1"))
    assert len(local.payloads("eodi")) == 3


def test_latest_is_none_for_an_unknown_source(local):
    assert local.latest("eodi", "register.csv") is None
    assert local.manifest("eodi") == []


def test_latest_looks_across_months_and_is_per_file(local, monkeypatch):
    local.save(payload(b"old"))
    local.save(payload(b"other", name="other.json"))
    set_clock(monkeypatch, "2026-05-01 00:00:00")
    local.save(payload(b"old"))
    assert local.latest("eodi", "register.csv") == b"old"
    assert local.latest("eodi", "other.json") == b"other"
    assert len(local.manifest("eodi")) == 3


def test_manifest_is_one_file_per_source_and_month(local, tmp_path, monkeypatch):
    local.save(payload())
    local.save(payload(source="leiden", name="events.json"))
    set_clock(monkeypatch, "2026-04-01 00:00:00")
    local.save(payload(b"new"))
    assert (tmp_path / "raw/eodi/2026/03/manifest.jsonl").is_file()
    assert (tmp_path / "raw/eodi/2026/04/manifest.jsonl").is_file()
    assert (tmp_path / "raw/leiden/2026/03/manifest.jsonl").is_file()
    assert [line["fetched_at"][:7] for line in local.manifest("eodi")] == [
        "2026-03",
        "2026-04",
    ]


def test_save_many_dedups_inside_one_group(local):
    lines = local.save_many([payload(b"x"), payload(b"x"), payload(b"y", name="b.csv")])
    assert [line["stored"] for line in lines] == [True, False, True]


@pytest.mark.parametrize(("payloads", "refused"), [(97, True), (96, False)])
def test_extra_files_go_in_the_commit_of_the_payloads_and_count_in_the_limit(
    local, payloads, refused
):
    local.save_many([payload(b"x")], {"clean/a.bin": b"a"})
    assert (local.backend.root / "clean/a.bin").read_bytes() == b"a"

    many = [payload(bytes([i]), name=f"f{i}.bin") for i in range(payloads)]
    extras = {"clean/b.bin": b"b", "clean/c.bin": b"c"}
    if refused:
        with pytest.raises(StoreError, match="keep it under"):
            local.save_many(many, extras)
        assert not (local.backend.root / "clean/b.bin").exists()
        assert len(local.manifest("eodi")) == 1
    else:
        local.save_many(many, extras)
        assert (local.backend.root / "clean/b.bin").read_bytes() == b"b"
        assert len(local.manifest("eodi")) == 1 + payloads


def test_open_store_from_environment(tmp_path):
    chosen = open_store({"TRACKER_STORE": "local", "TRACKER_STORE_DIR": str(tmp_path)})
    assert isinstance(chosen.backend, LocalBackend)
    assert chosen.backend.root == tmp_path


@pytest.mark.parametrize(
    ("env", "message"),
    [
        ({"TRACKER_STORE": "s3"}, "must be 'local' or 'hf'"),
        ({"TRACKER_STORE": "local"}, "must name the folder"),
    ],
)
def test_open_store_rejects_a_bad_environment(env, message):
    with pytest.raises(StoreError, match=message):
        open_store(env)


def test_open_store_hf_uses_the_default_repo():
    chosen = open_store({"TRACKER_STORE": "hf"})
    assert isinstance(chosen.backend, HfBackend)
    assert chosen.backend.repo_id == store.DEFAULT_HF_REPO
    other = open_store({"TRACKER_STORE": "hf", "TRACKER_STORE_REPO": "me/other"})
    assert other.backend.repo_id == "me/other"


class FakeHfApi:
    """In-memory stand-in for HfApi: commits (id to files), a disk cache, and a log of requests.

    The signatures of the methods are those of `HfApi`. `down` is raised by the
    requests to the Hub, and by a download that is not in the cache (as the
    library does), to stand for a Hub that does not answer.
    """

    def __init__(self, tmp_path: Path, error: Exception | None = None) -> None:
        self.cache = tmp_path / "cache"
        self.history: dict[str, dict[str, bytes]] = {"c0": {}}
        self.head = "c0"
        self.commits: list[dict] = []
        self.error = error
        self.down: Exception | None = None
        self.requests: list[tuple] = []
        self.pointers: set[tuple[str, str]] = set()

    @property
    def files(self) -> dict[str, bytes]:
        return self.history[self.head]

    def write_elsewhere(self, files: dict[str, bytes]) -> None:
        """Another writer makes a commit on top of the head."""
        previous = self.head
        self.head = f"c{len(self.history)}"
        self.history[self.head] = {**self.history[previous], **files}

    def requests_of(self, kind: str) -> list[tuple]:
        return [r for r in self.requests if r[0] == kind]

    def dataset_info(
        self,
        repo_id,
        *,
        revision=None,
        timeout=None,
        files_metadata=False,
        expand=None,
        token=None,
    ):
        self.requests.append(("info", None))
        if self.down:
            raise self.down
        return SimpleNamespace(sha=self.head)

    def hf_hub_download(
        self, repo_id, filename, *, repo_type=None, revision=None, cache_dir=None
    ):
        assert repo_type == "dataset"
        commit = self.head if revision in (None, "main") else revision
        folder = Path(cache_dir) / repo_folder_name(
            repo_id=repo_id, repo_type=repo_type
        )
        pointer = folder / "snapshots" / commit / filename
        if (commit, filename) in self.pointers:
            return str(pointer)
        self.requests.append(("download", filename, revision))
        if self.down:
            raise LocalEntryNotFoundError("no answer and not in the cache")
        if filename not in self.history[commit]:
            raise RemoteEntryNotFoundError(filename, response=http_error(404).response)
        content = self.history[commit][filename]
        entry = self.entry(filename, content)
        blob = folder / "blobs" / (entry.lfs.sha256 if entry.lfs else entry.blob_id)
        blob.parent.mkdir(parents=True, exist_ok=True)
        blob.write_bytes(content)
        pointer.parent.mkdir(parents=True, exist_ok=True)
        pointer.write_bytes(content)
        self.pointers.add((commit, filename))
        return str(pointer)

    @staticmethod
    def entry(path: str, content: bytes) -> RepoFile:
        lfs = None
        if path.endswith(".parquet"):
            lfs = {
                "size": len(content),
                "oid": hashlib.sha256(content).hexdigest(),
                "pointerSize": 130,
            }
        return RepoFile(
            path=path,
            size=len(content),
            oid=hashlib.sha1(content).hexdigest(),
            lfs=lfs,
        )

    def list_repo_tree(
        self,
        repo_id,
        path_in_repo=None,
        *,
        recursive=False,
        expand=False,
        revision=None,
        repo_type=None,
    ):
        assert repo_type == "dataset"
        self.requests.append(("tree", path_in_repo, revision))
        if self.down:
            raise self.down
        files = self.history[self.head if revision is None else revision]
        prefix = f"{path_in_repo}/"
        entries: dict[str, object] = {}
        for path, content in sorted(files.items()):
            if not path.startswith(prefix):
                continue
            first, _, rest = path[len(prefix) :].partition("/")
            if rest:
                entries[first] = RepoFolder(path=f"{prefix}{first}", oid="tree")
            else:
                entries[first] = self.entry(path, content)
        if not entries:
            raise RemoteEntryNotFoundError(
                path_in_repo, response=http_error(404).response
            )
        return list(entries.values())

    def create_commit(
        self, *, repo_id, repo_type, operations, commit_message, parent_commit=None
    ):
        self.commits.append(
            {"repo_id": repo_id, "repo_type": repo_type, "ops": operations}
        )
        if self.error:
            raise self.error
        if parent_commit is not None and parent_commit != self.head:
            raise http_error(412)
        changed = {}
        for op in operations:
            assert isinstance(op, CommitOperationAdd)
            changed[op.path_in_repo] = op.path_or_fileobj
        previous = self.head
        self.head = f"c{len(self.history)}"
        self.history[self.head] = {**self.history[previous], **changed}
        return SimpleNamespace(oid=self.head)


@pytest.fixture
def fake(tmp_path):
    return FakeHfApi(tmp_path)


def hf_store(api) -> Store:
    return Store(HfBackend(api, "me/raw", cache_dir=api.cache))


def test_hf_save_makes_one_commit_with_payload_and_manifest(fake):
    hf_store(fake).save(payload())
    (commit,) = fake.commits
    assert commit["repo_id"] == "me/raw"
    assert commit["repo_type"] == "dataset"
    assert sorted(op.path_in_repo for op in commit["ops"]) == [
        "raw/eodi/2026/03/05/register.csv",
        "raw/eodi/2026/03/manifest.jsonl",
    ]
    manifest = fake.files["raw/eodi/2026/03/manifest.jsonl"].decode().splitlines()
    assert len(manifest) == 1
    assert (
        json.loads(manifest[0])["sha256"] == hashlib.sha256(b"a,b\n1,2\n").hexdigest()
    )


def test_hf_group_of_saves_makes_one_commit(fake):
    hf_store(fake).save_many(
        [payload(b"1"), payload(b"2", name="b.csv"), payload(b"3", source="x")]
    )
    (commit,) = fake.commits
    assert len(commit["ops"]) == 5
    assert len(fake.files["raw/eodi/2026/03/manifest.jsonl"].decode().splitlines()) == 2


def test_hf_reads_back_across_runs(fake, monkeypatch):
    hf_store(fake).save(payload(b"v1"))
    set_clock(monkeypatch, "2026-04-02 10:00:00")
    second = hf_store(fake)
    second.save(payload(b"v1"))
    assert [line["stored"] for line in second.manifest("eodi")] == [True, False]
    assert second.latest("eodi", "register.csv") == b"v1"
    assert hf_store(fake).latest("none", "register.csv") is None
    assert len(fake.commits) == 2


def http_error(status: int) -> HfHubHTTPError:
    response = SimpleNamespace(status_code=status, headers={}, request=None)
    return HfHubHTTPError(f"HTTP {status}", response=response)


@pytest.mark.parametrize(
    ("error", "gave_no_answer"),
    [
        (ConnectionError("reset"), True),
        (TimeoutError("slow"), True),
        (LocalEntryNotFoundError("no copy"), True),
        (httpx2.ConnectError("no route"), True),
        (http_error(503), True),
        (http_error(401), False),
        (ValueError("bad data"), False),
    ],
    ids=[
        "builtin-connection",
        "builtin-timeout",
        "no-cached-copy",
        "httpx-connect",
        "http-5xx",
        "http-4xx",
        "not-a-hub-error",
    ],
)
def test_hub_gave_no_answer_tells_an_outage_from_an_answer_that_says_no(
    error, gave_no_answer
):
    assert hub_gave_no_answer(error) is gave_no_answer


def test_hf_403_on_commit_raises_and_is_not_retried(tmp_path):
    api = FakeHfApi(tmp_path, error=http_error(403))
    with pytest.raises(StoreQuotaError, match="quota"):
        hf_store(api).save(payload())
    assert len(api.commits) == 1


def test_hf_other_http_errors_pass_through(tmp_path):
    api = FakeHfApi(tmp_path, error=http_error(500))
    with pytest.raises(HfHubHTTPError):
        hf_store(api).save(payload())
    assert len(api.commits) == 1


def test_latest_fails_when_the_manifest_points_to_a_missing_payload(local, tmp_path):
    line = local.save(payload())
    (tmp_path / line["path"]).unlink()
    with pytest.raises(StoreError, match="missing payload"):
        local.latest("eodi", "register.csv")


def test_two_changes_in_the_same_second_keep_every_payload(
    local, tmp_path, monkeypatch
):
    local.save(payload(b"v1"))
    set_clock(monkeypatch, "2026-03-05 15:30:45")
    local.save(payload(b"v2"))
    local.save(payload(b"v3"))
    day = tmp_path / "raw/eodi/2026/03/05"
    assert (day / "register.csv").read_bytes() == b"v1"
    assert (day / "register-153045.csv").read_bytes() == b"v2"
    assert (day / "register-153045-2.csv").read_bytes() == b"v3"
    assert local.latest("eodi", "register.csv") == b"v3"


def test_a_name_with_no_suffix_gets_the_time_at_its_end(local, tmp_path, monkeypatch):
    local.save(payload(b"v1", name="register"))
    set_clock(monkeypatch, "2026-03-05 15:30:45")
    local.save(payload(b"v2", name="register"))
    day = tmp_path / "raw/eodi/2026/03/05"
    assert (day / "register-153045").read_bytes() == b"v2"


def test_same_second_changes_in_one_group_keep_every_payload(
    local, tmp_path, monkeypatch
):
    local.save(payload(b"v1"))
    set_clock(monkeypatch, "2026-03-05 15:30:45")
    local.save_many([payload(b"v2"), payload(b"v3")])
    assert len(local.payloads("eodi")) == 3
    assert len({line["path"] for line in local.payloads("eodi")}) == 3


@pytest.mark.parametrize("field", ["source", "name"])
@pytest.mark.parametrize("bad", ["", ".hidden", "a/b"])
def test_save_rejects_an_unsafe_segment(local, tmp_path, field, bad):
    with pytest.raises(StoreError, match="Invalid payload"):
        local.save(payload(**{field: bad}))
    assert list(tmp_path.iterdir()) == []


def month_file_path(month: int) -> str:
    return month_path("euvsdisinfo", f"2026-{month:02d}")


def test_hf_one_latest_commit_serves_every_read_and_listing(fake):
    fake.files.update({"a/x.json": b"x", "a/y.json": b"y", "b/z.json": b"z"})
    backend = hf_store(fake).backend
    assert backend.read("a/x.json") == b"x"
    assert backend.read("a/y.json") == b"y"
    assert backend.read("a/x.json") == b"x"
    assert backend.children("a") == ["x.json", "y.json"]
    assert backend.children("b") == ["z.json"]
    assert len(fake.requests_of("info")) == 1
    revisions = [r[-1] for r in fake.requests if r[0] in ("download", "tree")]
    assert revisions == ["c0"] * len(revisions)
    assert len(fake.requests_of("download")) == 2


@pytest.mark.parametrize(
    "outage",
    [httpx2.ConnectError("no route"), httpx2.ReadTimeout("slow"), http_error(503)],
    ids=["connection", "timeout", "http-5xx"],
)
def test_hf_no_answer_for_the_latest_commit_stops_the_store_even_with_a_cache(
    fake, outage
):
    fake.files["a/x.json"] = b"x"
    assert hf_store(fake).backend.read("a/x.json") == b"x"
    fake.down = outage
    backend = hf_store(fake).backend
    with pytest.raises(StoreError, match="no answer|failed"):
        backend.read("a/x.json")
    with pytest.raises(StoreError):
        backend.children("a")
    with pytest.raises(StoreError):
        backend.commit({"a/y.json": b"y"}, "m")
    assert fake.commits == []


def test_hf_other_hub_errors_on_the_latest_commit_pass_through(fake):
    fake.down = http_error(401)
    with pytest.raises(HfHubHTTPError):
        hf_store(fake).backend.read("a/x.json")


def test_hf_missing_file_and_folder_read_as_none_and_empty(fake):
    fake.files["a/x.json"] = b"x"
    backend = hf_store(fake).backend
    assert backend.read("a/none.json") is None
    assert backend.children("none") == []
    assert backend.read("clean/euvsdisinfo/2026-01.parquet") is None


def test_hf_no_answer_after_the_commit_is_fixed_is_an_error_not_a_missing_file(fake):
    fake.files["a/x.json"] = b"x"
    backend = hf_store(fake).backend
    assert backend.read("a/x.json") == b"x"
    fake.down = httpx2.ConnectError("lost")
    with pytest.raises(StoreError):
        backend.read("a/other.json")
    with pytest.raises(StoreError):
        backend.children("b")
    assert backend.read("a/x.json") == b"x"


def test_hf_after_its_own_commit_reads_and_lists_the_written_files(fake):
    fake.files["raw/eodi/2026/03/manifest.jsonl"] = b""
    backend = hf_store(fake).backend
    assert backend.read("raw/eodi/2026/03/manifest.jsonl") == b""
    assert backend.children("raw/eodi/2026/03") == ["manifest.jsonl"]
    backend.commit(
        {"raw/eodi/2026/03/manifest.jsonl": b"new", "raw/eodi/2026/03/f": b"f"}, "m"
    )
    assert backend.read("raw/eodi/2026/03/manifest.jsonl") == b"new"
    assert backend.children("raw/eodi/2026/03") == ["f", "manifest.jsonl"]
    assert fake.requests[-1][-1] == "c1"
    assert len(fake.requests_of("info")) == 1


@pytest.mark.parametrize(
    "error",
    [http_error(500), httpx2.ConnectError("lost")],
    ids=["http-500", "connection-lost"],
)
def test_hf_after_a_failed_commit_the_next_read_asks_for_the_latest_commit(fake, error):
    fake.files["a/x.json"] = b"x"
    backend = hf_store(fake).backend
    backend.read("a/x.json")
    fake.error = error
    with pytest.raises(type(error)):
        backend.commit({"a/y.json": b"y"}, "m")
    fake.error = None
    fake.write_elsewhere({"a/x.json": b"x2"})
    assert backend.read("a/x.json") == b"x2"
    assert len(fake.requests_of("info")) == 2


def test_hf_commit_after_another_writer_is_refused_and_writes_nothing(fake):
    store_ = hf_store(fake)
    store_.save(payload(b"v1"))
    manifest = "raw/eodi/2026/03/manifest.jsonl"
    fake.write_elsewhere({manifest: fake.files[manifest] + b"\n"})
    before = dict(fake.files)
    with pytest.raises(StoreError, match="changed"):
        store_.save(payload(b"v2"))
    assert fake.files == before
    assert fake.head == "c2"


def test_hf_new_store_reads_the_file_changed_after_the_first_store_fixed_its_commit(
    fake,
):
    fake.files["a/x.json"] = b"v1"
    first = hf_store(fake).backend
    assert first.read("a/x.json") == b"v1"
    fake.write_elsewhere({"a/x.json": b"v2"})
    assert first.read("a/x.json") == b"v1"
    assert hf_store(fake).backend.read("a/x.json") == b"v2"


def test_hf_month_folder_is_listed_once_and_only_new_hashes_are_downloaded(fake):
    for month in (1, 2, 3):
        fake.files[month_file_path(month)] = f"m{month}".encode()
    first = hf_store(fake).backend
    assert [first.read(month_file_path(m)) for m in (1, 2, 3)] == [b"m1", b"m2", b"m3"]
    assert len(fake.requests_of("tree")) == 1
    assert len(fake.requests_of("download")) == 3
    fake.write_elsewhere({month_file_path(3): b"m3-changed"})
    fake.requests.clear()
    second = hf_store(fake).backend
    assert [second.read(month_file_path(m)) for m in (1, 2, 3)] == [
        b"m1",
        b"m2",
        b"m3-changed",
    ]
    assert second.read(month_file_path(1)) == b"m1"
    assert len(fake.requests_of("tree")) == 1
    assert [r[1] for r in fake.requests_of("download")] == [month_file_path(3)]
    assert second.read(month_file_path(9)) is None
