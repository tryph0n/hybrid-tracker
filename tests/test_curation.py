"""The reader of the list of places that both cyber adapters share."""

import pytest

from tracker import curation
from tracker.errors import UserError

HEADER = "event_id,code,place,reason"


def write(tmp_path, *lines):
    path = tmp_path / "cyber_places.csv"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def test_the_shipped_list_of_places_is_valid_and_gives_a_state_and_an_area():
    places = curation.read_places()
    assert places["eurepoc:4061"].code == "FR"
    assert places["eurepoc:2036"].code == "EUROPE"


@pytest.mark.parametrize(
    ("lines", "message"),
    [
        (["event_id,code,place"], r"cyber_places.csv: the header"),
        ([HEADER, "cedb:a,EUROPE,Europe"], r"line 2: 4 columns"),
        ([HEADER, "cedb:a,EUROPE,,why"], r"line 2: each of the four values"),
        ([HEADER, "cedb:a,EUROPE,Europe,"], r"line 2: each of the four values"),
        ([HEADER, "a,EUROPE,Europe,why"], r"line 2: an event_id is"),
        ([HEADER, "other:a,EUROPE,Europe,why"], r"line 2: an event_id is"),
        ([HEADER, "cedb:,EUROPE,Europe,why"], r"line 2: an event_id is"),
        ([HEADER, "cedb:a,ASIA,Asia,why"], r"line 2: unknown code 'ASIA'"),
        ([HEADER, "cedb:a,US,Europe,why"], r"line 2: unknown code 'US'"),
        (
            [HEADER, "cedb:a,EU,EU,why", "cedb:a,EU,EU,again"],
            r"line 3: the event cedb:a is repeated",
        ),
    ],
)
def test_a_bad_line_of_the_list_of_places_stops_with_the_file_and_the_line(
    tmp_path, lines, message
):
    with pytest.raises(UserError, match=message):
        curation.read_places(write(tmp_path, *lines))


def test_a_missing_list_of_places_stops(tmp_path):
    with pytest.raises(UserError, match="no_such.csv is missing"):
        curation.read_places(tmp_path / "no_such.csv")
