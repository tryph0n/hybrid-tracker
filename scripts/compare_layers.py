"""Fail when the pushed image does not hold the layers of the scanned image.

The image job of deploy.yml scans the image that it built into the local daemon,
then builds it a second time for the push. A base image tag that moved between
the two builds, or a cache miss, would publish layers that no scan has read. This
script compares the layer list (`rootfs.diff_ids`) of the two images and fails
closed: a list that is missing, empty, not valid JSON or different fails, with a
message that names the image and the reason.

Usage (standard library only, run by the image job):
    python3 scripts/compare_layers.py IMAGE PUSHED_JSON LOCAL_JSON

PUSHED_JSON holds the output of
`docker buildx imagetools inspect IMAGE@DIGEST --format '{{json .Image}}'`.
LOCAL_JSON holds the output of
`docker image inspect IMAGE --format '{{json .RootFS.Layers}}'`.
"""

import json
import sys
from pathlib import Path


class LayerError(Exception):
    """The layers of an image cannot be read or do not match."""


def pushed_layers(text: str) -> list[str]:
    """The layer list of the pushed image, from the output of imagetools inspect.

    buildx prints one image object when the index holds one image, also when its
    other manifests are attestations, and a map from platform to image object only
    when the index holds several platforms. A map has no `rootfs` key, so it fails
    closed: the comparison needs one image.

    Raises:
        LayerError: The text is not JSON, not an object or holds no layer list.
    """
    try:
        data = json.loads(text)
    except json.JSONDecodeError as error:
        raise LayerError(f"the pushed image data is not JSON: {error}") from error
    if not isinstance(data, dict):
        raise LayerError("the pushed image data is not an object")
    rootfs = data.get("rootfs")
    layers = rootfs.get("diff_ids") if isinstance(rootfs, dict) else None
    return checked(layers, "pushed")


def local_layers(text: str) -> list[str]:
    """The layer list of the scanned image, from `docker image inspect`.

    Raises:
        LayerError: The text is not JSON or holds no layer.
    """
    try:
        layers = json.loads(text)
    except json.JSONDecodeError as error:
        raise LayerError(f"the scanned image data is not JSON: {error}") from error
    return checked(layers, "scanned")


def checked(layers: object, side: str) -> list[str]:
    """The layer list, when it is a non-empty list of strings."""
    if not isinstance(layers, list) or not layers:
        raise LayerError(f"the {side} image has no layer list")
    if not all(isinstance(layer, str) and layer for layer in layers):
        raise LayerError(f"the {side} image has a layer that is not a digest")
    return layers


def compare(pushed_text: str, local_text: str) -> None:
    """Raise when the two layer lists differ.

    Raises:
        LayerError: A list cannot be read, or the lists differ.
    """
    pushed = pushed_layers(pushed_text)
    local = local_layers(local_text)
    if pushed != local:
        raise LayerError(
            f"the pushed image has {len(pushed)} layers and the scanned image "
            f"has {len(local)}, and the lists differ"
        )


def main(argv: list[str]) -> int:
    """Compare the two files that the arguments name; return the exit code."""
    if len(argv) != 3:
        print(__doc__, file=sys.stderr)
        return 2
    image, pushed_file, local_file = argv
    try:
        compare(
            Path(pushed_file).read_text(encoding="utf-8"),
            Path(local_file).read_text(encoding="utf-8"),
        )
    except (LayerError, OSError) as error:
        print(f"{image}: {error}", file=sys.stderr)
        return 1
    print(f"{image}: the pushed image and the scanned image have the same layers")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
