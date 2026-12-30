"""Synthetic pictures for API and browser tests."""

import pyvips


def solid(width, height, color):
    return pyvips.Image.black(width, height).new_from_image(list(color)).copy(interpretation="srgb")


def jpeg(width, height, color=(0, 128, 0)):
    return solid(width, height, color).jpegsave_buffer(Q=90, keep="none")
