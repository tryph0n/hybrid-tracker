import dataclasses
import hashlib
import io
import shutil
from datetime import date

import duckdb
import pandas as pd
import pytest
from conftest import (
    EVENT_SOURCES,
    FIXTURES,
    GEONAMES_PLACES,
    OPEN_SOURCES,
    ROOT,
    geonames_archive,
)
from second_context import MONTH, put_month, register_second
from stanford_helpers import FIXTURE, seed

from tracker import cli, clock, gnss_cells, sources
from tracker.errors import UserError
from tracker.layout import ACTORS_FILE, GNSS_LAYER_FILE, clean_path, month_path
from tracker.pipeline import build
from tracker.reference import actors, geonames
from tracker.schema import PUBLISHED_COLUMNS, read_csv
from tracker.sources import euvsdisinfo, stanford
from tracker.store import LocalBackend, Payload, Store

pytestmark = pytest.mark.disable_socket

FILES = ["events.parquet", "events.csv", "sources.parquet"]
FAMILY_FILES = [*FILES, "threat_actors.parquet"]
NC_FILES = [*FAMILY_FILES, GNSS_LAYER_FILE]


def put_clean(store: Store, name: str, events: pd.DataFrame) -> None:
    table = io.BytesIO()
    events.to_parquet(table, index=False)
    store.backend.commit({clean_path(name): table.getvalue()}, "test")


def fixture_events(name: str) -> pd.DataFrame:
    return read_csv(FIXTURES / "events" / f"{name}.csv")


def put_geonames(store: Store, places: list[dict] | None = None) -> None:
    archive = geonames_archive(places)
    store.save(Payload("geonames", geonames.FILE_NAME, archive, geonames.URL, 200))


def put_actors(store: Store, content: bytes | None = None) -> None:
    content = content or (FIXTURES / "misp_threat_actor.json").read_bytes()
    store.save(Payload(actors.SOURCE, actors.FILE_NAME, content, actors.URL, 200))


def seeded_store(root) -> Store:
    store = Store(LocalBackend(root))
    for name in EVENT_SOURCES:
        put_clean(store, name, fixture_events(name))
    put_geonames(store)
    put_actors(store)
    return store


@pytest.fixture
def store(tmp_path) -> Store:
    return seeded_store(tmp_path / "store")


@pytest.fixture
def sql_dir(tmp_path):
    folder = tmp_path / "sql"
    shutil.copytree(build.SQL_DIR, folder)
    return folder


CURATION_HEADER = "event_id_a,event_id_b,reason\n"


def empty_curation(folder):
    """Empty curation files: the real ones name rows that the samples do not have."""
    folder.mkdir()
    for name in ("merges.csv", "splits.csv"):
        (folder / name).write_text(CURATION_HEADER, encoding="utf-8")
    (folder / "actors.csv").write_text(
        ",".join(actors.CURATION_COLUMNS) + "\n", encoding="utf-8"
    )
    return folder


@pytest.fixture(autouse=True)
def curation_dir(tmp_path, monkeypatch):
    folder = empty_curation(tmp_path / "curation")
    monkeypatch.setattr(build, "CURATION_DIR", folder)
    return folder


def digests(folder):
    return {
        str(file.relative_to(folder)): hashlib.sha256(file.read_bytes()).hexdigest()
        for file in sorted(folder.rglob("*"))
        if file.is_file()
    }


def event_file_digests(all_digests: dict[str, str]) -> dict[str, str]:
    return {
        f"{family}/{name}": all_digests[f"{family}/{name}"]
        for family in sources.FAMILIES
        for name in FILES
    }


def add_nc_source(monkeypatch, store: Store) -> pd.DataFrame:
    """Register a fake `nc` source with two rows, and return those rows."""
    events = fixture_events("eodi").head(2).copy()
    events["source"] = "fakenc"
    events["event_id"] = ["fakenc:1", "fakenc:2"]
    source = dataclasses.replace(
        sources.SOURCES["eodi"], title="Fake NC", licence="CC BY-NC 4.0", family="nc"
    )
    monkeypatch.setitem(sources.SOURCES, "fakenc", source)
    put_clean(store, "fakenc", events)
    return events


def test_build_writes_the_three_files_of_each_family(store, tmp_path):
    out = tmp_path / "out"
    build.build(store, out)

    for family in sources.FAMILIES:
        assert sorted(p.name for p in (out / family).iterdir()) == sorted(
            NC_FILES if family == "nc" else FAMILY_FILES
        )
        events = pd.read_parquet(out / family / "events.parquet")
        assert list(events.columns) == PUBLISHED_COLUMNS
        assert len(read_csv(out / family / "events.csv")) == len(events)
        assert events["event_id"].is_unique
        listed = pd.read_parquet(out / family / "sources.parquet")
        assert sorted(listed["source"]) == sorted(held(family))
        assert len(events) == sum(len(fixture_events(name)) for name in held(family))


def test_the_output_does_not_depend_on_the_input_row_order(store, tmp_path):
    build.build(store, tmp_path / "one")
    for name in EVENT_SOURCES:
        shuffled = fixture_events(name).sample(frac=1, random_state=3)
        put_clean(store, name, shuffled)
    build.build(store, tmp_path / "two")

    assert digests(tmp_path / "one") == digests(tmp_path / "two")


LOST_VICTIM = "DELETE FROM events_{family} WHERE event_id = '{victim}';\n"


@pytest.mark.parametrize(
    ("sql_file", "statement", "message"),
    [
        (
            "05_lose_a_row.sql",
            LOST_VICTIM.format(family="open", victim="leiden:victim")
            + LOST_VICTIM.format(family="nc", victim="leiden:victim"),
            "leiden",
        ),
        (
            "01_union.sql",
            (
                "CREATE TABLE events AS SELECT clean.*, registry.family FROM clean "
                "JOIN registry USING (source) WHERE source <> 'eodi';\n"
            ),
            "eodi",
        ),
        (
            "05_break.sql",
            "ALTER TABLE events_open ALTER lat TYPE VARCHAR;\n",
            "breaks the schema",
        ),
        (
            "05_break.sql",
            "UPDATE events_nc SET domain = 'bogus' WHERE source = 'eodi';\n",
            "domain",
        ),
        (
            "02_geocode.sql",
            "UPDATE events SET lat = lat + 1 WHERE event_id = 'eodi:EODI-2025-00001';\n",
            "1 rows with source coordinates",
        ),
        (
            "02_geocode.sql",
            (
                "UPDATE events SET lat = 1, lon = 1, geo_precision = 'exact' "
                "WHERE event_id = 'eodi:EODI-2025-00140';\n"
            ),
            "without `place` precision",
        ),
    ],
    ids=[
        "lost-row",
        "union-loses-a-source",
        "schema-break",
        "value-outside-schema",
        "source-coordinates-change",
        "coordinate-without-place-precision",
    ],
)
def test_a_broken_sql_step_stops_the_build_and_writes_nothing(
    store, sql_dir, tmp_path, sql_file, statement, message
):
    victim = fixture_events("leiden")["event_id"].iloc[0]
    (sql_dir / sql_file).write_text(statement.replace("leiden:victim", victim))
    out = tmp_path / "out"

    with pytest.raises(ValueError, match=message):
        build.build(store, out, sql_dir)
    assert not out.exists()


def test_a_failed_build_keeps_the_previous_output(store, sql_dir, tmp_path):
    out = tmp_path / "out"
    build.build(store, out)
    before = digests(out)
    (sql_dir / "05_break.sql").write_text(
        "ALTER TABLE events_open ALTER lat TYPE VARCHAR;\n"
    )

    with pytest.raises(ValueError):
        build.build(store, out, sql_dir)
    assert digests(out) == before


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    """One build of the samples for the check tests, which only read it."""
    root = tmp_path_factory.mktemp("built")
    out = root / "out"
    build.build(
        seeded_store(root / "store"),
        out,
        curation_dir=empty_curation(root / "curation"),
    )
    return out


@pytest.fixture
def family_copy(built, tmp_path):
    """A copy of the open family that a test may break."""
    shutil.copytree(built / "open", tmp_path / "open")
    return tmp_path / "open"


FIXTURE_COUNTS = {name: len(fixture_events(name)) for name in EVENT_SOURCES}


def test_check_stops_a_csv_file_with_fewer_rows_than_the_parquet_file(family_copy):
    csv = read_csv(family_copy / "events.csv")
    single = csv.groupby("cluster_id")["event_id"].transform("size") == 1
    csv.drop(index=csv.index[single][0]).to_csv(family_copy / "events.csv", index=False)

    with pytest.raises(UserError, match="events.csv has"):
        build.check("open", family_copy, FIXTURE_COUNTS, [])


def test_check_stops_a_sources_file_with_other_columns(family_copy):
    listed = pd.read_parquet(family_copy / "sources.parquet")
    listed.drop(columns="title").to_parquet(
        family_copy / "sources.parquet", index=False
    )

    with pytest.raises(UserError, match="unexpected sources columns"):
        build.check("open", family_copy, FIXTURE_COUNTS, [])


def test_check_stops_a_sources_file_that_lists_another_source(family_copy):
    listed = pd.read_parquet(family_copy / "sources.parquet")
    listed.iloc[1:].to_parquet(family_copy / "sources.parquet", index=False)

    with pytest.raises(UserError, match="sources.parquet lists"):
        build.check("open", family_copy, FIXTURE_COUNTS, [])


@pytest.mark.parametrize(
    "break_table",
    [lambda table: table.iloc[:, :-1], lambda table: table.iloc[1:]],
    ids=["a-column-less", "a-row-less"],
)
def test_check_actors_stops_a_file_that_breaks_its_schema(family_copy, break_table):
    table = pd.read_parquet(family_copy / ACTORS_FILE)
    build.check_actors(family_copy, table)
    break_table(table).to_parquet(family_copy / ACTORS_FILE, index=False)

    with pytest.raises(UserError, match="threat_actors.parquet breaks its schema"):
        build.check_actors(family_copy, table)


def test_a_nc_source_is_published_in_the_nc_family_only(store, tmp_path, monkeypatch):
    fake = add_nc_source(monkeypatch, store)
    out = tmp_path / "out"
    build.build(store, out)

    open_events = pd.read_parquet(out / "open" / "events.parquet")
    nc_events = pd.read_parquet(out / "nc" / "events.parquet")
    assert "fakenc" not in set(open_events["source"])
    assert set(fake["event_id"]) <= set(nc_events["event_id"])
    nc_only = sum(len(fixture_events(name)) for name in ("eurepoc", "cedb"))
    assert len(nc_events) == len(open_events) + nc_only + len(fake)
    open_sources = pd.read_parquet(out / "open" / "sources.parquet")
    nc_sources = pd.read_parquet(out / "nc" / "sources.parquet")
    assert "fakenc" not in set(open_sources["source"])
    assert "fakenc" in set(nc_sources["source"])
    assert "fakenc:1" not in (out / "open" / "events.csv").read_text()
    assert "fakenc:1" in (out / "nc" / "events.csv").read_text()


def test_a_source_without_a_clean_table_is_left_out(
    store, tmp_path, monkeypatch, caplog
):
    (store.backend.root / clean_path("leiden")).unlink()
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    monkeypatch.setenv("TRACKER_STORE", "local")
    monkeypatch.setenv("TRACKER_STORE_DIR", str(store.backend.root))
    out = tmp_path / "out"

    caplog.set_level("INFO")
    cli.main(["build", "--out", str(out)])

    assert "`leiden`" in summary.read_text(encoding="utf-8")
    for family in sources.FAMILIES:
        events = pd.read_parquet(out / family / "events.parquet")
        assert set(events["source"]) == set(held(family)) - {"leiden"}
        assert len(events) == sum(
            len(fixture_events(name)) for name in set(held(family)) - {"leiden"}
        )
        assert "leiden" not in read_csv(out / family / "events.csv")["source"].tolist()
        listed = pd.read_parquet(out / family / "sources.parquet")
        assert sorted(listed["source"]) == sorted(set(held(family)) - {"leiden"})
    assert "open: 1 sources" in caplog.text
    assert "nc: 3 sources" in caplog.text


def test_a_family_with_no_built_source_is_written_empty_and_named(
    store, tmp_path, monkeypatch
):
    add_nc_source(monkeypatch, store)
    for name in ("eodi", "leiden", "eurepoc", "cedb"):
        (store.backend.root / clean_path(name)).unlink()
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    monkeypatch.setenv("TRACKER_STORE", "local")
    monkeypatch.setenv("TRACKER_STORE_DIR", str(store.backend.root))
    out = tmp_path / "out"

    cli.main(["build", "--out", str(out)])

    assert len(pd.read_parquet(out / "open" / "events.parquet")) == 0
    assert len(pd.read_parquet(out / "nc" / "events.parquet")) == 2
    text = summary.read_text(encoding="utf-8")
    assert "- `open`" in text
    assert "- `nc`" not in text


def test_a_build_with_no_clean_table_fails(store, tmp_path):
    for name in EVENT_SOURCES:
        (store.backend.root / clean_path(name)).unlink()

    with pytest.raises(ValueError, match="No source has a clean table"):
        build.build(store, tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_an_unknown_family_fails_the_build(store, tmp_path, monkeypatch):
    bad = dataclasses.replace(sources.SOURCES["eodi"], family="paid")
    monkeypatch.setitem(sources.SOURCES, "eodi", bad)

    with pytest.raises(ValueError, match="paid"):
        build.build(store, tmp_path / "out")


def test_a_folder_without_sql_fails_the_build(store, tmp_path):
    (tmp_path / "empty").mkdir()

    with pytest.raises(ValueError, match="No SQL file"):
        build.build(store, tmp_path / "out", tmp_path / "empty")


def test_missing_values_stay_missing_in_the_csv(store, tmp_path):
    out = tmp_path / "out"
    build.build(store, out)

    csv = read_csv(out / "open" / "events.csv")
    parquet = pd.read_parquet(out / "open" / "events.parquet")
    assert csv["lat"].isna().tolist() == parquet["lat"].isna().tolist()
    assert csv["end_date"].isna().tolist() == parquet["end_date"].isna().tolist()
    assert csv["lat"].isna().any()


@pytest.mark.parametrize(
    ("name", "reader"),
    [
        pytest.param("events.parquet", "'{file}'", id="parquet"),
        pytest.param(
            "events.csv",
            "read_csv('{file}', all_varchar=true, allow_quoted_nulls=false)",
            id="csv",
        ),
    ],
)
def test_an_empty_text_of_a_stored_table_is_null_in_both_files(
    store, tmp_path, name, reader
):
    put_clean(store, "eodi", fixture_events("eodi").assign(end_date="", place=""))
    build.build(store, tmp_path / "out")

    table = reader.format(file=tmp_path / "out" / "open" / name)
    counts = duckdb.sql(
        "SELECT count(*) FILTER (WHERE end_date IS NULL AND place IS NULL), "
        f"count(*) FILTER (WHERE end_date = '' OR place = '') FROM {table} "
        "WHERE source = 'eodi'"
    ).fetchall()
    assert counts == [(len(fixture_events("eodi")), 0)]


def unlocated(event_id: str, place: str, countries: str, precision: str = "place"):
    """A copy of the first EODI fixture row, with no coordinates."""
    row = fixture_events("eodi").iloc[[0]].copy()
    row["event_id"] = f"eodi:{event_id}"
    row["place"] = place
    row["countries"] = countries
    row["lat"] = float("nan")
    row["lon"] = float("nan")
    row["geo_precision"] = precision
    return row


def build_events(store: Store, tmp_path, name="out") -> pd.DataFrame:
    build.build(store, tmp_path / name)
    return pd.read_parquet(tmp_path / name / "open" / "events.parquet").set_index(
        "event_id"
    )


def test_a_town_without_coordinates_gets_those_of_geonames(store, tmp_path):
    events = build_events(store, tmp_path)

    arna = events.loc["eodi:EODI-2025-00140"]
    assert (arna["lat"], arna["lon"], arna["geo_precision"]) == (60.42, 5.46, "place")
    assert arna["place"] == "Arna, Norway"


def test_a_place_that_no_town_matches_stays_empty(store, tmp_path):
    events = build_events(store, tmp_path)

    gagauzia = events.loc["eodi:EODI-2025-00212"]
    assert pd.isna(gagauzia["lat"]) and pd.isna(gagauzia["lon"])
    assert gagauzia["geo_precision"] == "place"


def test_a_source_that_gives_coordinates_is_never_overwritten(store, tmp_path):
    put_geonames(
        store,
        [
            *GEONAMES_PLACES,
            {"id": 3, "name": "Warsaw", "country": "PL", "lat": "1", "lon": "1"},
            {"id": 4, "name": "Vught", "country": "NL", "lat": "2", "lon": "2"},
        ],
    )
    events = build_events(store, tmp_path)
    given = pd.concat([fixture_events(name) for name in EVENT_SOURCES])
    given = given[given["lat"].notna()].set_index("event_id")

    assert len(given) > 5
    published = events.loc[given.index, ["lat", "lon", "geo_precision"]]
    pd.testing.assert_frame_equal(
        published, given[["lat", "lon", "geo_precision"]], check_names=False
    )


def test_a_region_with_the_name_of_a_town_gets_no_coordinates(store, tmp_path):
    put_clean(
        store,
        "eodi",
        pd.concat(
            [
                fixture_events("eodi"),
                unlocated("region", "Tulcea, Romania", "RO", "region"),
            ],
            ignore_index=True,
        ),
    )
    put_geonames(
        store,
        [
            {"id": 3, "name": "Tulcea", "country": "RO", "lat": "1", "lon": "1"},
        ],
    )
    events = build_events(store, tmp_path)

    tulcea = events.loc["eodi:region"]
    assert pd.isna(tulcea["lat"]) and pd.isna(tulcea["lon"])
    assert tulcea["geo_precision"] == "region"
    assert (tulcea["place"], tulcea["countries"]) == ("Tulcea, Romania", "RO")


def test_a_place_with_no_comma_stays_without_coordinates(store, tmp_path):
    put_clean(
        store,
        "eodi",
        pd.concat(
            [fixture_events("eodi"), unlocated("x", "Arna", "NO")], ignore_index=True
        ),
    )
    events = build_events(store, tmp_path)

    assert pd.isna(events.loc["eodi:x", "lat"])


def test_the_town_must_be_in_the_country_of_the_event(store, tmp_path):
    put_clean(
        store,
        "eodi",
        pd.concat(
            [
                fixture_events("eodi"),
                unlocated("other", "Arna, Sweden", "SE"),
                unlocated("two", "Arna, Norway", "NO;SE"),
                unlocated("none", "Arna, Norway", ""),
            ],
            ignore_index=True,
        ),
    )
    events = build_events(store, tmp_path)

    for event_id in ["other", "two", "none"]:
        assert pd.isna(events.loc[f"eodi:{event_id}", "lat"])


def test_a_diacritic_or_case_difference_still_matches(store, tmp_path):
    put_clean(
        store,
        "eodi",
        pd.concat(
            [fixture_events("eodi"), unlocated("fold", "ARNÁ, Norway", "NO")],
            ignore_index=True,
        ),
    )
    events = build_events(store, tmp_path)

    assert events.loc["eodi:fold", "lat"] == 60.42


def test_an_ambiguous_name_gets_the_coordinates_of_the_larger_place(store, tmp_path):
    put_geonames(
        store,
        [
            {"id": 5, "name": "Arna", "country": "NO", "lat": "10", "lon": "10"},
            {"id": 6, "name": "Arna", "country": "NO", "lat": "11", "lon": "11"},
            {
                "id": 7,
                "name": "Arna",
                "country": "NO",
                "lat": "12",
                "lon": "12",
                "population": 50000,
            },
        ],
    )
    events = build_events(store, tmp_path)

    arna = events.loc["eodi:EODI-2025-00140"]
    assert (arna["lat"], arna["lon"]) == (12, 12)


def test_each_family_gets_the_same_threat_actors_table(store, tmp_path, curation_dir):
    shutil.copyfile(ROOT / "curation" / "actors.csv", curation_dir / "actors.csv")
    out = tmp_path / "out"
    build.build(store, out)

    table = pd.read_parquet(out / "open" / "threat_actors.parquet")
    assert list(table.columns) == actors.COLUMNS
    assert len(table) == 8
    assert table["actor"].is_unique
    assert table.set_index("actor").loc["NoName057(16)", "country"] == "RU"
    assert table.set_index("actor").loc["Killnet", "country"] == "RU"
    pd.testing.assert_frame_equal(
        pd.read_parquet(out / "nc" / "threat_actors.parquet"), table
    )


@pytest.mark.parametrize(
    ("kept", "missing"), [(False, "geonames"), (True, "misp_galaxy")]
)
def test_the_build_fails_without_a_reference_file(tmp_path, kept, missing):
    store = Store(LocalBackend(tmp_path / "empty"))
    for name in EVENT_SOURCES:
        put_clean(store, name, fixture_events(name))
    if kept:
        put_geonames(store)

    with pytest.raises(ValueError, match=f"{missing}.*ingest {missing}"):
        build.build(store, tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_a_change_of_the_state_of_a_threat_actor_changes_no_event_file(store, tmp_path):
    build.build(store, tmp_path / "one")
    other = (FIXTURES / "misp_threat_actor.json").read_bytes().replace(b'"RU"', b'"IR"')
    put_actors(store, other)
    build.build(store, tmp_path / "two")

    one, two = digests(tmp_path / "one"), digests(tmp_path / "two")
    assert one["open/threat_actors.parquet"] != two["open/threat_actors.parquet"]
    assert event_file_digests(one) == event_file_digests(two)


def test_the_published_actor_name_holds_group_names_only(store, tmp_path):
    out = tmp_path / "out"
    build.build(store, out)
    nc = pd.read_parquet(out / "nc" / "events.parquet").set_index("event_id")
    names = nc["actor_name"].fillna("")
    assert not names.str.contains(r" < | fka | \(|\n").any(), names[
        names != ""
    ].to_dict()
    assert names["eurepoc:1703"] == "Killnet"
    assert names["eurepoc:3839"] == "APT28"
    assert names["eurepoc:4039"] == "Killnet; NoName057(16)"
    assert names["eurepoc:4161"] == ""
    published = pd.read_csv(out / "nc" / "events.csv", dtype=str, keep_default_na=False)
    assert "Li Xiaoyu" not in " ".join(published["actor_name"])
    assert "COZYBEAR" not in " ".join(published["actor_name"])
    assert names["cedb:FIXTUREAAAAAAA02"] == "APT29"
    assert names["cedb:FIXTUREAAAAAAA01"] == ""
    for source in ("eodi", "leiden"):
        assert (names[nc["source"] == source] == "").all()


def test_the_build_logs_the_digest_and_the_date_of_the_geonames_file(
    store, tmp_path, caplog
):
    caplog.set_level("INFO")
    build.build(store, tmp_path / "out")

    digest = hashlib.sha256(geonames_archive()).hexdigest()
    line = store.payloads("geonames")[-1]
    assert f"sha256 {digest}, fetched {line['fetched_at']}" in caplog.text


def write_curation(folder, name: str, *pairs: tuple[str, str]) -> None:
    lines = "".join(f"{a},{b},test\n" for a, b in pairs)
    (folder / name).write_text(CURATION_HEADER + lines, encoding="utf-8")


def add_twins(store: Store) -> tuple[str, str]:
    """Add an EODI row and a Leiden row that the match rule joins, and return their ids."""
    ids = []
    for source in ("eodi", "leiden"):
        row = fixture_events("eodi").iloc[[0]].copy()
        row["event_id"] = f"{source}:twin"
        row["source"] = source
        row["title"] = "Zzyx twin sighting"
        row["place"] = "Zzyx, Netherlands"
        row["lat"] = float("nan")
        row["lon"] = float("nan")
        row["geo_precision"] = "place"
        put_clean(
            store,
            source,
            pd.concat([fixture_events(source), row], ignore_index=True),
        )
        ids.append(f"{source}:twin")
    return ids[0], ids[1]


def test_a_merge_line_joins_two_rows_and_a_split_line_keeps_them_apart(
    store, tmp_path, curation_dir
):
    eodi = fixture_events("eodi")["event_id"].iloc[0]
    leiden = fixture_events("leiden")["event_id"].iloc[0]
    twin_eodi, twin_leiden = add_twins(store)
    write_curation(curation_dir, "merges.csv", (eodi, leiden))
    build.build(store, tmp_path / "merged")
    write_curation(curation_dir, "merges.csv")
    write_curation(curation_dir, "splits.csv", (twin_eodi, twin_leiden))
    build.build(store, tmp_path / "split")

    merged = pd.read_parquet(tmp_path / "merged" / "open" / "events.parquet")
    row = merged.set_index("event_id")
    assert row.loc[eodi, "cluster_id"] == row.loc[leiden, "cluster_id"] == eodi
    assert row.loc[eodi, "n_sources"] == 2
    assert row.loc[eodi, "is_canonical"] and not row.loc[leiden, "is_canonical"]
    assert row.loc[twin_leiden, "cluster_id"] == twin_eodi
    split = pd.read_parquet(tmp_path / "split" / "open" / "events.parquet")
    assert (split["n_sources"] == 1).all()
    assert split["is_canonical"].all()


@pytest.mark.parametrize("name", ["merges.csv", "splits.csv"])
def test_a_stale_curation_line_fails_the_build(store, tmp_path, curation_dir, name):
    eodi = fixture_events("eodi")["event_id"].iloc[0]
    write_curation(curation_dir, name, (eodi, "leiden:gone"))

    with pytest.raises(ValueError, match=rf"unknown event ids.*leiden:gone \({name}"):
        build.build(store, tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_a_merge_line_of_a_gone_cedb_row_gives_a_warning_and_the_build_ends(
    store, tmp_path, curation_dir, caplog
):
    eodi = fixture_events("eodi")["event_id"].iloc[0]
    leiden = fixture_events("leiden")["event_id"].iloc[0]
    write_curation(curation_dir, "merges.csv", (eodi, "cedb:gone"), (eodi, leiden))

    build.build(store, tmp_path / "out")

    assert (
        "merges.csv line 2: the data has no row cedb:gone, remove the line."
        in caplog.messages
    )
    events = pd.read_parquet(tmp_path / "out" / "open" / "events.parquet")
    cluster = events.set_index("event_id")["cluster_id"]
    assert cluster[leiden] == cluster[eodi] == eodi


@pytest.mark.parametrize("missing", ["eurepoc", "cedb"])
def test_a_merge_line_of_a_source_with_no_clean_table_is_ignored_with_no_warning(
    store, tmp_path, curation_dir, caplog, missing
):
    eodi = fixture_events("eodi")["event_id"].iloc[0]
    absent = fixture_events(missing)["event_id"].iloc[0]
    (store.backend.root / clean_path(missing)).unlink()
    write_curation(curation_dir, "merges.csv", (eodi, absent))

    build.build(store, tmp_path / "out")

    events = pd.read_parquet(tmp_path / "out" / "nc" / "events.parquet")
    assert events.set_index("event_id").loc[eodi, "n_sources"] == 1
    assert not [message for message in caplog.messages if "merges.csv" in message]


def test_the_open_clusters_use_no_row_of_a_nc_source(
    store, tmp_path, monkeypatch, curation_dir
):
    fake = add_nc_source(monkeypatch, store)
    first, second = fake["event_id"]
    eodi = fixture_events("eodi")["event_id"].iloc[:2]
    write_curation(
        curation_dir, "merges.csv", (eodi.iloc[0], first), (eodi.iloc[1], second)
    )
    build.build(store, tmp_path / "out")

    nc = pd.read_parquet(tmp_path / "out" / "nc" / "events.parquet").set_index(
        "event_id"
    )
    open_ = pd.read_parquet(tmp_path / "out" / "open" / "events.parquet").set_index(
        "event_id"
    )
    assert nc.loc[eodi.iloc[0], "cluster_id"] == eodi.iloc[0]
    assert nc.loc[first, "cluster_id"] == eodi.iloc[0]
    assert nc.loc[eodi.iloc[0], "n_sources"] == 2
    assert open_.loc[eodi.iloc[0], "cluster_id"] == eodi.iloc[0]
    assert open_.loc[eodi.iloc[0], "n_sources"] == 1
    assert open_.loc[eodi.iloc[0], "is_canonical"]
    assert set(open_["cluster_id"]) <= set(open_.index)


def test_a_stored_table_without_drone_presence_is_read_as_empty(store, tmp_path):
    put_clean(store, "leiden", fixture_events("leiden").drop(columns="drone_presence"))

    events = build_events(store, tmp_path)

    leiden = events[events["source"] == "leiden"]
    assert len(leiden) == len(fixture_events("leiden"))
    assert leiden["drone_presence"].isna().all()
    eodi_rows = events[events["source"] == "eodi"]
    expected = fixture_events("eodi").set_index("event_id")["drone_presence"]
    assert eodi_rows["drone_presence"].to_dict() == expected.to_dict()


def test_a_build_on_tables_that_all_lack_drone_presence_gives_an_empty_column(
    store, tmp_path
):
    for name in EVENT_SOURCES:
        put_clean(store, name, fixture_events(name).drop(columns="drone_presence"))

    events = build_events(store, tmp_path)

    assert list(events.reset_index().columns) == PUBLISHED_COLUMNS
    assert events["drone_presence"].isna().all()


def test_a_stored_table_without_a_required_column_fails_the_build(store, tmp_path):
    put_clean(store, "leiden", fixture_events("leiden").drop(columns="title"))

    with pytest.raises(ValueError, match="without title"):
        build_events(store, tmp_path)


CONTEXT_CITATION = sources.SOURCES[stanford.SOURCE].citation


def add_context_source(store: Store, days: list[date]) -> None:
    """Store the month files of the context source, as a run does."""
    seed(store, {day: FIXTURE for day in days})
    stanford.write_months(store, {stanford.month_of(day) for day in days})


MONTHS = ["2026-10", "2026-11"]
CONTEXT_DAYS = [date(2026, 10, 31), date(2026, 11, 1)]


def test_a_context_table_is_in_the_nc_build_folder_only_and_not_in_the_events(
    store, tmp_path
):
    add_context_source(store, CONTEXT_DAYS)
    out = tmp_path / "out"

    left_out = build.build(store, out)
    again = build.build(store, out)

    assert left_out == again == [euvsdisinfo.SOURCE]
    folder = out / "nc" / stanford.TABLE
    assert sorted(path.name for path in folder.iterdir()) == [
        f"{month}.parquet" for month in MONTHS
    ]
    for month in MONTHS:
        stored = store.backend.read(month_path(stanford.SOURCE, month))
        assert (folder / f"{month}.parquet").read_bytes() == stored
    assert not (out / "open" / stanford.TABLE).exists()
    assert sorted(path.name for path in (out / "open").iterdir()) == sorted(
        FAMILY_FILES
    )
    for family in sources.FAMILIES:
        events = pd.read_parquet(out / family / "events.parquet")
        assert stanford.SOURCE not in set(events["source"])
        assert len(events) == sum(len(fixture_events(name)) for name in held(family))


def test_a_context_source_has_a_row_in_the_nc_sources_table_only(
    store, tmp_path, caplog
):
    build.build(store, tmp_path / "before")
    add_context_source(store, CONTEXT_DAYS)
    caplog.set_level("INFO")

    build.build(store, tmp_path / "out")

    before, out = tmp_path / "before", tmp_path / "out"
    listed = pd.read_parquet(out / "nc" / "sources.parquet")
    row = listed[listed["source"] == stanford.SOURCE]
    assert row[["title", "licence", "citation"]].values.tolist() == [
        [sources.SOURCES[stanford.SOURCE].title, "CC BY-NC 4.0", CONTEXT_CITATION]
    ]
    others = listed[listed["source"] != stanford.SOURCE].reset_index(drop=True)
    assert others.equals(pd.read_parquet(before / "nc" / "sources.parquet"))
    credit_lines = "\n".join(sources.credit_lines("nc", listed["source"]))
    assert f"- {CONTEXT_CITATION} CC BY-NC 4.0." in credit_lines
    open_sources = "open/sources.parquet"
    assert (out / open_sources).read_bytes() == (before / open_sources).read_bytes()
    open_listed = pd.read_parquet(out / open_sources)
    assert f"nc: {len(listed)} sources" in caplog.text
    assert f"open: {len(open_listed)} sources" in caplog.text
    assert stanford.SOURCE not in set(open_listed["source"])


def held(family: str) -> list[str]:
    """The event sources whose rows the dataset of a family holds."""
    return list(OPEN_SOURCES if family == "open" else EVENT_SOURCES)


def test_a_context_source_with_no_month_file_is_left_out(store, tmp_path):
    add_context_source(store, [])

    left_out = build.build(store, tmp_path / "out")

    assert left_out == [stanford.SOURCE, euvsdisinfo.SOURCE]
    assert not (tmp_path / "out" / "nc" / stanford.TABLE).exists()


def test_a_month_file_with_other_columns_fails_the_build_and_writes_nothing(
    store, tmp_path
):
    add_context_source(store, CONTEXT_DAYS)
    wrong = io.BytesIO()
    pd.DataFrame({"day": [CONTEXT_DAYS[0]]}).to_parquet(wrong, index=False)
    store.backend.commit(
        {month_path(stanford.SOURCE, "2026-10"): wrong.getvalue()}, "test"
    )

    with pytest.raises(UserError, match="stanford: month file 2026-10 breaks"):
        build.build(store, tmp_path / "out")

    assert not (tmp_path / "out").exists()


def test_a_second_context_source_gets_its_own_month_files_in_its_own_table_folder(
    store, tmp_path, monkeypatch
):
    add_context_source(store, CONTEXT_DAYS)
    adapter = register_second(monkeypatch)
    stored = put_month(store, adapter, [1, 2])

    build.build(store, tmp_path / "out")

    nc = tmp_path / "out" / "nc"
    assert (nc / adapter.table / f"{MONTH}.parquet").read_bytes() == stored
    assert sorted(path.name for path in (nc / adapter.table).iterdir()) == [
        f"{MONTH}.parquet"
    ]
    assert sorted(path.name for path in (nc / stanford.TABLE).iterdir()) == [
        f"{month}.parquet" for month in MONTHS
    ]


def test_the_nc_build_writes_the_layer_file_from_its_month_files(
    store, tmp_path, monkeypatch
):
    monkeypatch.setattr(clock, "utc_today", lambda: pd.Timestamp("2026-11-10"))
    add_context_source(store, CONTEXT_DAYS)

    build.build(store, tmp_path / "out")

    layer = pd.read_parquet(tmp_path / "out" / "nc" / GNSS_LAYER_FILE)
    assert set(layer["period"]) == {"all", "12m", "90d", "30d"}
    assert (layer["first_day"].min(), layer["last_day"].max()) == (
        date(2026, 10, 31),
        date(2026, 11, 1),
    )


def test_the_nc_build_fails_before_the_publish_when_a_layer_cell_has_no_shape(
    store, tmp_path, monkeypatch
):
    monkeypatch.setattr(clock, "utc_today", lambda: pd.Timestamp("2026-11-10"))
    monkeypatch.setattr(gnss_cells, "cell_ids", dict)
    add_context_source(store, CONTEXT_DAYS)

    with pytest.raises(
        UserError, match=r"not in the shapes file, for example [0-9a-f]{15}"
    ):
        build.build(store, tmp_path / "out")
