"""TraceLedger: offline triage of a static logical evidence copy."""
import argparse
import hashlib
import html
import json
import os
import stat
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

SIGNATURES = [
    (b"\x89PNG\r\n\x1a\n", "PNG", {".png"}),
    (b"\xff\xd8\xff", "JPEG", {".jpg", ".jpeg"}),
    (b"%PDF-", "PDF", {".pdf"}),
    (b"GIF87a", "GIF", {".gif"}),
    (b"GIF89a", "GIF", {".gif"}),
    (b"SQLite format 3\x00", "SQLite", {".sqlite", ".sqlite3", ".db"}),
    (b"PK\x03\x04", "ZIP family", {".zip", ".docx", ".xlsx", ".pptx", ".jar", ".apk", ".odt", ".ods", ".epub"}),
]


def utc(t):
    return datetime.fromtimestamp(t, timezone.utc).isoformat(timespec="microseconds")


def linked(p):
    return p.is_symlink() or p.is_junction() or bool(
        getattr(p.lstat(), "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def inspect_file(p, name):
    digest = hashlib.sha256()
    size, head = 0, b""
    with p.open("rb") as f:
        before = os.fstat(f.fileno())
        while block := f.read(1024 * 1024):
            if not size:
                head = block[:16]
            size += len(block)
            digest.update(block)
        after = os.fstat(f.fileno())
    if (before.st_mtime_ns != after.st_mtime_ns or
            size != before.st_size or size != after.st_size or
            not os.path.samestat(after, p.stat())):
        raise OSError("file changed during read")
    kind, mismatch = "Unknown", None
    for prefix, label, extensions in SIGNATURES:
        if head.startswith(prefix):
            kind, mismatch = label, p.suffix.lower() not in extensions
            break
    return dict(path=name, size=size, modified=utc(after.st_mtime),
                mtime_ns=after.st_mtime_ns, sha256=digest.hexdigest(),
                signature=kind, mismatch=mismatch)


def scan(root):
    files, issues = [], []

    def visit(folder):
        try:
            entries = sorted(folder.iterdir())
        except OSError as exc:
            issues.append([folder.relative_to(root).as_posix(), str(exc)])
            return
        for p in entries:
            name = p.relative_to(root).as_posix()
            try:
                if linked(p):
                    issues.append([name, "link skipped"])
                elif p.is_dir():
                    visit(p)
                elif stat.S_ISREG(p.lstat().st_mode):
                    files.append(inspect_file(p, name))
                else:
                    issues.append([name, "special file skipped"])
            except (OSError, OverflowError, ValueError) as exc:
                issues.append([name, str(exc)])
    visit(root)
    files.sort(key=lambda r: (r["mtime_ns"], r["path"]))
    groups = defaultdict(list)
    for row in files:
        groups[row["sha256"]].append(row["path"])
    return dict(schema=1, completed=utc(datetime.now().timestamp()), files=files,
                duplicates=[v for v in groups.values() if len(v) > 1], issues=issues)


def compare(old, new):
    if old["schema"] != 1:
        raise ValueError("Unsupported manifest version")
    a, b = ({r["path"]: r for r in m["files"]} for m in (old, new))
    changes = []
    for name in sorted(a.keys() | b.keys()):
        if name not in a:
            label = "Added"
        elif name not in b:
            label = "Unobserved" if new["issues"] else "Missing"
        elif a[name]["sha256"] != b[name]["sha256"]:
            label = "Content changed"
        elif a[name]["mtime_ns"] != b[name]["mtime_ns"]:
            label = "Time changed"
        else:
            continue
        changes.append([name, label])
    return changes


def table(headers, rows):
    def line(tag, values):
        return "<tr>" + "".join(f"<{tag}>{html.escape(str(v))}</{tag}>" for v in values) + "</tr>"
    return ("<table>" + line("th", headers) + "".join(line("td", r) for r in rows)
            + "</table>") if rows else "<p>None</p>"


def render(m):
    rows = m["files"]
    flags = sum(r["mismatch"] is True for r in rows)
    page = """<!doctype html><meta charset=utf-8><title>TraceLedger</title>
    <style>body{margin:4%;font:16px/1.5 system-ui;color:#183348}h2{color:#07695f}
    table{border-collapse:collapse;width:100%;font-size:14px}th,td{padding:9px;text-align:left;
    overflow-wrap:anywhere;border-bottom:1px solid #cedadc}th{background:#e0f2ef}
    td:last-child{max-width:26em;font-family:monospace}td{white-space:pre-wrap}</style>
    <h1>TraceLedger / File triage</h1>"""
    page += f'{m["completed"]} · {len(rows)} files · {flags} extension alerts · {len(m["issues"])} issues'
    page += "<h2>Coverage issues</h2>" + table(["Path", "Reason"], m["issues"])
    if "changes" in m:
        page += "<h2>Changes since baseline</h2>"
        if m["baseline_issues"] or m["issues"]:
            page += "<strong>Incomplete coverage. Treat path differences as provisional.</strong>"
        page += table(["Path", "Observation"], m["changes"])
    page += "<h2>Equal SHA-256 groups</h2>" + table(["Paths"], [["\n".join(g)] for g in m["duplicates"]])
    page += "<h2>Modification timeline (UTC)</h2><p>Unknown means no rule matched. Check flagged extensions manually.</p>"
    page += table(["Modified", "Relative path", "Bytes", "Header", "Extension", "SHA-256"],
                  [[r["modified"], r["path"], r["size"], r["signature"],
                    {True:"CHECK", False:"Consistent", None:"Unrated"}[r["mismatch"]], r["sha256"]] for r in rows])
    return page


def run(source, output, baseline=None):
    if linked(source) or not source.is_dir():
        raise ValueError("Select a real directory")
    root, out = source.resolve(), output.resolve()
    if out.is_relative_to(root):
        raise ValueError("Output must be outside the evidence directory")
    if out.exists():
        raise ValueError("Choose a new output directory")
    old = json.loads(baseline.read_text(encoding="utf8")) if baseline else None
    result = scan(root)
    if baseline:
        result["changes"] = compare(old, result)
        result["baseline_issues"] = old["issues"]
        result["baseline_completed"] = old["completed"]
    out.mkdir(parents=True)
    (out / "manifest.json").write_text(json.dumps(result, indent=2), encoding="utf8")
    (out / "report.html").write_text(render(result), encoding="utf8", errors="replace")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--baseline", type=Path)
    args = parser.parse_args()
    try:
        result = run(args.source, args.output, args.baseline)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error(str(error))
    print(len(result["files"]), "files;", len(result["issues"]), "issues;", args.output / "report.html")
    raise SystemExit(1 if result["issues"] or result.get("baseline_issues") else 0)
