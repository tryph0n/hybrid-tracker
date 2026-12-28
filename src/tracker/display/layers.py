"""The layers of the points map that a link can turn on: the one list that the front page and the dashboard read.

The front page writes one link for each entry, and the dashboard accepts only
these names in the `layer` parameter of its address. The list holds nothing
else: the levels, the drawing and the toggle of a layer stay in its own module.
"""

from collections.abc import Iterable
from typing import NamedTuple

from tracker.display.i18n import LazyString, lazy_gettext

GNSS = "gnss"
"""The name of the GNSS interference layer in the address."""


class Layer(NamedTuple):
    """One layer of the points map."""

    name: str
    """The value of the `layer` parameter that turns the layer on."""

    link_text: LazyString
    """The text of the link of the front page that opens the map with the layer on."""


LAYERS = (Layer(GNSS, lazy_gettext("GNSS interference (low navigation quality)")),)
"""Each layer, in the order of the links of the front page."""


def requested(values: Iterable[str]) -> list[str]:
    """The names of the list among the values of the `layer` parameter, once each, in the order given.

    A name that is not on the list has no effect, so an old or wrong link still
    opens the map.

    Args:
        values: The values of the parameter in the address.
    """
    known = {layer.name for layer in LAYERS}
    return list(dict.fromkeys(value for value in values if value in known))
