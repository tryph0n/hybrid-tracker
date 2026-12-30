"""Record the dashboard in use: the picture of the README and the video of the docs.

The script opens a running app in Chromium, plays two short stories on it, and gives the
frames to ffmpeg. "Record the dashboard again" in docs/app.md says when to run it, and
with which command.

The picture plays once and ends within `PICTURE_SECONDS`, because it starts alone and has
no control: WCAG 2.2, success criterion 2.2.2, technique G152. The video has controls, so
it can be longer.
"""

import argparse
import logging
import math
import subprocess
import tempfile
import time
from collections.abc import Callable
from itertools import pairwise
from pathlib import Path

from checks import SETTLED
from playwright.sync_api import Locator, Page, sync_playwright
from probe import CHART_SELECTOR

from tracker.paths import ROOT

logger = logging.getLogger(__name__)

PICTURE = ROOT / "docs" / "img" / "dashboard.gif"
VIDEO = ROOT / "docs" / "_static" / "dashboard.mp4"
SIZE = {"width": 1280, "height": 900}
PICTURE_SECONDS = 4.8
SETTLE_MS = 60_000
MAP_MS = 1_800
"""The map draws its points after the page settles, and nothing in the page says when."""

PICTURE_FILTER = (
    "fps=20,mpdecimate=hi=1:lo=1:frac=0,split[a][b];[a]palettegen[palette];"
    "[b][palette]paletteuse=dither=none:diff_mode=rectangle"
)
PICTURE_OPTIONS = ["-filter_complex", PICTURE_FILTER, "-fps_mode", "vfr", "-loop", "-1"]
# At -crf 27 the text is sharp and the file stays under the 1 MB of the commit hook.
VIDEO_OPTIONS = [
    *("-vf", "fps=30,scale=out_color_matrix=bt709:out_range=tv,format=yuv420p"),
    *("-c:v", "libx264", "-preset", "veryslow", "-crf", "27", "-an"),
    *("-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709"),
    *("-movflags", "+faststart"),
]


def settle(page: Page, hold_ms: int) -> None:
    """Wait until the page has drawn its data, then keep it still for a reader."""
    page.wait_for_function(SETTLED, timeout=SETTLE_MS)
    page.wait_for_timeout(hold_ms)


def bring(target: Locator, block: str) -> None:
    """Scroll slowly until the target is at the `start`, `center` or `end` of the view."""
    target.evaluate(
        "(node, block) => node.scrollIntoView({behavior: 'smooth', block})", block
    )
    target.page.wait_for_timeout(900)


def points_map(page: Page) -> Locator:
    """Return the map of the page Geography that shows the incidents at a place."""
    return page.locator(CHART_SELECTOR).first


def choose_90_days(page: Page) -> None:
    """Set the period to the last 90 days, and point at the first count."""
    page.get_by_role("combobox", name="Period").click()
    page.wait_for_timeout(200)
    page.get_by_role("option", name="Last 90 days").click()
    settle(page, 0)
    page.get_by_test_id("stMetricValue").first.hover()
    page.wait_for_timeout(MAP_MS)


def show_one_filter(page: Page) -> None:
    """Play the story of the picture: one filter changes the counts and the map."""
    page.wait_for_timeout(900)
    choose_90_days(page)


def show_the_filters(page: Page) -> None:
    """Play the story of the video: two filters, two pages, and all incidents again."""
    countries = page.get_by_role("combobox", name="Countries")
    pages = page.get_by_test_id("stTopNav")
    sidebar = page.get_by_test_id("stSidebar")
    page.wait_for_timeout(2_500)
    bring(page.get_by_test_id("stPlotlyChart").first, "center")
    page.wait_for_timeout(2_000)
    pages.get_by_role("link", name="Geography").click()
    settle(page, 500)
    bring(points_map(page), "end")
    page.wait_for_timeout(1_500)
    choose_90_days(page)
    page.wait_for_timeout(1_500)
    bring(countries, "center")
    countries.click()
    countries.press_sequentially("Germ", delay=120)
    page.wait_for_timeout(400)
    page.get_by_role("option", name="Germany").click()
    page.keyboard.press("Escape")
    settle(page, MAP_MS + 1_500)
    pages.get_by_role("link", name="Overview").click()
    settle(page, 3_000)
    sidebar.get_by_role("button", name="Reset filters").click()
    settle(page, 2_500)


def record(page: Page, story: Callable[[Page], None]) -> list[tuple[float, bytes]]:
    """Play a story, and return the time in seconds and the image of each frame.

    The browser gives a frame only when the page changes, so the last image comes again
    with the time of the end.
    """
    frames: list[tuple[float, bytes]] = []
    page.screencast.start(
        on_frame=lambda frame: frames.append(
            (frame["timestamp"] / 1_000, frame["data"])
        ),
        size=SIZE,
        quality=100,
    )
    story(page)
    end = time.time()
    page.screencast.stop()
    frames.sort()
    return [*frames, (end, frames[-1][1])]


def encode(
    frames: list[tuple[float, bytes]],
    target: Path,
    options: list[str],
    limit: float = math.inf,
) -> None:
    """Write the frames to a file that lasts at most `limit` seconds.

    A longer recording plays faster, so a slow machine does not break the limit.
    """
    rate = min(1.0, limit / (frames[-1][0] - frames[0][0]))
    with tempfile.TemporaryDirectory() as folder:
        lines = []
        for number, ((start, image), (end, _)) in enumerate(pairwise(frames)):
            Path(folder, f"{number}.jpg").write_bytes(image)
            lines.append(f"file {number}.jpg\nduration {(end - start) * rate:.4f}\n")
        # ffmpeg ignores the duration of the last file: name that file once more.
        lines.append(lines[-1])
        source = Path(folder, "frames.txt")
        source.write_text("".join(lines))
        command = ["ffmpeg", "-loglevel", "error", "-y", "-f", "concat", "-i"]
        subprocess.run([*command, str(source), *options, str(target)], check=True)
    logger.info("%s: %.0f KB", target.relative_to(ROOT), target.stat().st_size / 1_000)


def main() -> None:
    """Record the two stories on the app at the given address."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8501")
    base = parser.parse_args().base_url.rstrip("/")
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport=SIZE, color_scheme="light", locale="en-GB")
        for path in ("/map?period=90d&countries=DE", "/map?period=90d", "/", "/map"):
            page.goto(base + path)
            settle(page, MAP_MS)
        page.screencast.show_actions(
            cursor="pointer", duration=350, style={"title": "display: none"}
        )
        points_map(page).evaluate("(node) => node.scrollIntoView({block: 'end'})")
        page.wait_for_timeout(MAP_MS)
        picture = record(page, show_one_filter)
        page.goto(base)
        settle(page, 500)
        video = record(page, show_the_filters)
        browser.close()
    encode(picture, PICTURE, PICTURE_OPTIONS, limit=PICTURE_SECONDS)
    encode(video, VIDEO, VIDEO_OPTIONS)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    main()
