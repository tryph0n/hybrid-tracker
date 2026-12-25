"""The static front page with the committed French catalogue."""

from conftest import build_from, read_all_events


def test_the_french_page_has_the_french_wait_line_and_note(
    sample_data_dir, real_french_catalogue, tmp_path
):
    built = build_from(read_all_events(), tmp_path)
    text = (built / "fr" / "index.html").read_text(encoding="utf-8")

    assert (
        "<p>Le tableau de bord peut mettre environ une minute à s&#x27;ouvrir.</p>"
        in text
    )
    assert "<p>Cette page est un résumé. Seul le tableau de bord a les filtres" in text
    assert "can take about one minute" not in text
