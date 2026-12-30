"""The labels, the address paths and the storage key that the dashboard and the static front page share.

The page builds without Streamlit, so these values live here and the dashboard
imports them: a copy in each front end would drift.
"""

from tracker.display.i18n import lazy_gettext

THEME_KEY = "hybrid-tracker-theme"
"""The key of the local storage of the browser that holds the theme chosen on the static front page: `light` or `dark`, never an identifier. The key starts with the project name because all the project sites of one GitHub account share one origin."""

OVERVIEW_PATH = "overview"
"""The address path of the Overview page."""

PLACE_TILES_HEADING = lazy_gettext("Place given by the sources")
"""The heading of the block of the Overview page that counts the incidents by the place that the sources give."""

INCIDENTS_PATH = "events"
"""The address path of the Incidents page."""

MAP_PATH = "map"
"""The address path of the Geography page."""

MAP_ANCHOR = "points-map"
"""The anchor of the card of the points map on the Geography page: a link that opens the map ends with it, so the map is on the screen of a phone."""

COORDINATE_SOURCES_HEADING = lazy_gettext("Sources with and without coordinates")
"""The heading of the block under the points map that names the sources of each kind."""

COUNTRIES_PATH = "countries"
"""The address path of the Countries affected page."""

DATA_PATH = "data"
"""The address path of the Data and method page."""

DATA_TITLE = lazy_gettext("Data and method")
"""The title of the Data and method page."""

INCLUSION_HEADING = lazy_gettext("What the data includes")
"""The heading of the section of the Data and method page that gives the inclusion rule."""

PUBLISHED_DATASETS_HEADING = lazy_gettext("Published datasets")
"""The heading of the section of the Data and method page that gives the datasets."""

CREDITS_PATH = "credits"
"""The address path of the Credits page."""

CREDITS_TITLE = lazy_gettext("Credits")
"""The title of the Credits page."""

ABOUT_PATH = "about"
"""The address path of the About page."""

ABOUT_TITLE = lazy_gettext("About")
"""The title of the About page."""

LIST_ALL_LABEL = lazy_gettext("All incidents")
"""The label of every link that opens the list of all the incidents."""

AUTHORITY_LABEL = lazy_gettext("By an authority")
"""The label of every link that opens the incidents attributed by an authority."""

RANK_COUNTRIES_LABEL = lazy_gettext("Rank countries")
"""The label of the link that opens the Countries affected page."""

VS_PRIOR_LABEL = lazy_gettext("vs. prior 30 days")
"""The base period under the change of the last 30 days."""

ERROR_LABEL = lazy_gettext("Report an error")
"""The label of every link to the error form."""

SOURCE_LABEL = lazy_gettext("Source code")
"""The label of the link to the repository."""

DOCUMENTATION_LABEL = lazy_gettext("Documentation")
"""The label of the link to the documentation."""

PRIVACY_PATH = "privacy"
"""The address path of the Data and privacy page, and the folder of its page on the front site."""

PRIVACY_TITLE = lazy_gettext("Data and privacy")
"""The title of the Data and privacy page and the label of the link to it."""

PRIVACY_DESCRIPTION = lazy_gettext(
    "Who receives which data of a visitor, why, for how long, and what the visitor can do."
)
"""The one-sentence description of the Data and privacy page, for the menu help and the link preview."""

PROJECT_SENTENCE = lazy_gettext(
    "Maps and charts of drone incidents, sabotage, cyber incidents and "
    "other events in Europe since 2022 (and a few cyber campaigns that began "
    "earlier and were still active in 2022), as open and NonCommercial "
    "datasets record them."
)
"""The project sentence of the README, the package description, the Overview and the front page."""

WARNING = lazy_gettext(
    "A reported incident is not a confirmed one, and a confirmed one is not an "
    "attribution. An attribution is a statement of the source named in each "
    "event, not an established fact."
)
"""The warning that follows the project sentence on the Overview and on the front page."""
