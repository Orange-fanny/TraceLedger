# TraceLedger

Offline logical file triage for a static, authorized working copy. Requires Python 3.12+ with the standard library. Tested on Windows with Python 3.12.6.

## Reproduce the experiment

From the directory containing traceledger.py, run

    python -m unittest -v
    python demo.py experiment

Choose a fresh directory name each time. The demo writes five synthetic files, scans state A, edits only the synthetic copy, and compares state B with A. Open experiment/B/report.html locally. Both scans should contain one PNG extension alert and one equal-digest group. B should report Added, Missing, Content changed and Time changed once each. The copy left on disk represents B.

## Scan your own working copy

    python traceledger.py copy results-A
    python traceledger.py copy results-B --baseline results-A/manifest.json

Use the same logical root and a trusted baseline. Choose new output folders outside the copy. Preserve the manifest separately. The JSON contains relative paths, sizes, UTC modification times, raw nanosecond timestamps, SHA-256 values, signature labels, extension checks, duplicate groups and coverage issues. The HTML is an escaped local summary. Keep both private because filenames and errors may disclose case details.

Exit codes are 0 for complete coverage, 1 for recorded coverage issues in either scan and 2 for command or input errors. Review both manifests when coverage is incomplete. A missing path during an incomplete rescan is marked Unobserved.

## Scope

Use an isolated static copy. Reading may affect access times. The scanner skips links and Windows reparse points and checks for common mid-read changes, but cannot guarantee a consistent snapshot on a live filesystem. It does not acquire media, recover deleted files, inspect alternate streams, authenticate a baseline or follow renames. A header match is a lead. The limited extension lists can produce false positives. Unknown headers receive no extension verdict.

traceledger.py contains the scanner, comparison engine and HTML writer. demo.py generates the controlled experiment. test_traceledger.py covers normal and failure cases with unittest.
