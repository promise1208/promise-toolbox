"""Stage reviewed STEP bindings on copies. Never edit the library or publish files."""
import argparse
import csv
import hashlib
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import uuid

FIELDS = ("Footprint", "StepFile", "Transform", "Source", "Model", "Pins",
          "MaxPadCenterDelta_mm")
LIMITS = ("Xmin", "Ymin", "Zmin", "Xmax", "Ymax", "Zmax")


def require(condition, msg):
    if not condition:
        raise ValueError(msg)


def table(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def solid_box(path):
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib
    from OCP.BRepCheck import BRepCheck_Analyzer
    from OCP.IFSelect import IFSelect_RetDone
    from OCP.STEPControl import STEPControl_Reader
    from OCP.TopAbs import TopAbs_SOLID
    from OCP.TopExp import TopExp_Explorer

    reader = STEPControl_Reader()
    require(reader.ReadFile(str(path)) == IFSelect_RetDone and reader.TransferRoots(),
            f"Unreadable STEP: {path.name}")
    shape = reader.OneShape()
    require(not shape.IsNull() and TopExp_Explorer(shape, TopAbs_SOLID).More()
            and BRepCheck_Analyzer(shape).IsValid(), f"Invalid solid: {path.name}")
    box = Bnd_Box()
    BRepBndLib.AddOptimal_s(shape, box, False, False)
    values = (*box.CornerMin().Coord(), *box.CornerMax().Coord())
    require(all(math.isfinite(v) for v in values) and
            all(values[i] < values[i + 3] for i in range(3)), "Degenerate bounding box")
    return dict(zip(LIMITS, (round(v, 6) for v in values)))


def validate(rows):
    require(rows, "Empty STEP plan")
    seen = set()
    for row in rows:
        require(all(isinstance(row.get(k), str) for k in FIELDS), "Incomplete CSV row")
        name = row["Footprint"]
        require(re.fullmatch(r"[a-z0-9_]{1,31}", name) and name not in seen,
                f"Invalid or duplicate footprint: {name}")
        seen.add(name)
        require(re.fullmatch(r"[a-z0-9_]+\.stp", row["StepFile"]), f"Bad STEP name: {name}")
        require(re.fullmatch(r"MM(?:,-?\d+(?:\.\d+)?){6}", row["Transform"]) and
                all(math.isfinite(float(s)) for s in row["Transform"].split(",")[1:]),
                f"Invalid transform: {name}")
        require(row["Pins"].isdigit() and int(row["Pins"]) > 0, f"Invalid pin count: {name}")
        require(row["Source"].strip() and row["Model"].strip(), f"Missing source: {name}")
        delta = row["MaxPadCenterDelta_mm"]
        require(not delta or (math.isfinite(float(delta)) and float(delta) >= 0),
                f"Invalid pad delta: {name}")


def prepare(root, rows, models, work):
    folder = root / "05_3d_step"
    mapped = table(folder / "mapping.csv")
    pending = table(folder / "unmatched.csv")
    with (folder / "mapping.csv").open(encoding="utf-8-sig", newline="") as stream:
        fields = csv.DictReader(stream).fieldnames
    required = {*FIELDS, *LIMITS, "PreviousName", "LegacyName", "SHA256", "RecoveredSource"}
    require(fields and set(fields) == required, "Check the target mapping.csv header")
    known = {r["Footprint"] for r in mapped}
    by_hash = {r["SHA256"].lower(): r["StepFile"] for r in mapped}
    packages = {}
    for psm in (root / "03_footprint").rglob("*.psm"):
        require(psm.stem not in packages, f"Duplicate source: {psm.name}")
        packages[psm.stem] = psm
    batch = []
    boxes = {}
    for item in rows:
        n, f = item["Footprint"], item["StepFile"]
        matches = [r for r in pending if r["Footprint"] == n]
        require(n not in known and len(matches) == 1 and n in packages,
                f"Not an unmatched package: {n}")
        psm = packages[n]
        require(digest(psm) == digest(root / "06_released" / "psm" / psm.name),
                f"Working/release mismatch: {n}")
        model = models / f
        sha = digest(model)
        require(by_hash.setdefault(sha, f) == f, f"Reuse existing file {by_hash[sha]}")
        if (folder / f).exists():
            require(sha == digest(folder / f), f"Model name collision: {f}")
        if f not in boxes:
            shutil.copyfile(model, work / f)
            boxes[f] = solid_box(work / f)
        drawing = psm.with_suffix(".dra")
        require(drawing.resolve().is_relative_to(root), "Drawing outside library")
        shutil.copyfile(drawing, work / drawing.name)
        row = {k: item[k] for k in FIELDS}
        row.update(boxes[f], PreviousName=n, LegacyName=matches[0]["LegacyName"],
                   SHA256=sha, RecoveredSource="No")
        batch.append(row)
    return batch, fields


def build(root, rows, work, cadence, template, product):
    pcb = cadence / "tools/pcb/bin"
    source = root.as_posix()
    require(re.fullmatch(r"[a-zA-Z0-9_]+", product), "Invalid Allegro product")
    require(template.is_file(), "Supply a clean 16.6 BRD with --template")
    for suffix in ("*.fsm", "*.ssm"):
        for item in (root / "06_released/psm").glob(suffix):
            shutil.copyfile(item, work / item.name)
    require(re.fullmatch(r"[a-zA-Z0-9_:/.-]+", source), "Use an ASCII library path without spaces")
    require(re.fullmatch(r"[a-zA-Z0-9_:/.-]+", work.as_posix()), "Use an ASCII staging path")
    lines = [f'axlSetVariable("padpath" "{source}/06_released/pad")',
             f'axlSetVariable("psmpath" "{source}/06_released/psm")',
             'axlSetVariable("steppath" ".")', 'logFile=outfile("result.txt")']
    for row in rows:
        n, f, tr = row["Footprint"], row["StepFile"], row["Transform"]
        lines.extend([
            f'unless(axlOpenDesign(?design "{n}.dra" ?mode "wf") error("open"))',
            'design=axlDBGetDesign()',
            f'unless(length(design->pins)=={int(row["Pins"])} error("pin count"))',
            f'unless(axlDBAddProp(design list(list("PKGDEF_STEP_FILE" "{f}") '
            f'list("PKGDEF_STEP_TRANSFORMATION" "{tr}"))) error("STEP"))',
            f'unless(axlCompileSymbol(?symbol "{n}.psm" ?type "package" ?silent t) error("compile"))',
            f'unless(axlSaveDesign(?design "{n}.dra" ?noConfirm t) error("save"))',
            f'fprintf(logFile "{n} %L\\n" length(axlDBGetDesign()->drcs)) drain(logFile)'
        ])
    lines.append('close(logFile)')
    (work / "batch.il").write_text("\n".join(lines) + "\n", encoding="ascii")
    (work / "batch.scr").write_text('skill load("batch.il")\nexit\n', encoding="ascii")

    def run(program, *args, cwd=work):
        proc = subprocess.run([pcb / program, *args], cwd=cwd, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, timeout=600)
        require(proc.returncode == 0, f"{program} failed, inspect staging directory")
        return proc.stdout.decode("ascii", errors="replace")

    run("allegro.exe", "-product", product, "-nographic", "-s", "batch.scr")
    actual = (work / "result.txt").read_text(encoding="ascii").splitlines()
    require(actual == [r["Footprint"] + " 0" for r in rows], "Incomplete build or DRC findings")
    for row in rows:
        for ext in (".dra", ".psm"):
            name = row["Footprint"] + ext
            version = re.search(r":\s*(\d+)\.(\d+)\s", run("dbstat.exe", name))
            require(version and tuple(map(int, version.groups())) <= (16, 6), "Version: " + name)
            doctor = run("dbdoctor.exe", "-check_only", name)
            require(re.search(r"\b0 warnings, 0 errors detected", doctor), "dbdoctor: " + name)
            raw = (work / name).read_bytes()
            require(all(row[k].encode("ascii") in raw for k in ("StepFile", "Transform")),
                    "Missing STEP fields: " + name)

    # Independent processes avoid reusing the symbol cache of the compiler.
    for tag, packages, models in (("before", root / "06_released/psm", root / "05_3d_step"),
                                  ("after", work, work)):
        folder = work / tag
        folder.mkdir()
        shutil.copyfile(template, folder / "src.brd")
        names = " ".join('"' + row["Footprint"] + '"' for row in rows)
        il = (Path(__file__).resolve().parent / "read_step.il").read_text(encoding="ascii")
        il = il.replace("__NAMES__", names).replace("__ROOT__", source)
        il = il.replace("__PSM__", packages.as_posix()).replace("__STEP__", models.as_posix())
        (folder / "read.il").write_text(il, encoding="ascii")
        (folder / "read.scr").write_text('skill load("read.il")\nexit\n', encoding="ascii")
        run("allegro.exe", "-product", product, "-nographic",
            "-s", "read.scr", cwd=folder)
    require((work / "before/pins.txt").read_bytes() == (work / "after/pins.txt").read_bytes(),
            "Pin or layer geometry changed")
    props = (work / "after/step.txt").read_text(encoding="ascii").splitlines()
    expected = ['{Footprint} {Pins} "{StepFile}" "{Transform}"'.format(**r) for r in rows]
    require(props == expected, "STEP readback failed")
    previous = (work / "before/step.txt").read_text(encoding="ascii").splitlines()
    require(previous == ['{Footprint} {Pins} nil nil'.format(**r) for r in rows],
            "Check existing STEP properties or pin count before changing this package")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for k in ("root", "plan", "models"):
        cli.add_argument("--" + k, type=Path, required=True)
    cli.add_argument("--cadence", type=Path, help="SPB 16.6 directory. Omit for preflight only.")
    cli.add_argument("--work", type=Path, help="New staging directory outside the target repository")
    cli.add_argument("--template", type=Path, help="Empty 16.6 BRD for independent verification")
    cli.add_argument("--product", default="Allegro_PCB_Design_GXL", help="Licensed product name")
    args = cli.parse_args()
    if not args.work:
        base = Path(os.environ["LOCALAPPDATA"]) / "Temp" if os.name == "nt" else Path("/tmp")
        args.work = base / "dsh" / ("step_" + uuid.uuid4().hex)
    root, work = args.root.resolve(), args.work.resolve()
    require((root / "06_released/psm").is_dir(), "Select the Cadence library root")
    require(not work.is_relative_to(root), "Keep staging outside the target repository")
    require(not work.is_relative_to(Path(__file__).resolve().parents[1]),
            "Keep staging outside the skill")
    rows = table(args.plan)
    validate(rows)
    work.mkdir(parents=True, exist_ok=False)
    batch, fields = prepare(root, rows, args.models, work)
    if args.cadence:
        template = args.template or (args.cadence / "share/pcb/translators/altium_proj_template"
                                     / "worklib/top/physical/Altium_Template1.brd")
        build(root, batch, work, args.cadence.resolve(), template.resolve(), args.product)
    name = "verified_rows.csv" if args.cadence else "preview_rows.csv"
    with (work / name).open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, quoting=csv.QUOTE_ALL)
        writer.writeheader()
        writer.writerows(batch)
    print(f"Staged {len(batch)} packages in {work}. No library files changed.")


if __name__ == "__main__":
    main()
