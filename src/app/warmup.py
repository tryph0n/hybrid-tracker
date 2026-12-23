"""Fill the caches that the first visit of the default page reads, with no session."""

from app import cache, language, overview
from app.blocks import chart_theme
from tracker.display import i18n
from tracker.display.views import default_filters


def fill_default_page() -> None:
    """Fill, in each offered language, what the Overview reads with the default filters.

    The steps are those of the page, called with the arguments that the page
    gives: the read of the Hub (one for all the languages), the prepared events,
    the tables, the split of the count tiles, the counts of the block of states
    named (the states and the count of "No state named" that it reads), then the
    timeline and the domain bars in the light and the dark theme, because the
    theme of the first reader is unknown. It runs in a thread that has no
    session, so it sets the language of each step itself and reads nothing of a
    session.

    The read is the first step. An error is not caught here: the caller logs it.
    """
    for code in language.offered():
        loaded = cache.load_in(code)
        filters = default_filters(loaded.published)
        key = cache.state_key(loaded, filters)
        tables = cache.tables_at(loaded, key)
        shown = tables.shown
        if shown is None:
            continue
        cache.where_split_of(shown.lines, key)
        cache.top_states_of(shown.rows, key)
        cache.no_state_named_of(shown.rows, key)
        with i18n.language_of(code):
            for dark in (False, True):
                cache.domain_mix_chart(shown.in_domain, chart_theme(dark), code)
                overview.timeline_figure(
                    shown,
                    tables.stops,
                    filters,
                    chart_theme(dark),
                    loaded.revision_date,
                    code,
                )
