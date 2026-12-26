"""Raster-only upload policy, JPEG output and privacy checks."""

import pytest
import pyvips

from app.infra.services.images import decode, normalize, solid_image


@pytest.mark.parametrize("kind", ["JPEG", "PNG", "WEBP"])
def test_supported_images_normalize_and_strip(kind):
    source = solid_image((30, 60), (32, 64, 80), kind)
    name, image = decode(source)
    assert name == kind
    image.set_type(pyvips.GValue.gstr_type, "exif-ifd0-Artist", "private")
    jpeg, w, h = normalize(image, avatar=True)
    assert (w, h) == (512, 512)
    mime, clean = decode(jpeg)
    assert mime == "JPEG" and not clean.get_typeof("exif-ifd0-Artist")
    assert normalize(image)[1:] == (30, 60)


def test_bounds_and_transparency():
    with pytest.raises(ValueError):
        decode(solid_image((4097, 1), (0, 0, 1)))
    with pytest.raises(ValueError):
        decode(b"<svg></svg>")
    with pytest.raises(ValueError):
        decode(b"\\x89PNG\\r\\n\\x1a\\n")
    raw = pyvips.Image.black(16, 16, bands=4).copy(interpretation="srgb")
    _, decoded = decode(raw.pngsave_buffer())
    _, clean = decode(normalize(decoded)[0])
    assert clean.bands == 3 and min(clean(0, 0)) > 245
