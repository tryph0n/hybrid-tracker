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


def test_the_french_page_takes_its_wait_line_and_note_from_the_catalogue(
    sample_data_dir, marked_french_catalogue, tmp_path
):
    built = build_from(read_all_events(), tmp_path)
    text = (built / "fr" / "index.html").read_text(encoding="utf-8")

    assert f"{FRENCH_MARK}The dashboard can take about one minute to open." in text
    assert f"{FRENCH_MARK}This page is a summary." in text


def test_the_french_privacy_page_takes_its_texts_and_its_footer_from_the_catalogue(
    sample_data_dir, marked_french_catalogue, tmp_path
):
    built = build_from(read_all_events(), tmp_path)
    text = (built / "fr" / "privacy" / "index.html").read_text(encoding="utf-8")

    for label in (
        "Data and privacy",
        "Who receives data when you visit",
        "Source code",
    ):
        assert f"{FRENCH_MARK}{label}" in text
