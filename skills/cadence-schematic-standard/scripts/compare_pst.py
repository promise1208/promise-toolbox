"""Compare Capture PCB Editor PST exports for a layout-only schematic revision.

Read-only. Supports flat, single-section, explicitly numbered designs in the
Capture 16.6 PSTWRITER format. Returns 0 for equal, 1 for changes, 2 for errors.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys


def require(ok, message):
    if not ok:
        raise ValueError(message)


def load(path, kind):
    data = path.read_bytes()
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("gb18030")
    require(re.match(r"\s*FILE_TYPE\s*=\s*" + kind + r"\s*;", text, re.I),
            f"Unexpected file type in {path.name}")
    require(text.rstrip().endswith("END."), f"Incomplete {path.name}")
    return text


def parse(directory):
    chip = load(directory / "pstchip.dat", "LIBRARY_PARTS")
    prt = load(directory / "pstxprt.dat", "EXPANDEDPARTLIST")
    nets = load(directory / "pstxnet.dat", "EXPANDEDNETLIST")
    log = directory / "netlist.log"
    if log.is_file():
        require(not re.search(rb"ERROR\s*\(", log.read_bytes(), re.I),
                "Export contains errors in netlist.log")
    defs = {}
    fields = {}
    pinsets = {}
    for name, body in re.findall(r"(?ms)^primitive\s+'([^']+)';(.*?)^end_primitive;", chip):
        require(name not in defs, f"Duplicate primitive {name}")
        defs[name] = tuple(line.strip() for line in body.splitlines() if line.strip())
        fields[name] = dict(re.findall(r"(?m)^\s*(VALUE|JEDEC_TYPE|PART_NAME)\s*=\s*'([^']*)'", body))
        pins = re.findall(r"PIN_NUMBER\s*=\s*'\(([^)]+)\)'", body)
        require(pins and len(pins) == len(set(pins)) and all(re.fullmatch(r"[\w.+-]+", s) for s in pins),
                f"Unsupported pin definition in {name}")
        pinsets[name] = set(pins)
    require(defs and len(defs) == len(re.findall(r"(?m)^primitive\s", chip)),
            "Incomplete primitive declarations")
    parts = {}
    for ref, name in re.findall(r"(?m)^PART_NAME\s+(\S+)\s+'([^']+)'\s*:", prt):
        require(ref not in parts and name in defs, f"Duplicate or unknown part {ref}")
        parts[ref] = name
    require(parts and len(parts) == len(re.findall(r"(?m)^PART_NAME\s*$", prt)),
            "Incomplete part list")
    sections = re.findall(r"(?m)^SECTION_NUMBER\s+(\S+)", prt)
    require(len(sections) == len(parts) and set(sections) == {"1"},
            "Multi-section or unsupported part list")
    nodes = {}
    names = set()
    for name, body in re.findall(r"(?ms)^NET_NAME\s+'([^']+)'(.*?)(?=^NET_NAME\s|\Z)", nets):
        require(name not in names, f"Duplicate net {name}")
        names.add(name)
        for ref, pin in re.findall(r"(?m)^NODE_NAME\s+(\S+)\s+(\S+)", body):
            require(ref in parts and pin in pinsets[parts[ref]], f"Unknown pin {ref}.{pin}")
            require((ref, pin) not in nodes, f"Duplicate pin {ref}.{pin}")
            nodes[ref, pin] = name
    expected = {(r, i) for r, name in parts.items() for i in pinsets[name]}
    require(names and len(names) == len(re.findall(r"(?m)^NET_NAME\s*$", nets)),
            "Incomplete net list")
    require(len(nodes) == len(re.findall(r"(?m)^NODE_NAME\s", nets)) and expected == set(nodes),
            "Some physical pins are absent from the netlist, including NC")
    return defs, fields, parts, nodes


def compare(old, new):
    d0, f0, c0, p0 = parse(old)
    d1, f1, c1, p1 = parse(new)
    summary = []
    for defs, parts, pins in [(d0, c0, p0), (d1, c1, p1)]:
        summary.append(dict(parts=len(parts), definitions=len(defs), pins=len(pins),
                            networks=len(set(pins.values()) - {"NC"}),
                            nc=Counter(pins.values())["NC"]))
    changed_defs = [k for k in sorted(d0.keys() | d1.keys()) if d0.get(k) != d1.get(k)]
    changed_parts = [k for k in sorted(c0.keys() | c1.keys())
                     if c0.get(k) != c1.get(k) or f0.get(c0.get(k)) != f1.get(c1.get(k))]
    changed_pins = [{"pin": ".".join(k), "before": p0.get(k), "after": p1.get(k)}
                    for k in sorted(p0.keys() | p1.keys()) if p0.get(k) != p1.get(k)]
    return dict(equal=not (changed_defs or changed_parts or changed_pins),
                before=summary[0], after=summary[1], definitions=changed_defs,
                references=changed_parts, pins=changed_pins)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("baseline", type=Path)
    cli.add_argument("candidate", type=Path)
    cli.add_argument("--json", type=Path, help="New output file for a detailed local comparison")
    args = cli.parse_args()
    try:
        result = compare(args.baseline, args.candidate)
        if args.json:
            with args.json.open("x", encoding="utf-8") as handle:
                json.dump(result, handle, ensure_ascii=False, indent=2)
        print("Before", result["before"])
        print("After ", result["after"])
        print("Changed", {k: len(result[k]) for k in ("definitions", "references", "pins")})
        return 0 if result["equal"] else 1
    except (ValueError, OSError) as error:
        print("Unable to verify:", error, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
