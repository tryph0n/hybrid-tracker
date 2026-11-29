"""The fakes of the Hugging Face client keep the signatures of the real client."""

import inspect

import huggingface_hub
import pytest
from test_hub import FakeCommitsApi, FakeDownload, FakeFilesApi
from test_publish import FakeHfApi as PublishApi
from test_store import FakeHfApi as StoreApi

FAKE_CLASSES = [PublishApi, StoreApi, FakeCommitsApi, FakeFilesApi]


def public_methods(cls):
    return [
        name
        for name, _ in inspect.getmembers(cls, inspect.isfunction)
        if not name.startswith("_")
    ]


METHODS = [
    pytest.param(cls, name, id=f"{cls.__module__}.{cls.__name__}.{name}")
    for cls in FAKE_CLASSES
    for name in public_methods(cls)
]


def refused_names(fake, real):
    """Names of the fake parameters that the real callable refuses."""
    params = inspect.signature(fake).parameters.values()
    if any(p.kind in (p.VAR_POSITIONAL, p.VAR_KEYWORD) for p in params):
        return []
    accepted = inspect.signature(real).parameters
    return [p.name for p in params if p.name != "self" and p.name not in accepted]


@pytest.mark.parametrize(("cls", "name"), METHODS)
def test_fake_method_exists_on_the_real_client(cls, name):
    real = getattr(huggingface_hub.HfApi, name, None)
    assert real is not None, f"HfApi has no method {name}"
    refused = refused_names(getattr(cls, name), real)
    assert not refused, f"HfApi.{name} refuses the parameters {refused}"


def test_fake_download_matches_hf_hub_download():
    refused = refused_names(FakeDownload.__call__, huggingface_hub.hf_hub_download)
    assert not refused, f"hf_hub_download refuses the parameters {refused}"


def test_the_compare_catches_a_drifted_fake():
    class Drifted:
        def create_commit(self, *, repo_id, no_such_parameter):
            raise NotImplementedError

    refused = refused_names(Drifted.create_commit, huggingface_hub.HfApi.create_commit)
    assert refused == ["no_such_parameter"]
