import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from demo import demo, PIXEL
from traceledger import run, scan, render


class Checks(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.root = self.base / "source"
        self.root.mkdir()

    def test_ground_truth(self):
        a, b = demo(self.base / "demo")
        self.assertEqual(a["issues"] + b["issues"], [])
        self.assertEqual(a["duplicates"], [["photo.png", "archive/note.txt"]])
        self.assertEqual([r["path"] for r in a["files"] if r["mismatch"]], ["archive/note.txt"])
        self.assertEqual(dict(b["changes"]), {"draft.txt":"Missing", "empty.bin":"Time changed",
                        "ledger.txt":"Content changed", "new.txt":"Added"})

    def test_chunk_boundary(self):
        data = b"x" * 1048576 + b"end"
        (self.root / "large").write_bytes(data)
        self.assertEqual(scan(self.root)["files"][0]["sha256"], hashlib.sha256(data).hexdigest())

    def test_unknown(self):
        (self.root / "fake.png").write_bytes(b"abc")
        self.assertIsNone(scan(self.root)["files"][0]["mismatch"])

    def test_case(self):
        (self.root / "IMAGE.PNG").write_bytes(PIXEL)
        self.assertIs(scan(self.root)["files"][0]["mismatch"], False)

    def test_output_guard(self):
        with self.assertRaises(ValueError):
            run(self.root, self.root / "nested")
        with self.assertRaises(ValueError):
            run(self.root, self.base)

    def test_incomplete(self):
        (self.root / "x").touch()
        run(self.root, self.base / "A")
        with patch("traceledger.inspect_file", side_effect=PermissionError("denied")):
            m = run(self.root, self.base / "B", self.base / "A/manifest.json")
        self.assertEqual(m["changes"], [["x", "Unobserved"]])
        self.assertEqual(len(m["issues"]), 1)

    def test_escape(self):
        m = scan(self.root)
        m["issues"].append(["<script>", "A&B"])
        self.assertIn("&lt;script&gt;", render(m))
        self.assertIn("A&amp;B", render(m))

    def test_skip_link(self):
        (self.root / "linked").touch()
        with patch("traceledger.linked", return_value=True):
            m = scan(self.root)
        self.assertEqual(m["issues"], [["linked", "link skipped"]])
        self.assertFalse(m["files"])
