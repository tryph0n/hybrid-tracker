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


def test_only_the_cedb_places_text_names_the_territories():
    def text(sources):
        return " ".join(map(str, data_places.source_places(sources)))

    assert "Greenland" in text(["cedb"])
    assert "Greenland" not in text(["eurepoc"])
