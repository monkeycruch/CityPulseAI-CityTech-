"""Focused coverage of the checkpoint guard's synthetic screenshot exception."""

import argparse
from hashlib import sha256
import importlib.util
from pathlib import Path
import struct
import unittest
from unittest.mock import patch
import zlib


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "checkpoint_guard", ROOT / ".agents/skills/citypulse-checkpoint/scripts/checkpoint.py"
)
guard = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(guard)

PATH = "docs/images/synthetic-mobile.png"
SIGNATURE = b"\x89PNG\r\n\x1a\n"


def chunk(kind, payload):
    body = kind + payload
    return struct.pack(">I", len(payload)) + body + struct.pack(">I", zlib.crc32(body))


def png(compressed, *, metadata=b""):
    header = struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)
    return (SIGNATURE + chunk(b"IHDR", header) + metadata
            + chunk(b"IDAT", compressed) + chunk(b"IEND", b""))


class CheckpointPNGTests(unittest.TestCase):
    def assert_rejected_after_hash_check(self, data, error):
        # Pin the fixture temporarily to exercise the format checks after identity verification.
        with patch.dict(guard.APPROVED_PNGS, {PATH: (sha256(data).hexdigest(), len(data), 1, 1)}):
            with self.assertRaisesRegex(ValueError, error):
                guard.inspect_blob(PATH, data)

    def test_approved_screenshots(self):
        for name in guard.APPROVED_PNGS:
            with self.subTest(path=name):
                guard.inspect_blob(name, (ROOT / name).read_bytes())

    def test_same_size_alteration(self):
        data = (ROOT / PATH).read_bytes()
        altered = data[:-1] + bytes([data[-1] ^ 1])
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            guard.inspect_blob(PATH, altered)

    def test_unauthorized_paths_and_binary(self):
        data = (ROOT / PATH).read_bytes()
        for name in ("docs/images/other.png", PATH.upper(), "docs/other.dat"):
            with self.subTest(path=name), self.assertRaisesRegex(ValueError, "Binary content"):
                guard.inspect_blob(name, data)

    def test_invalid_signature(self):
        self.assert_rejected_after_hash_check(b"X" + png(zlib.compress(bytes(4)))[1:], "signature")

    def test_invalid_crc(self):
        data = png(zlib.compress(bytes(4)))
        self.assert_rejected_after_hash_check(data[:-1] + bytes([data[-1] ^ 1]), "CRC")

    def test_invalid_chunk_boundary(self):
        data = png(zlib.compress(bytes(4)))
        self.assert_rejected_after_hash_check(data[:8] + b"\xff" * 4 + data[12:], "boundary")

    def test_embedded_metadata(self):
        for kind in (b"tEXt", b"eXIf"):
            with self.subTest(kind=kind):
                data = png(zlib.compress(bytes(4)), metadata=chunk(kind, b"tag\0value"))
                self.assert_rejected_after_hash_check(data, "metadata")

    def test_trailing_bytes(self):
        self.assert_rejected_after_hash_check(png(zlib.compress(bytes(4))) + b"extra", "trailing bytes")

    def test_malformed_or_unbounded_pixel_stream(self):
        valid = zlib.compress(bytes(4))
        for compressed in (b"malformed", valid[:-1], valid + valid, zlib.compress(bytes(10000)),
                           zlib.compress(b"\x05\0\0\0")):
            with self.subTest(prefix=compressed[:8]):
                self.assert_rejected_after_hash_check(png(compressed), "pixel")

    def test_staged_validation_reads_git_blob(self):
        parent = "a" * 40
        staged_name = PATH.encode()
        responses = {
            ("branch", "--show-current"): guard.BRANCH.encode(),
            ("rev-parse", "HEAD"): parent.encode(),
            ("diff", "--cached", "--no-renames", "--name-only", "-z", parent): staged_name + b"\0",
            ("diff", "--name-only"): b"",
            ("ls-files", "--others", "--exclude-standard"): b"",
            ("diff", "--cached", "--check", parent): b"",
            ("ls-files", "--stage", "-z", "--", PATH): b"100644 mock 0\t" + staged_name + b"\0",
            ("show", ":" + PATH): b"Altered staged blob",
        }
        args = argparse.Namespace(mode="staged", parent=parent, files=[PATH], fingerprint=None)
        with patch.object(guard, "git", side_effect=lambda *args: responses[args]) as git:
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                guard.verify(args)
            git.assert_called_with("show", ":" + PATH)
