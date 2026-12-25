"""The French front page: each label that it shares with the dashboard comes from the catalogue."""

from conftest import FRENCH_MARK, build_from, read_all_events


def test_each_label_that_the_page_shares_with_the_dashboard_is_a_message_of_the_catalogue(
    sample_data_dir, marked_french_catalogue, tmp_path
):
    text = (build_from(read_all_events(), tmp_path) / "fr" / "index.html").read_text(
        encoding="utf-8"
    )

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
