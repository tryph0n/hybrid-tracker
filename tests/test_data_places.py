"""The section "Places" of the Data and method page."""

from datetime import datetime

from conftest import register_tables

from app import data_places


def test_the_latest_check_is_the_latest_checked_date_of_the_register():
    checks = [
        row["Checked"]
        for rows in register_tables().values()
        for row in rows
        if row["Checked"] != "not checked"
    ]

    assert data_places.LATEST_CHECK == max(
        datetime.strptime(check, "%d %B %Y").date() for check in checks
    )


def test_the_places_of_cedb_and_eurepoc_name_the_area_that_a_person_gave():
    text = " ".join(map(str, data_places.source_places(["cedb", "eurepoc"])))

    assert "a person of the project gave the area" in text
    assert "Greenland counts in Denmark" in text
    assert "Gibraltar, the Isle of Man or Guernsey counts in the United Kingdom" in text
