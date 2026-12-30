"""The section "Places" of the Data and method page."""

from datetime import datetime

import pycountry
import pytest
from conftest import register_tables

from app import data_limits, data_places
from tracker.schema import EUROPEAN_TERRITORIES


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


@pytest.mark.parametrize("code", EUROPEAN_TERRITORIES)
def test_the_cedb_texts_name_each_territory_that_counts_in_a_state(code):
    name = pycountry.countries.get(alpha_2=code).name

    assert name in " ".join(map(str, data_places.source_places(["cedb"])))
    assert name in " ".join(str(step.step) for step in data_limits.STEPS)
