"""The links to the published datasets on the Hub."""

from tracker.sources import DATASETS, dataset_url


def dataset_link(family: str) -> str:
    """Return the Markdown link to the Hub page of the dataset of a licence family."""
    return f"[{DATASETS[family]}]({dataset_url(family)})"
