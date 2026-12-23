"""Generate two controlled states in a new directory."""
import base64
import os
import sys
from pathlib import Path
from traceledger import run

PIXEL = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=")


def demo(dest):
    dest.mkdir()
    root = dest / "copy"
    root.mkdir()
    def put(name, data, minute):
        p = root / name
        p.parent.mkdir(exist_ok=True)
        p.write_bytes(data)
        t = 1796112000 + 60 * minute
        os.utime(p, (t, t))
    put("photo.png", PIXEL, 0)
    put("archive/note.txt", PIXEL, 1)
    put("ledger.txt", b"total=100\n", 2)
    put("empty.bin", b"", 3)
    put("draft.txt", b"draft", 4)
    a = run(root, dest / "A")
    put("ledger.txt", b"total=900\n", 2)
    put("empty.bin", b"", 5)
    (root / "draft.txt").unlink()
    put("new.txt", b"review", 6)
    b = run(root, dest / "B", dest / "A/manifest.json")
    return a, b


if __name__ == "__main__":
    first, second = demo(Path(sys.argv[1]))
    print(second["changes"])
