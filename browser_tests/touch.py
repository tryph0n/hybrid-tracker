"""The touch gestures of the browser tests, sent through the DevTools Protocol."""

from playwright.sync_api import Page

SWIPE_PX = 200
"""The length of a swipe, in CSS pixels."""

STEPS = 10
"""The `touchMove` events of one swipe."""


def swipe_up(page: Page, *fingers: tuple[float, float]) -> None:
    """Send a touch swipe up, with one finger from each of these points."""
    session = page.context.new_cdp_session(page)
    try:
        for step in range(STEPS + 1):
            moved = SWIPE_PX * step / STEPS
            session.send(
                "Input.dispatchTouchEvent",
                {
                    "type": "touchMove" if step else "touchStart",
                    "touchPoints": [
                        {"x": x, "y": y - moved, "id": finger}
                        for finger, (x, y) in enumerate(fingers)
                    ],
                },
            )
        session.send(
            "Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []}
        )
    finally:
        session.detach()
