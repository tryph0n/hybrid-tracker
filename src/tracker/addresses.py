"""Web addresses that the data run and the display layer both use."""

SITE_URL = "https://tryph0n.github.io/hybrid-tracker/"
"""The address of the static front page, a project site: its pages are `en/` and `fr/` under it."""

DASHBOARD_URL = "https://hybrid-tracker.onrender.com"
"""The address of the dashboard, the one home that the cards and the front page read."""

LANGUAGE_PARAM = "lang"
"""The name of the address parameter that sets the language of the dashboard: the dashboard reads it and the front page writes it in each link to the dashboard."""

WHERE_PARAM = "where"
"""The name of the address parameter that sets the place filter of the Incidents page: the dashboard reads it and the front page writes it in its link to the incidents at a place."""

WAKE_PATH = "_stcore/health"
"""The path of the dashboard that the front page requests to start it, the health path that the deploy check also requests."""

PRIVACY_CONTROLLER = "tryph0n"
"""The GitHub user name of the controller that the "Data and privacy" text names."""

PRIVACY_CONTACT = "tryph0n-privacy.establish921@aleeas.com"
"""The address for requests on the data of a visitor: an alias that forwards to the controller."""

LAYER_PARAM = "layer"
"""The name of the address parameter that turns a layer of the points map on: the dashboard reads it and the front page writes it in its link to the map. It can repeat, one value for each layer."""
