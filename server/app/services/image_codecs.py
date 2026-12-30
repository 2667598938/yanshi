"""Decode only the three raster formats accepted by the attachment API."""

from pathlib import Path

import pyvips

# The operation cache otherwise keeps private input buffers alive across requests.
pyvips.cache_set_max(0)

MAX_INPUT_EDGE = 4096
MAX_EDGE = 2048
AVATAR_SIZE = 512
SUFFIXES = {
    "image/jpeg": {".jpg", ".jpeg"},
    "image/png": {".png"},
    "image/webp": {".webp"},
}


def _open(data):
    # Never let generic format discovery route an upload to another native loader.
    if data.startswith(b"\xff\xd8\xff"):
        mime, loader = "image/jpeg", pyvips.Image.jpegload_buffer
    elif data.startswith(b"\x89PNG\r\n\x1a\n"):
        # libpng can finish the pixels without reading the final IEND chunk.
        if not data.endswith(b"\0\0\0\0IEND\xaeB\x60\x82"):
            raise ValueError("incomplete PNG")
        mime, loader = "image/png", pyvips.Image.pngload_buffer
    elif data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        mime, loader = "image/webp", pyvips.Image.webpload_buffer
    else:
        raise ValueError("unsupported image")
    image = loader(data, access="sequential", fail_on="warning")
    # libvips reads the header lazily. Bound both axes before evaluating pixels.
    if not (1 <= image.width <= MAX_INPUT_EDGE and 1 <= image.height <= MAX_INPUT_EDGE):
        raise ValueError("invalid image dimensions")
    return mime, image


def checked_mime(data):
    """Validate the complete first frame before sending the original bytes to vision."""
    try:
        mime, image = _open(data)
        image.avg()  # Force decoding without retaining a full pixel buffer.
        return mime
    except pyvips.Error as exc:
        raise ValueError("invalid image") from exc


def attachment_jpeg(data, filename, content_type, *, avatar):
    try:
        mime, image = _open(data)
        if mime != content_type or Path(filename or "").suffix.lower() not in SUFFIXES[mime]:
            raise ValueError("bad mime/ext")
        # Decode the entire frame, including pixels that a crop would discard.
        image = image.copy_memory().autorot().colourspace("srgb")
        if image.hasalpha():
            image = image.flatten(background=[255, 255, 255])
        if avatar:
            edge = min(image.width, image.height)
            image = image.crop((image.width - edge) // 2, (image.height - edge) // 2, edge, edge)
            image = image.resize(AVATAR_SIZE / edge, kernel="lanczos3")
        elif (edge := max(image.width, image.height)) > MAX_EDGE:
            image = image.resize(MAX_EDGE / edge, kernel="lanczos3")
        return image.jpegsave_buffer(Q=88, keep="none"), image.width, image.height
    except pyvips.Error as exc:
        raise ValueError("invalid image") from exc
