"""Figure builders of the dashboard, on frames built by hand."""

import pandas as pd

from tracker.display.charts import countries_bar


def test_the_country_bars_keep_the_countries_tied_at_the_cut():
    # 14 countries with 2 events and 3 with 1: the 3 tie for place 15.
    events = [2] * 14 + [1] * 3
    counts = pd.DataFrame(
        {"country": [f"Country {n}" for n in range(17)], "events": events}
    )

    bars = countries_bar(counts).data[0]

    assert len(bars.y) == 17
    assert sorted(bars.x) == [1] * 3 + [2] * 14
