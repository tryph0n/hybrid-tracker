"""Fixtures of the browser tests: the address of the app and a checked page load.

Run them against a running app: `uv run --group browser pytest browser_tests`,
with `--base-url` for an address other than the default.
"""

from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from pathlib import Path

import pytest
from checks import check_page
from playwright.sync_api import Browser, Page

DEFAULT_URL = "http://127.0.0.1:8501"
DESKTOP = {"width": 1280, "height": 900}
PHONE = {"width": 390, "height": 844}
WIDTHS = {"desktop": DESKTOP, "phone": PHONE}
THEMES = ("light", "dark")
LANGUAGES = ("en", "fr")

OpenPage = Callable[..., AbstractContextManager[Page]]


def pytest_addoption(parser: pytest.Parser) -> None:
    """Add the folder for the screenshots of the page loads."""
    parser.addoption(
        "--screenshots-dir",
        default="browser-screenshots",
        help="Folder for the screenshot of each page load",
    )


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Let the tests open sockets: the browser and the test apps use the network.

    The project sets `--disable-socket` for the data tests of `tests/`.
    """
    for item in items:
        item.add_marker(pytest.mark.enable_socket)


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


@pytest.fixture
def open_page(browser: Browser, app_url: str, screenshots_dir: Path) -> OpenPage:
    """Return a function that opens a page in a new context and checks it.

    The function is a context manager. It loads `app_url` with the path and the
    query, saves a screenshot, runs `check_page`, and then gives the page to the
    test. The screenshot comes before the checks, so a failed check keeps it.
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
        """Open the page and give it, after the screenshot and the checks.

        Args:
            path: The address path of the page, empty for the Overview.
            query: The query string of the address, without the `?`.
            name: The name of the load, for the screenshot and the fault message.
            theme: The colour scheme of the browser, `light` or `dark`.
            width: A key of `WIDTHS`.
            **context_args: More arguments for the browser context.
        """
        context = browser.new_context(
            viewport=WIDTHS[width], color_scheme=theme, **context_args
        )
        try:
            page = context.new_page()
            page.goto(f"{app_url}/{path}" + (f"?{query}" if query else ""))
            try:
                check_page(page, name)
            finally:
                page.screenshot(path=screenshots_dir / f"{name}.png", full_page=True)
            yield page
        finally:
            context.close()

    return open_one
