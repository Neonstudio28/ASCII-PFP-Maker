#!/usr/bin/env python3
"""Verifier #3: CLI contract / exit codes / IO / robustness / performance / README."""
from __future__ import annotations

import importlib.util
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path("/Users/harshit/image-to-ascii")
SCRIPT = ROOT / "img2ascii.py"
WORK = Path(__file__).resolve().parent
FIX = WORK / "fixtures"
OUT = WORK / "out"
SANDBOX = WORK / "readme_sandbox"

PY = sys.executable

RESULTS: list[tuple[str, str, str, str]] = []
LOG: list[str] = []


def check(cid: str, desc: str, ok: bool, detail: str = "") -> None:
    RESULTS.append((cid, desc, "PASS" if ok else "FAIL", detail))
    if not ok:
        print(f"FAIL {cid}: {desc} :: {detail}")


def run(args, cwd=None, timeout=180, stdout=None, env=None):
    e = dict(os.environ)
    e["COLUMNS"] = "80"
    e.pop("PYTHONWARNINGS", None)
    cmd = [PY, str(SCRIPT)] + [str(a) for a in args]
    LOG.append("$ " + " ".join(shlex.quote(x) for x in cmd))
    return subprocess.run(
        cmd,
        cwd=str(cwd or WORK),
        capture_output=True,
        timeout=timeout,
        env=e,
        stdout=stdout,
    )


def clean_err(stderr: bytes) -> bool:
    s = stderr.decode("utf-8", "replace")
    return "Traceback" not in s and s.count("\n") <= 1


def one_line(stderr: bytes) -> bool:
    return stderr.endswith(b"\n") and stderr.count(b"\n") == 1


USAGE_CONTRACT = """usage: img2ascii.py [-h] [-o OUT] [-w WIDTH] [--aspect ASPECT] [--invert]
                    [--charset {classic,simple,blocks}] [--ramp RAMP]
                    [--gamma GAMMA] [--bg {black,white}] [--color]
                    input"""


def main() -> int:
    for d in (OUT, SANDBOX):
        if d.exists():
            shutil.rmtree(d)
    OUT.mkdir(parents=True)
    SANDBOX.mkdir(parents=True)

    photo = FIX / "photo.jpg"
    big = FIX / "big.jpg"
    square = FIX / "square.jpg"

    # ---------------------------------------------------------------- 1. help
    r = run(["--help"])
    help_text = r.stdout.decode()
    check("H1", "--help exit 0", r.returncode == 0, f"rc={r.returncode}")
    check("H2", "--help stderr empty", r.stderr == b"", repr(r.stderr[:200]))
    usage_actual = help_text.split("\n\n")[0]
    check(
        "H3",
        "usage line matches contract exactly",
        usage_actual == USAGE_CONTRACT,
        "actual:\n" + usage_actual + "\nexpected:\n" + USAGE_CONTRACT,
    )
    opts = [
        "-h",
        "--help",
        "-o",
        "--output",
        "-w",
        "--width",
        "--aspect",
        "--invert",
        "--charset",
        "--ramp",
        "--gamma",
        "--bg",
        "--color",
    ]
    missing = [o for o in opts if o not in help_text]
    check("H4", "help lists every option", not missing, f"missing={missing}")
    help_norm = " ".join(help_text.split())
    check(
        "H5",
        "help shows defaults 80/0.5/classic/1.0/white",
        all(
            s in help_norm
            for s in [
                "(default: 80)",
                "(default: 0.5)",
                "(default: classic)",
                "(default: 1.0)",
                "(default: white)",
            ]
        ),
        help_norm,
    )

    # --------------------------------------------------- 2. usage errors (rc 2)
    usage_cases = [
        ("U1", []),
        ("U2", ["--bogus", "photo.jpg"]),
        ("U3", ["-w", "0", "photo.jpg"]),
        ("U4", ["-w", "-1", "photo.jpg"]),
        ("U5", ["-w", "abc", "photo.jpg"]),
        ("U6", ["--aspect", "0", "photo.jpg"]),
        ("U7", ["--gamma", "0", "photo.jpg"]),
        ("U8", ["--gamma", "nan", "photo.jpg"]),
        ("U9", ["--ramp", "x", "photo.jpg"]),
        ("U10", ["--charset", "nope", "photo.jpg"]),
    ]
    for cid, args in usage_cases:
        rr = run(args)
        s = rr.stderr.decode("utf-8", "replace")
        ok = (
            rr.returncode == 2
            and rr.stdout == b""
            and "usage:" in s
            and "error:" in s
            and "Traceback" not in s
        )
        check(cid, f"usage error rc=2 argparse-style: {args}", ok,
              f"rc={rr.returncode} stderr={s[:300]!r}")

    # -------------------------------------------------- 3. image errors (rc 1)
    chmod_file = FIX / "locked.png"
    shutil.copyfile(FIX / "tiny1x1.png", chmod_file)
    chmod_file.chmod(0)
    image_cases = [
        ("I1", ["does-not-exist.png"]),
        ("I2", [str(FIX)]),
        ("I3", [str(FIX / "empty.bin")]),
        ("I4", [str(FIX / "corrupt.bin")]),
        ("I5", [str(chmod_file)]),
    ]
    try:
        for cid, args in image_cases:
            rr = run(args)
            s = rr.stderr.decode("utf-8", "replace")
            ok = (
                rr.returncode == 1
                and rr.stdout == b""
                and one_line(rr.stderr)
                and s.startswith("img2ascii.py: error: ")
                and "Traceback" not in s
                and "usage:" not in s
            )
            check(cid, f"image error rc=1 one-line clean: {args}", ok,
                  f"rc={rr.returncode} stderr={s[:300]!r}")
    finally:
        chmod_file.chmod(0o644)

    # ------------------------------------------------------------- 4. -o file
    out1 = OUT / "art1.txt"
    r_o = run(["-w", "60", "-o", str(out1), str(photo)])
    r_stdout = run(["-w", "60", str(photo)])
    summary = r_o.stderr.decode()
    m = re.fullmatch(r"Wrote (\d+)x(\d+) ASCII art to (.+)\n", summary)
    check("O1", "-o stdout exactly empty", r_o.stdout == b"", repr(r_o.stdout[:100]))
    check("O2", "-o exit 0", r_o.returncode == 0, f"rc={r_o.returncode}")
    check("O3", "-o stderr exactly one summary line", m is not None, repr(summary))
    check("O4", "-o summary format WxH", m is not None and m.group(1) == "60", summary)
    check("O5", "-o summary path", m is not None and m.group(3) == str(out1), summary)
    data = out1.read_bytes() if out1.exists() else b""
    check("O6", "-o file exists", out1.exists())
    try:
        text = data.decode("utf-8")
        utf8_ok = True
    except UnicodeDecodeError:
        text, utf8_ok = "", False
    check("O7", "-o file decodes as UTF-8", utf8_ok)
    check("O8", "-o content equals stdout render", data == r_stdout.stdout,
          f"file={len(data)}B stdout={len(r_stdout.stdout)}B")
    check("O9", "-o ends with exactly one newline",
          data.endswith(b"\n") and not data.endswith(b"\n\n"), repr(data[-5:]))
    if m:
        check("O10", "-o summary rows match file line count",
              int(m.group(2)) == len(text.splitlines()), f"{m.group(2)} vs {len(text.splitlines())}")

    # -o long form
    out_long = OUT / "art_long.txt"
    r_long = run(["--output", str(out_long), "-w", "20", str(photo)])
    check("O11", "--output long form works", r_long.returncode == 0 and out_long.exists()
          and r_long.stdout == b"", f"rc={r_long.returncode}")

    # nonexistent directory
    r_bad = run(["-o", str(OUT / "nope" / "art.txt"), str(photo)])
    s = r_bad.stderr.decode("utf-8", "replace")
    check("O12", "-o nonexistent dir -> 1 clean one-line",
          r_bad.returncode == 1 and r_bad.stdout == b"" and one_line(r_bad.stderr)
          and "Traceback" not in s and s.startswith("img2ascii.py: error: "),
          f"rc={r_bad.returncode} stderr={s[:300]!r}")

    # read-only directory
    ro = OUT / "ro_dir"
    ro.mkdir()
    ro.chmod(0o555)
    try:
        r_ro = run(["-o", str(ro / "art.txt"), str(photo)])
        s = r_ro.stderr.decode("utf-8", "replace")
        check("O13", "-o read-only dir -> 1 clean one-line",
              r_ro.returncode == 1 and r_ro.stdout == b"" and one_line(r_ro.stderr)
              and "Traceback" not in s and s.startswith("img2ascii.py: error: "),
              f"rc={r_ro.returncode} stderr={s[:300]!r}")
    finally:
        ro.chmod(0o755)

    # output path is a directory
    r_dirout = run(["-o", str(OUT), str(photo)])
    s = r_dirout.stderr.decode("utf-8", "replace")
    check("O15", "-o to a directory path -> 1 clean one-line",
          r_dirout.returncode == 1 and r_dirout.stdout == b"" and one_line(r_dirout.stderr)
          and "Traceback" not in s and s.startswith("img2ascii.py: error: "),
          f"rc={r_dirout.returncode} stderr={s[:300]!r}")

    # /dev/full via -o (optional)
    if os.path.exists("/dev/full"):
        r_full = run(["-o", "/dev/full", str(photo)])
        s = r_full.stderr.decode("utf-8", "replace")
        check("O14", "-o /dev/full -> clean exit 1 (optional)",
              r_full.returncode == 1 and "Traceback" not in s and one_line(r_full.stderr),
              f"rc={r_full.returncode} stderr={s[:300]!r}")

    # -------------------------------------------------------------- 5. piping
    big_pipe_cmd = f"{shlex.quote(PY)} {shlex.quote(str(SCRIPT))} {shlex.quote(str(big))} -w 2000 | head -n 3"
    r_pipe = subprocess.run(
        ["bash", "-c", "set -o pipefail; " + big_pipe_cmd],
        cwd=str(WORK), capture_output=True, timeout=180,
    )
    s = r_pipe.stderr.decode("utf-8", "replace")
    check("P1", "pipe to head -n 3 -> rc 0, no traceback, quiet stderr",
          r_pipe.returncode == 0 and "Traceback" not in s and s == "",
          f"rc={r_pipe.returncode} stderr={s[:300]!r} stdout_lines={len(r_pipe.stdout.splitlines())}")
    check("P2", "pipe head emits exactly 3 lines", len(r_pipe.stdout.splitlines()) == 3,
          f"{len(r_pipe.stdout.splitlines())}")

    redir = OUT / "redirect.txt"
    with open(redir, "wb") as fh:
        r_red = subprocess.run([PY, str(SCRIPT), str(photo)], stdout=fh,
                               stderr=subprocess.PIPE, cwd=str(WORK))
    r_cap = run([str(photo)])
    check("P3", "stdout redirect to file equals captured stdout",
          redir.read_bytes() == r_cap.stdout and r_red.returncode == 0,
          f"rc={r_red.returncode}")

    # stdout to /dev/full (optional robustness)
    if os.path.exists("/dev/full"):
        with open("/dev/full", "wb") as fh:
            r_df = subprocess.run([PY, str(SCRIPT), str(photo)], stdout=fh,
                                  stderr=subprocess.PIPE, cwd=str(WORK))
        s = r_df.stderr.decode("utf-8", "replace")
        check("P4", "stdout /dev/full -> clean error (optional)",
              r_df.returncode == 1 and "Traceback" not in s,
              f"rc={r_df.returncode} stderr={s[:400]!r}")

    # --------------------------------------------------------- 6. edge sizes
    edge_cases = [
        ("E1", ["tiny1x1.png"]),
        ("E2", ["wide3x2.png"]),
        ("E3", ["row5000x1.png"]),
        ("E4", ["col1x5000.png"]),
        ("E5", ["tiny1x1.png", "-w", "1"]),
        ("E6", ["tiny1x1.png", "-w", "2000"]),
        ("E7", ["wide3x2.png", "--aspect", "1e-9"]),
        ("E8", ["wide3x2.png", "--aspect", "1e9"]),
        ("E9", ["bw.png", "--gamma", "1e-9"]),
        ("E10", ["bw.png", "--gamma", "1e9"]),
        ("E11", ["wide3x2.png", "--aspect", "inf"]),
        ("E12", ["bw.png", "--gamma", "inf"]),
    ]
    edge_info = {}
    for cid, args in edge_cases:
        try:
            rr = run([str(FIX / args[0])] + args[1:], timeout=180)
        except subprocess.TimeoutExpired:
            check(cid, f"edge case no hang: {args}", False, "TIMEOUT")
            continue
        s = rr.stderr.decode("utf-8", "replace")
        text = rr.stdout.decode("utf-8", "replace")
        lines = text.splitlines()
        maxlen = max((len(x) for x in lines), default=0)
        rows = len(lines)
        width = int(args[args.index("-w") + 1]) if "-w" in args else 80
        ok = (
            rr.returncode == 0
            and "Traceback" not in s
            and rows >= 1
            and rows <= 10000
            and maxlen > 0
            and maxlen <= width
        )
        edge_info[cid] = (rows, maxlen, rr.returncode)
        check(cid, f"edge case ok, rows<=10000, maxlen<=width: {args}", ok,
              f"rc={rr.returncode} rows={rows} maxlen={maxlen} width={width} stderr={s[:200]!r}")
    if "E4" in edge_info:
        check("E13", "1x5000 default hits exactly the 10000-row cap",
              edge_info["E4"][0] == 10000, f"rows={edge_info['E4'][0]}")
    if "E11" in edge_info:
        check("E14", "--aspect inf clamps to 10000 rows, exit 0",
              edge_info["E11"][0] == 10000 and edge_info["E11"][2] == 0,
              f"rows={edge_info['E11'][0]} rc={edge_info['E11'][2]}")

    # -------------------------------------------------------- 7. performance
    t0 = time.perf_counter()
    r_perf = run([str(big)], timeout=60)
    dt = time.perf_counter() - t0
    check("F1", "3000x2000 JPEG default width < 10 s",
          r_perf.returncode == 0 and dt < 10.0, f"{dt:.2f}s rc={r_perf.returncode}")
    print(f"PERF 3000x2000 default: {dt:.3f}s ({len(r_perf.stdout)} bytes)")

    t0 = time.perf_counter()
    r_col = run([str(square), "--color"], timeout=60)
    dt_col = time.perf_counter() - t0
    check("F2", "1000x1000 --color < 20 s",
          r_col.returncode == 0 and dt_col < 20.0, f"{dt_col:.2f}s rc={r_col.returncode}")
    print(f"PERF 1000x1000 --color: {dt_col:.3f}s ({len(r_col.stdout)} bytes)")
    check("F3", "--color emits 24-bit ANSI sequences",
          b"\x1b[38;2;" in r_col.stdout and b"\x1b[0m" in r_col.stdout,
          "no ANSI found")

    # -------------------------------------------------------- 8. determinism
    d1 = run(["-w", "100", str(photo)])
    d2 = run(["-w", "100", str(photo)])
    check("D1", "stdout deterministic across runs", d1.stdout == d2.stdout)
    da, db = OUT / "det_a.txt", OUT / "det_b.txt"
    run(["-w", "100", "-o", str(da), str(photo)])
    run(["-w", "100", "-o", str(db), str(photo)])
    check("D2", "-o file deterministic across runs",
          da.read_bytes() == db.read_bytes() if da.exists() and db.exists() else False)

    # ------------------------------------------------------ 10. output sanity
    sanity = out1.read_bytes()
    st = sanity.decode("utf-8")
    lines = st.splitlines()
    check("S1", "no CRLF / CR in output", b"\r" not in sanity)
    check("S2", "no trailing spaces on any line",
          all(not ln.endswith(" ") for ln in lines), "found trailing space")
    check("S3", "every line <= width (60)",
          all(len(ln) <= 60 for ln in lines),
          f"max={max((len(x) for x in lines), default=0)}")
    check("S4", "exactly one trailing newline",
          sanity.endswith(b"\n") and not sanity.endswith(b"\n\n"))
    check("S5", "non-empty output", len(lines) >= 1 and max(len(x) for x in lines) > 0)

    # -------------------------------------------------- 9. README commands
    shutil.copyfile(SCRIPT, SANDBOX / "img2ascii.py")
    shutil.copyfile(photo, SANDBOX / "photo.jpg")
    shutil.copyfile(FIX / "logo.png", SANDBOX / "logo.png")
    readme_cmds = [
        ("R1", ["photo.jpg"], True, b""),
        ("R2", ["photo.jpg", "-w", "120", "-o", "art.txt"], False, b""),
        ("R3", ["photo.jpg", "--invert"], True, b""),
        ("R4", ["photo.jpg", "--ramp", "@#%*+=-:. "], True, b""),
        ("R5", ["photo.jpg", "--color"], True, b""),
        ("R6", ["logo.png", "--bg", "black"], True, b""),
    ]
    for cid, args, want_stdout, _ in readme_cmds:
        rr = subprocess.run(
            [PY, "img2ascii.py"] + args, cwd=str(SANDBOX),
            capture_output=True, timeout=120,
        )
        s = rr.stderr.decode("utf-8", "replace")
        ok = rr.returncode == 0 and (len(rr.stdout) > 0) == want_stdout and "Traceback" not in s
        if not want_stdout:
            ok = ok and s.count("\n") == 1 and s.startswith("Wrote ")
        else:
            ok = ok and rr.stderr == b""
        check(cid, f"README command works: img2ascii.py {' '.join(args)}", ok,
              f"rc={rr.returncode} stderr={s[:300]!r} stdout={len(rr.stdout)}B")
    check("R7", "README -o example created art.txt", (SANDBOX / "art.txt").exists())
    if (SANDBOX / "art.txt").exists():
        art = (SANDBOX / "art.txt").read_bytes()
        check("R8", "README art.txt is 120-wide UTF-8",
              len(art) > 0 and max(len(x) for x in art.decode("utf-8").splitlines()) <= 120)

    # README options table vs --help
    table = {
        "-o, --output OUT": ["--output", "OUT"],
        "-w, --width WIDTH": ["--width", "WIDTH"],
        "--aspect ASPECT": ["--aspect", "ASPECT"],
        "--invert": ["--invert"],
        "--charset {classic,simple,blocks}": ["--charset", "{classic,simple,blocks}"],
        "--ramp RAMP": ["--ramp", "RAMP"],
        "--gamma GAMMA": ["--gamma", "GAMMA"],
        "--bg {black,white}": ["--bg", "{black,white}"],
        "--color": ["--color"],
        "-h, --help": ["-h", "--help"],
    }
    bad = {k: v for k, v in table.items() if not all(tok in help_text for tok in v)}
    check("R9", "README options table matches --help", not bad, f"missing={bad}")
    check("R10", "README defaults table matches help",
          all(s in help_norm for s in ["(default: 80)", "(default: 0.5)",
                                       "(default: classic)", "(default: 1.0)",
                                       "(default: white)"]))

    # README ramp length claims
    spec = importlib.util.spec_from_file_location("img2ascii_under_test", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    check("R11", "README says classic ramp is 70 chars",
          len(mod.CHARSETS["classic"]) == 70, f"len={len(mod.CHARSETS['classic'])}")
    check("R12", "README says simple ramp is 10 chars",
          len(mod.CHARSETS["simple"]) == 10, f"len={len(mod.CHARSETS['simple'])}")
    check("R13", "README ramp text equals code classic ramp",
          mod.CHARSETS["classic"] == "$@B%8&WM#*oahkbdpqwmZO0QLCJUYXzcvunxrjft/\\|()1{}[]?-_+~<>i!lI;:,\"^`'. ",
          repr(mod.CHARSETS["classic"]))
    # README rows formula
    rr = run([str(FIX / "photo.jpg"), "-w", "40"])
    expect_rows = max(1, round(480 * (40 / 640) * 0.5))
    check("R14", "README rows formula matches actual line count",
          len(rr.stdout.splitlines()) == expect_rows,
          f"expected={expect_rows} actual={len(rr.stdout.splitlines())}")

    # README claims no deps beyond Pillow
    src = SCRIPT.read_text()
    imports = re.findall(r"^(?:import|from)\s+([A-Za-z_][\w.]*)", src, re.M)
    non_std = [m for m in imports if m.split(".")[0] not in
               {"argparse", "math", "os", "sys", "warnings", "typing", "PIL", "__future__"}]
    check("R15", "no dependency beyond Pillow (static import scan)", not non_std,
          f"unexpected imports={non_std}")

    # README claims Python 3.10+ (grammar-level smoke test only)
    import ast
    try:
        ast.parse(src, feature_version=(3, 10))
        py310_ok = True
    except SyntaxError as exc:
        py310_ok = False
        py310_detail = str(exc)
    check("R17", "source parses with Python 3.10 grammar (README says 3.10+)",
          py310_ok, "" if py310_ok else py310_detail)

    # --ramp overrides --charset (README table claim)
    r_ramp = run([str(photo), "--charset", "blocks", "--ramp", "AB", "-w", "40"])
    chars = set(r_ramp.stdout.decode("utf-8", "replace")) - {"\n", " "}
    check("R18", "--ramp overrides --charset", r_ramp.returncode == 0 and chars <= {"A", "B"} and chars,
          f"rc={r_ramp.returncode} chars={sorted(chars)[:10]}")

    # README claims auto-orient / alpha flatten (smoke only; pixel depth owned elsewhere)
    from PIL import Image as PILImage
    rotated = PILImage.open(FIX / "wide3x2.png")
    exif = PILImage.Exif()
    exif[0x0112] = 6
    rotated.save(OUT / "exif6.jpg", exif=exif, quality=95)
    r_exif = run([str(OUT / "exif6.jpg"), "-w", "10"])
    check("R16", "EXIF-rotated input renders without error (smoke)",
          r_exif.returncode == 0 and len(r_exif.stdout.splitlines()) > 0,
          f"rc={r_exif.returncode}")

    # ---------------------------------------------------------------- report
    print()
    print("=" * 100)
    print(f"{'ID':<5} {'STATUS':<6} CHECK")
    print("-" * 100)
    fails = 0
    for cid, desc, status, detail in RESULTS:
        if status == "FAIL":
            fails += 1
        print(f"{cid:<5} {status:<6} {desc}")
        if status == "FAIL":
            print(f"      detail: {detail}")
    print("-" * 100)
    print(f"TOTAL {len(RESULTS)}  PASS {len(RESULTS) - fails}  FAIL {fails}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
