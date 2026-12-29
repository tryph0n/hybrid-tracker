"""The colours made from a colour and an opacity."""

from tracker.display.colours import blend, rgba


def test_the_mix_of_two_colours_at_an_opacity_is_rounded_per_channel():
    assert blend("#000000", "#ffffff", 0.5) == "#808080"
    assert blend("#ff0000", "#0000ff", 0.25) == "#4000bf"


def test_a_colour_is_written_as_rgba_with_its_opacity():
    assert rgba("#0a141e", 0.5) == "rgba(10, 20, 30, 0.5)"
