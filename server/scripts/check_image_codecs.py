"""Verify the installed image stack in CI and in the API container."""

from importlib.metadata import PackageNotFoundError, version
from importlib.util import find_spec

import pyvips


def main():
    try:
        version("pillow")
    except PackageNotFoundError:
        if find_spec("PIL") is not None:
            raise RuntimeError("unexpected PIL module") from None
    else:
        raise RuntimeError("unexpected Pillow installation")

    native = ".".join(str(pyvips.version(i)) for i in range(3))
    if native != version("pyvips-binary"):
        raise RuntimeError(f"unexpected libvips version {native}")
    sample = pyvips.Image.black(32, 24).new_from_image([255, 0, 0])
    for fmt in ("jpeg", "png", "webp"):
        encoded = getattr(sample, fmt + "save_buffer")(keep="none")
        decoded = getattr(pyvips.Image, fmt + "load_buffer")(encoded, fail_on="warning")
        if (decoded.width, decoded.height, decoded.bands) != (32, 24, 3) or decoded[0].avg() < 240:
            raise RuntimeError(f"{fmt} round trip failed")
    print(f"pyvips {version('pyvips')}, libvips {native}: JPEG, PNG, WebP OK")


if __name__ == "__main__":
    main()
