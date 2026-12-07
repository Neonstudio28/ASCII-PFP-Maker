#!/usr/bin/env python3
"""Extra adversarial CLI checks for verifier #3."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path("/Users/harshit/image-to-ascii")
SCRIPT = ROOT / "img2ascii.py"
WORK = Path(__file__).resolve().parent
FIX = WORK / "fixtures"
OUT = WORK / "out2"
PY = sys.executable

fails = 0


def check(cid, desc, ok, detail=""):
    global fails
    if not ok:
        fails += 1
    print(f"{cid:<5} {'PASS' if ok else 'FAIL':<5} {desc}" + ("" if ok else f" :: {detail}"))


def run(args, env=None, cwd=None):
    e = dict(os.environ)
    e["COLUMNS"] = "80"
    if env:
        e.update(env)
    return subprocess.run([PY, str(SCRIPT)] + [str(a) for a in args],
                          cwd=str(cwd or WORK), capture_output=True, env=e, timeout=120)


if OUT.exists():
    shutil.rmtree(OUT)
OUT.mkdir()

photo = FIX / "photo.jpg"

# 1. Actual defaults equal explicit flags
d = run([str(photo)])
e = run([str(photo), "-w", "80", "--aspect", "0.5", "--charset", "classic",
         "--gamma", "1.0", "--bg", "white"])
check("X1", "default render == explicit 80/0.5/classic/1.0/white", d.stdout == e.stdout)
check("X2", "default rows for 640x480 @80 = 30", len(d.stdout.splitlines()) == 30,
      f"rows={len(d.stdout.splitlines())}")
check("X3", "default max line width = 80", max(len(x) for x in d.stdout.decode().splitlines()) <= 80)

# 2. -h short form
r = run(["-h"])
check("X4", "-h exit 0 and prints usage", r.returncode == 0 and r.stdout.startswith(b"usage:"))

# 3. C locale + Unicode blocks charset to file and stdout
r_file = run([str(photo), "--charset", "blocks", "-w", "40", "-o", str(OUT / "blocks.txt")],
             env={"LC_ALL": "C", "LANG": "C"})
raw = (OUT / "blocks.txt").read_bytes() if (OUT / "blocks.txt").exists() else b""
try:
    text = raw.decode("utf-8")
    utf8 = True
except UnicodeDecodeError:
    text, utf8 = "", False
used = set(text) - {"\n", " "}
check("X5", "LC_ALL=C: blocks charset file is UTF-8", r_file.returncode == 0 and utf8,
      f"rc={r_file.returncode} bytes={raw[:60]!r}")
check("X6", "blocks charset uses only block glyphs/space",
      used <= {"\u2588", "\u2593", "\u2592", "\u2591"}, f"used={sorted(used)[:8]}")
r_stdout = run([str(photo), "--charset", "blocks", "-w", "40"],
               env={"LC_ALL": "C", "LANG": "C"})
check("X7", "LC_ALL=C: blocks charset stdout succeeds",
      r_stdout.returncode == 0 and r_stdout.stderr == b""
      and "\u2588".encode() in r_stdout.stdout,
      f"rc={r_stdout.returncode} stderr={r_stdout.stderr[:200]!r}")

# color through a closed pipe
big = FIX / "big.jpg"
pipe_cmd = (f"{PY!r} {str(SCRIPT)!r} {str(big)!r} --color -w 1200 | head -n 2")
rp = subprocess.run(["bash", "-c", "set -o pipefail; " + pipe_cmd],
                    cwd=str(WORK), capture_output=True, timeout=120)
check("X19", "--color piped to head: rc 0, quiet stderr",
      rp.returncode == 0 and rp.stderr == b"" and len(rp.stdout.splitlines()) == 2,
      f"rc={rp.returncode} stderr={rp.stderr[:300]!r}")

# 4. --color + -o
r_c = run([str(photo), "--color", "-w", "50", "-o", str(OUT / "color.txt")])
craw = (OUT / "color.txt").read_bytes() if (OUT / "color.txt").exists() else b""
check("X8", "--color -o: stdout empty, one summary line",
      r_c.returncode == 0 and r_c.stdout == b"" and r_c.stderr.count(b"\n") == 1,
      f"rc={r_c.returncode} out={r_c.stdout[:80]!r} err={r_c.stderr[:200]!r}")
check("X9", "--color -o: file has ANSI, decodes UTF-8",
      b"\x1b[38;2;" in craw and craw.decode("utf-8", "replace") != "",
      f"len={len(craw)}")
check("X10", "--color -o: summary rows match line count",
      len(craw.decode().splitlines()) == int(r_c.stderr.decode().split("x")[1].split(" ")[0]),
      r_c.stderr[:100])
# spaces carry no escape sequence: pattern ESC[...m + space + ESC[0m must not occur
import re
bad_space = re.search(rb"\x1b\[38;2;\d+;\d+;\d+m \x1b\[0m", craw)
check("X11", "--color: spaces emitted without escape sequences", bad_space is None,
      repr(bad_space.group(0) if bad_space else b""))
# color determinism
c1 = run([str(photo), "--color"])
c2 = run([str(photo), "--color"])
check("X12", "--color deterministic", c1.stdout == c2.stdout)

# 5. width 1 on real photo
r1 = run([str(photo), "-w", "1"])
lines1 = r1.stdout.decode().splitlines()
check("X13", "-w 1 photo: 1 row, <=1 col", r1.returncode == 0 and len(lines1) == 1
      and all(len(x) <= 1 for x in lines1), f"rows={len(lines1)} lines={lines1[:3]}")

# 6. aspect 1.0 rows = 60 for 640x480 @ 80
ra = run([str(photo), "--aspect", "1.0"])
check("X14", "--aspect 1.0 -> 60 rows", len(ra.stdout.splitlines()) == 60,
      f"rows={len(ra.stdout.splitlines())}")

# 7. unicode + spaces in output path, and overwrite of longer file
uni = OUT / "art with space \u00e9.txt"
r_u = run([str(photo), "-o", str(uni), "-w", "30"])
check("X15", "unicode/space output path works",
      r_u.returncode == 0 and uni.exists() and r_u.stdout == b"",
      f"rc={r_u.returncode} err={r_u.stderr[:200]!r}")
long = OUT / "overwrite.txt"
long.write_text("#" * 5000)
r_ov = run([str(photo), "-o", str(long), "-w", "20"])
data = long.read_bytes()
check("X16", "-o truncates pre-existing longer file",
      r_ov.returncode == 0 and len(data) < 2000 and b"#" * 100 not in data,
      f"rc={r_ov.returncode} len={len(data)}")

# 8. exact error messages (for report)
for label, args in [
    ("missing", ["nope.jpg"]),
    ("dir", [str(FIX)]),
    ("empty", [str(FIX / "empty.bin")]),
    ("corrupt", [str(FIX / "corrupt.bin")]),
    ("badoutdir", ["-o", str(OUT / "no" / "x.txt"), str(photo)]),
]:
    rr = run(args)
    print(f"MSG {label:<10} rc={rr.returncode} stderr={rr.stderr.decode().strip()!r}")

# 9. input is /dev/null (empty stream) -> clean 1
r_n = run(["/dev/null"])
check("X17", "/dev/null input -> clean exit 1",
      r_n.returncode == 1 and b"Traceback" not in r_n.stderr and r_n.stderr.count(b"\n") == 1,
      f"rc={r_n.returncode} err={r_n.stderr[:200]!r}")

# 10. ramp with non-Latin1 char (slow path) works and is UTF-8
r_ramp = run([str(photo), "--ramp", "\u2588\u2591", "-w", "20"])
check("X18", "2-char non-Latin1 custom ramp works",
      r_ramp.returncode == 0 and "\u2588".encode() in r_ramp.stdout,
      f"rc={r_ramp.returncode} err={r_ramp.stderr[:200]!r}")

print()
print("EXTRA FAILS:", fails)
sys.exit(1 if fails else 0)
