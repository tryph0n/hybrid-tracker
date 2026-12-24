"""Fill the caches that the first visit of the default page reads, with no session."""

from app import activity, cache, language, overview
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

    Before each step it waits while a session run is in progress, so a visitor
    who comes during the warm-up gets the CPU first; with no session, each step
    runs at once. It never stops inside a step.

    The read is the first step. An error is not caught here: the caller logs it.
    """
    for code in language.offered():
        activity.wait_until_idle()
        loaded = cache.load_in(code)
        filters = default_filters(loaded.published)
        key = cache.state_key(loaded, filters)
        activity.wait_until_idle()
        tables = cache.tables_at(loaded, key)
        shown = tables.shown
        if shown is None:
            continue
        activity.wait_until_idle()
        cache.where_split_of(shown.lines, key)
        activity.wait_until_idle()
        cache.top_states_of(shown.rows, key)
        activity.wait_until_idle()
        cache.no_state_named_of(shown.rows, key)
        with i18n.language_of(code):
            for dark in (False, True):
                activity.wait_until_idle()
                cache.domain_mix_chart(shown.in_domain, chart_theme(dark), code)
                activity.wait_until_idle()
                overview.timeline_figure(
                    shown,
                    tables.stops,
                    filters,
                    chart_theme(dark),
                    loaded.revision_date,
                    code,
                )
