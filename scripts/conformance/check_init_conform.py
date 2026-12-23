#!/usr/bin/env python3
"""check_init_conform.py — mechanical conformance check for the EL133UF1 init.

D-022: claimed identities are machine-checked, not eyeballed. Parses the
21-command init sequence from THREE places and asserts byte-equality of
(command code, CS mask, data bytes) across all of them:

  1. the ARBITER — reference/inky/inky/inky_el133uf1.py setup() L238-262;
  2. the base text — reference/el133-pico-driver/src/el133.c L50-70;
  3. the port      — components/microframe/el133.c el133_init_panel().

Exit 0 iff all 21 match. Re-run after ANY edit to the init sequence.
Stdlib only; run from the repo root:  python3 scripts/conformance/check_init_conform.py
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
INKY = ROOT / "reference/inky/inky/inky_el133uf1.py"
BASE = ROOT / "reference/el133-pico-driver/src/el133.c"
FW = ROOT / "components/microframe/el133.c"

CONSTS = {}
for line in INKY.read_text().splitlines():
    if line.startswith("EL133UF1_") and "=" in line:
        k, v = line.split("=")
        CONSTS[k.strip()] = int(v.strip(), 16)

ARR_RE = re.compile(r"static const uint8_t (\w+)\[\]\s*=\s*\{(.*?)\};")
CALL_RE = re.compile(
    r"^\s*epd_command\(\s*&?(cs_\w+)\s*,\s*(\d+)\s*,\s*S\s*,\s*(0x[0-9A-F]+)\s*,\s*"
    r"(&?\w+)\s*,\s*sizeof\s+(\w+)\s*\)")
INKY_RANGE = range(238, 263)   # inky setup() init block, L238-262
MASK_NAME = {"CS0_SEL": "cs0", "CS1_SEL": "cs1", "CS_BOTH_SEL": "both"}


def parse_inky(path: Path):
    out = []
    for ln, line in enumerate(path.read_text().splitlines(), 1):
        t = line.strip()
        if not t.startswith("self._send_command(EL133UF1_") or ln not in INKY_RANGE:
            continue
        inner = t[t.index("(") + 1:t.rindex(")")]
        seg = inner[inner.index("[") + 1:inner.index("]")]
        toks = inner.split(",", 2)
        sym = toks[0].replace("EL133UF1_", "")
        out.append(dict(
            ln=ln,
            sym=sym,
            cs=MASK_NAME[toks[1].strip()],
            cmd=CONSTS["EL133UF1_" + sym],
            data=[int(x, 16) for x in seg.split(",") if x.strip()],
        ))
    return out


def parse_c(path: Path):
    arrs = {m.group(1): [int(x, 16) for x in re.findall(r"0x[0-9A-Fa-f]+", m.group(2))]
            for line in path.read_text().splitlines()
            for m in [ARR_RE.search(line)] if m}
    out = []
    for ln, line in enumerate(path.read_text().splitlines(), 1):
        m = CALL_RE.match(line.split("*", 1)[0])   # strip trailing comment
        if m:
            tgt = m.group(1)
            out.append(dict(
                ln=ln,
                sym=m.group(5),
                cs="both" if tgt == "cs_both" else ("cs0" if tgt == "cs_m" else "cs1"),
                cmd=int(m.group(3), 16),
                data=arrs[m.group(5)],
            ))
    return out


def main() -> int:
    inky = parse_inky(INKY)
    base = parse_c(BASE)
    fw = parse_c(FW)
    print(f"parsed: inky={len(inky)}  base={len(base)}  fw={len(fw)}")
    bad = 0
    for triple in zip(inky, base, fw):
        i, b, f = triple
        ok = (i["cs"] == b["cs"] == f["cs"]
              and i["cmd"] == b["cmd"] == f["cmd"]
              and i["data"] == b["data"] == f["data"])
        if not ok:
            bad += 1
            print("DETAIL inky:", i)
            print("         base :", b)
            print("         fw   :", f)
        print(("MATCH " if ok else "DIFF!  ")
              + f"inky:{i['ln']:>3} base:{b['ln']:>3} fw:{f['ln']:>3}  "
                + f"{i['sym']:<15} cmd={hex(i['cmd']):>5} cs={i['cs']:<4} "
                + f"data={bytes(i['data']).hex()}")
    counts_ok = len(inky) == len(base) == len(fw) == 21
    print()
    if counts_ok and bad == 0:
        print("PASS: all 21 init commands byte-identical across inky / base / fw")
        return 0
    print(f"FAIL: {'command-count mismatch' if not counts_ok else f'{bad} differences'}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
