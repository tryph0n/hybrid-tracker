"""scripts/compare_layers.py: the pushed image must hold the layers of the scanned image."""

import importlib.util
import json

import pytest
from conftest import ROOT

spec = importlib.util.spec_from_file_location(
    "compare_layers", ROOT / "scripts" / "compare_layers.py"
)
compare_layers = importlib.util.module_from_spec(spec)
spec.loader.exec_module(compare_layers)

# Output of `docker buildx imagetools inspect <image>@<digest> --format '{{json .Image}}'`
# on the published image (provenance: mode=max), cut to the fields that the script reads.
REAL_PUSHED = (ROOT / "tests" / "fixtures" / "imagetools_image.json").read_text(
    encoding="utf-8"
)
REAL_LAYERS = json.loads(REAL_PUSHED)["rootfs"]["diff_ids"]


def image(layers):
    return json.dumps({"rootfs": {"type": "layers", "diff_ids": layers}})


def test_the_real_pushed_form_equals_the_scanned_layers():
    compare_layers.compare(REAL_PUSHED, json.dumps(REAL_LAYERS))


@pytest.mark.parametrize(
    ("pushed", "local", "reason"),
    [
        (image(["sha256:a", "sha256:b"]), '["sha256:a", "sha256:c"]', "differ"),
        (image([]), "[]", "no layer list"),
        (image(["sha256:a"]), "[]", "scanned image has no layer list"),
        ("", '["sha256:a"]', "not JSON"),
        (image(["sha256:a"]), "", "not JSON"),
        ("null", '["sha256:a"]', "not an object"),
        (
            json.dumps(
                {
                    "linux/amd64": json.loads(image(["a"])),
                    "linux/arm64": json.loads(image(["a"])),
                }
            ),
            '["a"]',
            "no layer list",
        ),
        (json.dumps({"rootfs": {}}), '["a"]', "pushed image has no layer list"),
        (image([""]), '[""]', "not a digest"),
    ],
    ids=[
        "different-list",
        "both-empty",
        "scanned-empty",
        "pushed-empty-output",
        "scanned-empty-output",
        "pushed-not-an-object",
        "pushed-two-platforms",
        "pushed-no-layer-key",
        "layer-not-a-digest",
    ],
)
def test_a_list_that_differs_or_cannot_be_read_fails(pushed, local, reason):
    with pytest.raises(compare_layers.LayerError, match=reason):
        compare_layers.compare(pushed, local)


def test_the_command_exits_0_only_on_equal_layers_and_names_the_image_in_its_failure(
    tmp_path, capsys
):
    pushed = tmp_path / "pushed.json"
    local = tmp_path / "local.json"
    pushed.write_text(image(["sha256:a"]), encoding="utf-8")
    assert compare_layers.main(["box/img:tag", str(pushed), str(local)]) == 1
    assert capsys.readouterr().err.startswith("box/img:tag: ")
    local.write_text('["sha256:a"]', encoding="utf-8")
    assert compare_layers.main(["box/img:tag", str(pushed), str(local)]) == 0
    local.write_text('["sha256:b"]', encoding="utf-8")
    assert compare_layers.main(["box/img:tag", str(pushed), str(local)]) == 1
