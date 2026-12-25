"""The French front page: each label that it shares with the dashboard comes from the catalogue."""

from conftest import FRENCH_MARK, REVISION, REVISION_DATE, read_all_events

from tracker.display import site
from tracker.display.hub import Published


def test_each_label_that_the_page_shares_with_the_dashboard_is_a_message_of_the_catalogue(
    sample_data_dir, marked_french_catalogue, tmp_path
):
    text = (built(tmp_path) / "fr" / "index.html").read_text(encoding="utf-8")

    for label in (
        "All incidents",
        "Rank the countries",
        "vs. prior 30 days",
        "By an authority",
        "Data and method",
        "Credits",
        "About",
        "Report an error",
        "Source code",
        "Documentation",
        "Code: Apache 2.0. Data: CC BY 4.0 and CC BY-NC 4.0.",
    ):
        assert f"{FRENCH_MARK}{label}" in text


def built(tmp_path):
    """The site built from the sample events, with the catalogue of the test."""
    out = tmp_path / "site"
    site.build_site(
        Published(read_all_events(), REVISION, REVISION_DATE, from_snapshot=False), out
    )
    return out
