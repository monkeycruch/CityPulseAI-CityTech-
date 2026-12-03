"""Read-only local Git guards for the CityPulse feature branch."""
import argparse
import hashlib
from pathlib import Path, PurePosixPath
import re
import struct
import subprocess
import zlib

ROOT = Path(__file__).resolve().parents[4]
BRANCH = "feature/data-pipeline-v2"
ORIGIN = "https://github.com/monkeycruch/CityPulseAI-CityTech-.git"
DIFF = ("--no-ext-diff", "--no-textconv", "--binary")
PRIVATE = re.compile(
    r"-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----|"
    r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b|"
    r"\b(?:github_pat_|gh[pousr]_|sk-(?:proj-)?|sb_secret_|xox[baprs]-)[A-Za-z0-9_-]{16,}|"
    r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+|"
    r"(?i:https?://[^/\s<>:@]+:[^/\s<>]+@)|"
    r"""\b(?i:(?:api[_-]?key|access[_-]?token|password|secret[_-]?key)\s*[:=]\s*['"][^'"\s]{8,}['"])"""
)
MACHINE = re.compile(r"(?i)\b[a-z]:[\\/]|/(?:Users|home)/[^ /]+")
EXCLUDED = {".venv", "__pycache__", "node_modules", ".pytest_cache", ".mypy_cache", "output"}
APPROVED_PNGS = {
    "docs/images/synthetic-exclusion.png": (
        "abf446012df1f69a265182948b2d8cf26f536f39918d3dc7fe22f685a4bd0f98",
        80442, 1440, 1000,
    ),
    "docs/images/synthetic-mobile.png": (
        "6a1d02869717064e4502a878c77fe1fc3e9f45558ee4f9cc9a098a81474cc39b",
        57467, 390, 1090,
    ),
    "docs/images/synthetic-overview.png": (
        "30cd871c8d98afd2e96cc1d6fd9a8ed75f1ec3bc0aa39199a311c605fc219a72",
        101645, 1440, 956,
    ),
}


def git(*args):
    result = subprocess.run(["git", "--no-optional-locks", *args], cwd=ROOT, capture_output=True)
    if result.returncode:
        # Git diagnostics can contain a remote URL or source text.
        raise ValueError(f"Local git {args[0]} check failed (exit {result.returncode})")
    return result.stdout


def revision(name):
    return git("rev-parse", name).decode("ascii").strip()


def patch_id(*refs):
    patch = git("diff", *DIFF, *refs)
    if not patch:
        raise ValueError("Empty checkpoint patch")
    return hashlib.sha256(patch).hexdigest()


def inspect_png(path, data):
    digest, size, width, height = APPROVED_PNGS[path]
    if len(data) != size or hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"PNG size or SHA-256 differs from the approved screenshot: {path}")
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError(f"Invalid PNG signature: {path}")

    offset = 8
    compressed = bytearray()
    while True:
        if len(data) - offset < 12:
            raise ValueError(f"Truncated PNG chunk: {path}")
        length, kind = struct.unpack_from(">I4s", data, offset)
        start = offset + 8
        end = start + length
        if end + 4 > len(data):
            raise ValueError(f"Invalid PNG chunk boundary: {path}")
        (crc,) = struct.unpack_from(">I", data, end)
        if zlib.crc32(data[offset + 4:end]) != crc:
            raise ValueError(f"Invalid PNG chunk CRC: {path}")

        payload = data[start:end]
        if offset == 8:
            expected_header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
            if kind != b"IHDR" or payload != expected_header:
                raise ValueError(f"Invalid PNG RGB header or dimensions: {path}")
        elif kind == b"IDAT":
            compressed.extend(payload)
        elif kind == b"IEND":
            if length or end + 4 != len(data):
                raise ValueError(f"Invalid PNG end or trailing bytes: {path}")
            break
        else:
            raise ValueError(f"Unexpected PNG chunk or metadata: {path}")
        offset = end + 4

    # Each non-interlaced RGB row has one filter byte followed by three bytes per pixel.
    stride = 1 + 3 * width
    expected_size = height * stride
    decoder = zlib.decompressobj()
    try:
        pixels = decoder.decompress(compressed, expected_size + 1)
    except zlib.error as exc:
        raise ValueError(f"Invalid PNG compressed pixel data: {path}") from exc
    if (len(pixels) != expected_size or not decoder.eof or decoder.unused_data
            or decoder.unconsumed_tail or any(value > 4 for value in pixels[::stride])):
        raise ValueError(f"Invalid PNG pixel size, stream or row filter: {path}")


def inspect_blob(path, data):
    parts = PurePosixPath(path.lower()).parts
    if (EXCLUDED.intersection(parts) or parts[-1].endswith((".log", ".pyc")) or
            (parts[-1].startswith(".env") and parts[-1] != ".env.example")):
        raise ValueError(f"Generated or sensitive path: {path}")
    if path in APPROVED_PNGS:
        inspect_png(path, data)
        return
    if b"\0" in data:
        raise ValueError(f"Binary content: {path}")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise ValueError(f"Non-UTF-8 staged blob: {path}") from None
    if PRIVATE.search(text) or MACHINE.search(text):
        raise ValueError(f"Review a credential or local path pattern in {path}; matched value withheld")


def verify(args):
    if git("branch", "--show-current").decode().strip() != BRANCH:
        raise ValueError("Unexpected branch or detached HEAD")
    if not re.fullmatch("[0-9a-f]{40}", args.parent):
        raise ValueError("Use the full approved parent SHA")
    head = revision("HEAD")
    if args.mode == "committed":
        if head != args.commit or git("rev-list", "--parents", "-1", "HEAD").decode().split() != [head, args.parent]:
            raise ValueError("Unexpected checkpoint SHA or parents")
        if git("status", "--porcelain=v1", "--untracked-files=all"):
            raise ValueError("Working tree or index is not clean")
        if git("remote", "get-url", "--push", "--all", "origin").decode().splitlines() != [ORIGIN]:
            raise ValueError("Unexpected origin push destination")
        digest = patch_id(args.parent, head)
    else:
        if head != args.parent:
            raise ValueError("HEAD differs from the approved parent")
        if args.mode == "head":
            print(f"{BRANCH} at approved parent {head}")
            return
        names = git("diff", "--cached", "--no-renames", "--name-only", "-z", head).decode().split("\0")[:-1]
        expected = [p.replace("\\", "/") for p in args.files]
        if not names or sorted(names) != sorted(expected):
            raise ValueError("Staged paths differ from the explicit checkpoint list")
        if git("diff", "--name-only") or git("ls-files", "--others", "--exclude-standard"):
            raise ValueError("Additional working-tree changes require review")
        git("diff", "--cached", "--check", head)
        for name in names:
            entry = git("ls-files", "--stage", "-z", "--", name)
            if entry:  # A reviewed deletion has no resulting blob.
                if not entry.startswith((b"100644 ", b"100755 ")):
                    raise ValueError(f"Unexpected index file mode: {name}")
                inspect_blob(name, git("show", ":" + name))
        digest = patch_id("--cached", head)
    if args.fingerprint is not None and digest != args.fingerprint:
        raise ValueError("Patch fingerprint differs from the reviewed SHA-256")
    print(f"{args.mode} SHA-256 {digest}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    for mode in ("head", "staged", "committed"):
        cmd = modes.add_parser(mode)
        cmd.add_argument("--parent", required=True)
        if mode == "staged":
            cmd.add_argument("--files", nargs="+", required=True)
        if mode == "committed":
            cmd.add_argument("--commit", required=True)
        if mode != "head":
            cmd.add_argument("--fingerprint", required=mode == "committed")
    try:
        verify(parser.parse_args())
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Checkpoint check failed: {exc}\n")


if __name__ == "__main__":
    main()
