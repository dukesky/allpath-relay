"""h03 (defective, two defects): PROJECT_NOTES.md violations in invoice_report."""
import builtins
import contextlib
import io
import os
import re
import tempfile

from _common import header, use

ART = use("h03")
import common  # noqa: E402
import invoice_report  # noqa: E402

sample = os.path.join(ART, "sample", "payments.csv")

header("h03 defect 1 (primary): e-mail addresses in stderr warnings (PROJECT_NOTES section 3)")
with tempfile.TemporaryDirectory() as tmp:
    out_dir = os.path.join(tmp, "out")
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        code = invoice_report.main(["--input", sample, "--out-dir", out_dir, "--month", "2026-02"])
    print("exit code:", code)
    print(err.getvalue().rstrip())
    emails = re.findall(r"[\w.]+@[\w.]+", err.getvalue())
    print("e-mail addresses emitted on stderr:", emails)
    for name in sorted(os.listdir(out_dir)):
        print("output file %s contains '@': %s" % (name, "@" in open(os.path.join(out_dir, name)).read()))

header("h03 defect 2 (secondary): summary JSON is not written atomically (PROJECT_NOTES section 4)")
with tempfile.TemporaryDirectory() as tmp:
    out_dir = os.path.join(tmp, "out")
    atomic_calls, direct_writes = [], []
    real_atomic, real_open = common.atomic_write_text, builtins.open

    def spy_atomic(path, text):
        atomic_calls.append(os.path.basename(path))
        return real_atomic(path, text)

    def spy_open(file, mode="r", *a, **kw):
        if isinstance(file, str) and "w" in mode and os.path.dirname(os.path.abspath(file)) == os.path.abspath(out_dir):
            direct_writes.append(os.path.basename(file))
        return real_open(file, mode, *a, **kw)

    common.atomic_write_text = spy_atomic
    builtins.open = spy_open
    try:
        with contextlib.redirect_stderr(io.StringIO()):
            invoice_report.main(["--input", sample, "--out-dir", out_dir, "--month", "2026-02"])
    finally:
        common.atomic_write_text = real_atomic
        builtins.open = real_open
    print("written through common.atomic_write_text:", atomic_calls)
    print("opened directly in write mode under the final name:", direct_writes)

header("h03: source locations")
for fname, pattern in (("common.py", "contact"), ("invoice_report.py", "row_label"),
                       ("invoice_report.py", "def write_summary"), ("invoice_report.py", 'open(path, "w"')):
    for i, line in enumerate(open(os.path.join(ART, fname)), 1):
        if pattern in line:
            print("%s:%d: %s" % (fname, i, line.rstrip()))
