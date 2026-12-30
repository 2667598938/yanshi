"""Upload and vision boundaries shared by both local and remote object storage."""

import hashlib
from io import BytesIO
from types import SimpleNamespace

import pytest
import pyvips

from app.errors import ApiError
from app.services.attachments import transform
from app.services.image_codecs import attachment_jpeg, checked_mime
from app.tests.image_samples import jpeg, solid
from scripts import check_image_codecs


@pytest.mark.parametrize("fmt", ["jpeg", "png", "webp"])
def test_raster_upload_and_vision_validate_actual_bytes(fmt):
    data = solid(75, 48, (255, 0, 0)).write_to_buffer("." + fmt)
    mime = f"image/{fmt}"
    assert checked_mime(data) == mime
    result, w, h = attachment_jpeg(data, "test." + fmt.upper(), mime, avatar=False)
    decoded = pyvips.Image.jpegload_buffer(result)
    assert (w, h) == (decoded.width, decoded.height) == (75, 48)
    assert decoded(10, 10) == pytest.approx([255, 0, 0], abs=5)
    for broken in (data[:-1], data[: len(data) // 2]):
        with pytest.raises(ValueError):
            checked_mime(broken)
        with pytest.raises(ValueError):
            attachment_jpeg(broken, "test." + fmt, mime, avatar=True)


def test_orientation_is_applied_without_retaining_metadata():
    image = solid(96, 32, (40, 90, 70))
    image.set_type(pyvips.GValue.gint_type, "orientation", 6)
    data = image.jpegsave_buffer()
    assert pyvips.Image.jpegload_buffer(data).get("orientation") == 6
    result, w, h = attachment_jpeg(data, "camera.jpg", "image/jpeg", avatar=False)
    decoded = pyvips.Image.jpegload_buffer(result)
    assert (w, h) == (decoded.width, decoded.height) == (32, 96)
    assert not {"exif-data", "orientation", "icc-profile-data"} & set(decoded.get_fields())


def test_avatar_crops_center_and_flattens_transparency_on_white():
    center = solid(64, 64, (0, 0, 0, 0))
    border = solid(64, 64, (0, 0, 200, 255))
    data = border.join(center, "horizontal").join(border, "horizontal").pngsave_buffer()
    result, w, h = attachment_jpeg(data, "face.png", "image/png", avatar=True)
    decoded = pyvips.Image.jpegload_buffer(result)
    assert (w, h, decoded.bands) == (512, 512, 3)
    assert decoded.min() >= 250


@pytest.mark.parametrize("width,height", [(4096, 200), (100, 4096), (4096, 1)])
def test_long_edge_is_limited_without_zero_size(width, height):
    data = jpeg(width, height)
    _, w, h = attachment_jpeg(data, "a.jpg", "image/jpeg", avatar=False)
    assert (w, h) == (max(1, width // 2), max(1, height // 2))


@pytest.mark.parametrize("data", [b"<svg/>", b"GIF89a", b"II*\x00", b"RIFF0000WAVE", b""])
def test_unsupported_formats_never_use_generic_decoders(data):
    with pytest.raises(ValueError, match="unsupported"):
        checked_mime(data)


@pytest.mark.parametrize("width,height", [(1, 4097), (4097, 32)])
def test_rejects_oversized_header_before_pixel_decode(width, height, monkeypatch):
    data = jpeg(width, height)
    monkeypatch.setattr(pyvips.Image, "copy_memory", lambda self: pytest.fail("decoded pixels"))
    with pytest.raises(ValueError, match="dimensions"):
        attachment_jpeg(data, "test.jpg", "image/jpeg", avatar=True)
    with pytest.raises(ValueError, match="dimensions"):
        checked_mime(data)


@pytest.mark.parametrize("name,mime", [("x.jpg", "image/png"), ("x.png", "image/jpeg")])
def test_content_type_and_extension_must_both_match(name, mime):
    upload = SimpleNamespace(filename=name, content_type=mime, file=BytesIO(jpeg(8, 8)))
    with pytest.raises(ApiError) as error:
        transform(upload, avatar=False, max_bytes=8192)
    assert error.value.status == 400


def test_retry_fingerprint_uses_original_bytes_and_slot():
    data = solid(80, 60, (4, 5, 6)).pngsave_buffer()
    upload = SimpleNamespace(filename="x.png", content_type="image/png", file=BytesIO(data))
    with pytest.raises(ApiError, match="大小限制"):
        transform(upload, avatar=False, max_bytes=len(data) - 1)
    result, size, width, height, digest = transform(
        upload, avatar=False, max_bytes=len(data), mistake_slot="slot"
    )
    with result:
        content = result.read()
    assert (size, width, height) == (len(content), 80, 60)
    assert checked_mime(content) == "image/jpeg"
    assert digest == hashlib.sha256(b"\0\0\0\x04slot" + data).hexdigest()


def test_runtime_gate_rejects_leftover_pillow_or_mismatched_native_library(monkeypatch):
    check_image_codecs.main()
    monkeypatch.setattr(check_image_codecs, "find_spec", lambda name: object())
    with pytest.raises(RuntimeError, match="PIL"):
        check_image_codecs.main()
    monkeypatch.setattr(check_image_codecs, "find_spec", lambda name: None)
    monkeypatch.setattr(pyvips, "version", lambda i: 0)
    with pytest.raises(RuntimeError, match="libvips"):
        check_image_codecs.main()
