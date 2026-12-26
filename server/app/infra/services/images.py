"""Decode only the three supported raster formats, before storing or sharing an image."""

import pyvips

# Avoid retaining decoded pixels and private request buffers between requests.
pyvips.cache_set_max(0)
MAX_EDGE = 2048
AVATAR_SIZE = 512


def decode(data: bytes):
    """Dispatch directly to an allowlisted loader. Do not probe documents or vector files."""
    if data.startswith(b"\xff\xd8\xff"):
        kind, load = "JPEG", pyvips.Image.jpegload_buffer
    elif data.startswith(b"\x89PNG\r\n\x1a\n"):
        kind, load = "PNG", pyvips.Image.pngload_buffer
    elif data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        kind, load = "WEBP", pyvips.Image.webpload_buffer
    else:
        raise ValueError("unsupported image")
    try:
        image = load(data, fail_on="warning")
        if min(image.width, image.height) < 1 or max(image.width, image.height) > 4096:
            raise ValueError("invalid dimensions")
        # libvips is lazy. Force a complete decode before accepting a file for storage or AI.
        return kind, image.copy_memory()
    except pyvips.Error as exc:
        raise ValueError("invalid image") from exc


def normalize(image, *, avatar=False):
    image = image.autorot().colourspace("srgb")
    if image.hasalpha():
        image = image.flatten(background=[255, 255, 255])
    if avatar:
        side = min(image.width, image.height)
        image = image.crop((image.width - side) // 2, (image.height - side) // 2, side, side)
        scale = AVATAR_SIZE / side
    else:
        scale = min(1, MAX_EDGE / max(image.width, image.height))
    if scale != 1:
        image = image.resize(scale, kernel="lanczos3")
    return image.jpegsave_buffer(Q=88, strip=True), image.width, image.height


def solid_image(size, color, kind="JPEG"):
    """Small synthetic image for capability probes and test fixtures."""
    image = (
        pyvips.Image.black(*size, bands=3).new_from_image(list(color)).copy(interpretation="srgb")
    )
    if kind == "JPEG":
        return image.jpegsave_buffer(Q=90, strip=True)
    if kind == "PNG":
        return image.pngsave_buffer(strip=True)
    if kind == "WEBP":
        return image.webpsave_buffer(strip=True)
    raise ValueError("unsupported image")
