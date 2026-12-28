"""Build and verify the temporary Pillow 13.0.0 Linux/amd64 CPython 3.12 backport.

No PyPI release is impersonated: this is wheel build 1yanshi, not a new version.
Retire this overlay only after a verified, locked upstream release passes the audit.
"""

import argparse
import base64
import csv
import hashlib
import io
import os
import platform
import subprocess
import sys
import sysconfig
import tarfile
import tempfile
import urllib.request
import zipfile
from importlib import metadata
from pathlib import Path

COMMIT = "f1d7ae17507a9131ee5f7599dd045a6ef4d40e08"
UPSTREAM = "pillow-13.0.0-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl"
BUILD = UPSTREAM.replace("-cp312-", "-1yanshi-cp312-")
NATIVE = "PIL/_imagingmath.cpython-312-x86_64-linux-gnu.so"
INFO = "pillow-13.0.0.dist-info/"
PYPI = "https://files.pythonhosted.org/packages/"
INPUTS = {
    "pillow-13.0.0.tar.gz": (
        PYPI
        + "ce/a4/9cc30690a394a8305e8be4c9036aa16d0dfddadd09079860b582f562496d/pillow-13.0.0.tar.gz",
        "cdcd1ba258178f7356d74170c9a81ba4eab6a5d55748bc402a5a2a6fe6be3510",
    ),
    "up.patch": (
        f"https://github.com/python-pillow/Pillow/commit/{COMMIT}.patch",
        "53975af1d4e10057ac91a745343b91dc259d60ce4ee101f68459c107fedce035",
    ),
    UPSTREAM: (
        PYPI + "e6/99/fdf65cc539e266ab93546c261bdf98411fe165c6e4e13f9dbf597097192b/" + UPSTREAM,
        "42d63be3af4f9b951b199b0a9d23365d37ab14687e6d77b74940432c8515c4ca",
    ),
    "zig.whl": (
        PYPI
        + "0c/b7/ecfdce6368cc3664d301f7f52db4fe1004aa7da7a12c4a9bf1de534ff6ab/ziglang-0.13.0-py3-none-manylinux_2_12_x86_64.manylinux2010_x86_64.musllinux_1_1_x86_64.whl",
        "3ce0c9f16547e5d61b32e0d226926e9a2552ef4b91fccf7ab5ea1a623a77824b",
    ),
}
NATIVE_SHA = "d426f562f957a9749c98a16ba69f812e7663b2b418139377a8199124d4c4a0ae"
WHEEL_SHA = "a15d707931fb2ee0c9fd74dd4a72bd67f27d846612a4782d92cc3ad1b6156a38"


def check(path, expected):
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    if actual != expected:
        raise ValueError(f"unexpected SHA-256 for {path.name}: {actual}")


def inputs(root, offline):
    for name, (url, expected) in INPUTS.items():
        path = root / name
        if offline:
            path.write_bytes((offline / name).read_bytes())
        else:
            with urllib.request.urlopen(url, timeout=120) as response:
                path.write_bytes(response.read())
        check(path, expected)


def compile_math(root):
    with tarfile.open(root / "pillow-13.0.0.tar.gz") as archive:
        archive.extractall(root, filter="data")
    source = root / "pillow-13.0.0"
    subprocess.run(
        ["patch", "--batch", "-p1", "--fuzz=0", "-i", str(root / "up.patch")],
        cwd=source,
        check=True,
    )
    check(
        source / "src/_imagingmath.c",
        "d697d3af7939a965bd9d1d8778b4e5a65d9393cbaa9b74f8146e1f6a3de7d1dc",
    )
    check(
        source / "Tests/test_imagemath_lambda_eval.py",
        "8290812cf8b36c3bd5dea0fb49f0768d475a9d24627d85e8c9c4dc591ef450d3",
    )
    with zipfile.ZipFile(root / "zig.whl") as compiler:
        compiler.extractall(root)
    zig = root / "ziglang/zig"
    zig.chmod(0o700)
    native = root / "math.so"
    subprocess.run(
        [
            str(zig),
            "cc",
            "-shared",
            "-target",
            "x86_64-linux-gnu.2.27",
            "-std=c11",
            "-O2",
            "-fPIC",
            "-fwrapv",
            "-fno-sanitize=undefined",
            "-s",
            "-I" + sysconfig.get_path("include"),
            "src/_imagingmath.c",
            "-lm",
            "-o",
            str(native),
        ],
        cwd=source,
        env={"PATH": os.defpath, "HOME": str(root)},
        check=True,
    )
    check(native, NATIVE_SHA)
    return native.read_bytes()


def repack(original, native, output):
    # Preserve all other extensions, codec libraries, licenses and upstream SBOMs.
    record = io.StringIO()
    writer = csv.writer(record, lineterminator="\n")
    with zipfile.ZipFile(original) as src, zipfile.ZipFile(output, "w") as dst:
        for name in sorted(src.namelist()):
            if name.endswith("/") or name == INFO + "RECORD":
                continue
            data = src.read(name)
            if name == NATIVE:
                data = native
            elif name == INFO + "WHEEL":
                data = data.rstrip() + b"\nBuild: 1yanshi\n\n"
            dst.writestr(zipfile.ZipInfo(name), data)
            digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=")
            writer.writerow((name, "sha256=" + digest.decode(), len(data)))
        writer.writerow((INFO + "RECORD", "", ""))
        dst.writestr(zipfile.ZipInfo(INFO + "RECORD"), record.getvalue())
    check(output, WHEEL_SHA)


def verify():
    import PIL
    from PIL import Image, ImageMath, _imagingmath

    installed = metadata.distribution("Pillow")
    native = Path(_imagingmath.__file__).resolve()
    if (
        PIL.__version__ != "13.0.0"
        or installed.version != "13.0.0"
        or native != Path(installed.locate_file(NATIVE)).resolve()
        or ImageMath._imagingmath is not _imagingmath
    ):
        raise RuntimeError("unexpected Pillow runtime")
    check(native, NATIVE_SHA)  # Never exercise the boundary on an unverified binary.
    a = Image.new("I", (1, 1), -(2**31))
    b = Image.new("I", (1, 1), -1)
    for operation, expected in (
        (lambda args: args["a"] / args["b"], -(2**31)),
        (lambda args: args["a"] % args["b"], 0),
    ):
        result = ImageMath.lambda_eval(operation, a=a, b=b)
        if result.mode != "I" or result.getpixel((0, 0)) != expected:
            raise RuntimeError("Pillow ImageMath backport regression")
    for codec in ("PNG", "JPEG", "WEBP"):
        buffer = io.BytesIO()
        Image.new("RGB", (32, 32), "red").save(buffer, codec)
        with Image.open(buffer) as image:
            image.load()
            if image.format != codec or image.size != (32, 32) or image.getpixel((0, 0))[0] < 240:
                raise RuntimeError(f"{codec} round trip failed")
    print("Pillow 13.0.0 native verified", native.name, NATIVE_SHA)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["build", "verify", "install"])
    parser.add_argument("--offline", type=Path, help="directory containing the four pinned inputs")
    parser.add_argument("--out", type=Path, default=Path.cwd())
    args = parser.parse_args()
    if (
        sys.platform != "linux"
        or platform.machine() != "x86_64"
        or sys.implementation.cache_tag != "cpython-312"
    ):
        parser.error("backport requires Linux amd64 CPython 3.12")
    if args.action == "verify":
        verify()
        return
    wheel = args.out / BUILD
    if args.action == "build":
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            inputs(root, args.offline)
            repack(root / UPSTREAM, compile_math(root), root / BUILD)
            args.out.mkdir(parents=True, exist_ok=True)
            wheel.write_bytes((root / BUILD).read_bytes())
            print(BUILD, WHEEL_SHA)
        return
    check(wheel, WHEEL_SHA)
    subprocess.run(
        [
            sys.executable,
            "-m",
            "pip",
            "install",
            "--no-index",
            "--no-deps",
            "--force-reinstall",
            str(wheel),
        ],
        check=True,
    )
    subprocess.run([sys.executable, "-I", str(Path(__file__).resolve()), "verify"], check=True)


if __name__ == "__main__":
    main()
