"""Fixtures of the browser tests: the address of the app and a checked page load.

Run them against a running app: `uv run --group browser pytest browser_tests`,
with `--base-url` for an address other than the default.
"""

import logging
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from pathlib import Path

import pytest
from checks import check_page, mounted, screenshot_whole_page, watch
from playwright.sync_api import Browser, Page, Playwright

logger = logging.getLogger(__name__)

DEFAULT_URL = "http://127.0.0.1:8501"
THEMES = ("light", "dark")
LANGUAGES = ("en", "fr")
WIDTHS = ("desktop", "phone")
MOUNT_TIMEOUT_MS = 20_000
HERE = Path(__file__).parent

OpenPage = Callable[..., AbstractContextManager[Page]]


def pytest_addoption(parser: pytest.Parser) -> None:
    """Add the folder of the screenshots and the wait of each page check."""
    parser.addoption(
        "--screenshots-dir",
        default="browser-screenshots",
        help="Folder for the screenshot of each page load",
    )
    parser.addoption(
        "--check-timeout",
        type=int,
        default=60,
        help="Seconds that a page load may take to settle before its check fails",
    )


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Let the browser tests open sockets: the browser and the test apps use them.

    The project sets `--disable-socket` for the data tests of `tests/`, which
    this hook leaves as they are.
    """
    for item in items:
        if item.path.is_relative_to(HERE):
            item.add_marker(pytest.mark.enable_socket)


def context_args_of(playwright: Playwright, width: str) -> dict[str, object]:
    """Return the context arguments of a width.

    The phone is the `iPhone 13` device (390 px wide, touch, mobile), with a
    device scale factor of 1 to keep the screenshots small.
    """
    if width == "phone":
        return {**playwright.devices["iPhone 13"], "device_scale_factor": 1}
    return {"viewport": {"width": 1280, "height": 900}}


@pytest.fixture(scope="session")
def app_url(base_url: str | None) -> str:
    """Return the address of the app: `--base-url`, else the default port."""
    return (base_url or DEFAULT_URL).rstrip("/")


@pytest.fixture(scope="session")
def screenshots_dir(request: pytest.FixtureRequest) -> Path:
    """Return the folder of the screenshots, made when it does not exist."""
    folder = Path(request.config.getoption("--screenshots-dir"))
    folder.mkdir(parents=True, exist_ok=True)
    return folder


@pytest.fixture(scope="session")
def check_timeout_ms(request: pytest.FixtureRequest) -> int:
    """Return the wait of a page check, in milliseconds."""
    return request.config.getoption("--check-timeout") * 1000


@pytest.fixture
def open_page(
    browser: Browser,
    playwright: Playwright,
    app_url: str,
    screenshots_dir: Path,
    check_timeout_ms: int,
) -> OpenPage:
    """Return a function that opens a page in a new context and checks it.

    The function is a context manager. It loads `app_url` with the path and the
    query, runs `check_page`, saves a screenshot (also when the check fails), and
    gives the page to the test.
    """

    @contextmanager
    def open_one(
        path: str = "",
        query: str = "",
        *,
        name: str,
        theme: str = "light",
        width: str = "desktop",
        **context_args: object,
    ) -> Iterator[Page]:
        """Open the page and give it, after the checks and the screenshot.

        When the app does not mount at all (no root element), the load runs once
        more: a blank page is not a fault of a page. A page that mounted and shows
        a fault is never loaded again.

        Args:
            path: The address path of the page, empty for the Overview.
            query: The query string of the address, without the `?`.
            name: The name of the load, for the screenshot and the fault message.
            theme: The colour scheme of the browser, `light` or `dark`.
            width: `desktop` (1280 px) or `phone` (the `iPhone 13` device).
            **context_args: More arguments for the browser context; they
                replace those of the width.
        """
        context = browser.new_context(
            **{
                **context_args_of(playwright, width),
                "color_scheme": theme,
                **context_args,
            }
        )
        try:
            page = context.new_page()
            events = watch(page)
            address = f"{app_url}/{path}" + (f"?{query}" if query else "")
            page.goto(address)
            if not mounted(page, MOUNT_TIMEOUT_MS):
                logger.warning("%s: the app did not mount, %s", name, events)
                page.reload()
            try:
                check_page(page, name, theme, check_timeout_ms, events)
            finally:
                screenshot_whole_page(page, screenshots_dir / f"{name}.png")
            yield page
        finally:
            context.close()

    return open_one
