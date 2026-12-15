#!/usr/bin/env python3
"""Verify the bare-PCB exports and package the editable v1 project with KiCad 10.

Run with the Python interpreter that provides KiCad's pcbnew module:
    python3 tools/package_hardware.py
Use --verify-only to check the existing manufacturing files without rewriting assets.
"""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from urllib.request import urlopen
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
KICAD = ROOT / "keyboard/kicad"
PRODUCTION = ROOT / "keyboard/production"
PROJECT = "stenoboard_ergo"
RELEASE = "stenoboard-ergo-v1"
LAYERS = "F.Cu,B.Cu,F.Mask,B.Mask,F.Silkscreen,B.Silkscreen,Edge.Cuts"
PLOT_HEADER = re.compile(rb"GenerationSoftware|CreationDate|^%TF\.ProjectId|^G04 Created by KiCad|^; DRILL file KiCad")
SCOTTOKICAD = "49c7102752b062a94b3378fcd132633b5dd2605d"
MODELS = {
    "ScottoKeebs_Choc.3dshapes/Choc_V1.step": "669d72c083f226e1f9ee9e9dc8424c18e9641984223ba5422a1235d773a6a9a8",
    "ScottoKeebs_Components.3dshapes/Diode_DO-35.step": "9704292191fcb13b3dfc88c1e572df18313ac20023bb230486c878d8dddfdb54",
}
PARTS = {"S1", "D1", "U2"}  # One board instance of each footprint family.


def kicad(*args):
    return subprocess.check_output(["kicad-cli", *args], text=True)


def plot_payload(data):
    return [line for line in data.splitlines() if not PLOT_HEADER.search(line)]


def verify_manufacturing(directory):
    board = KICAD / f"{PROJECT}.kicad_pcb"
    kicad("pcb", "export", "gerbers", "--layers", LAYERS, "-o", f"{directory}/", board)
    kicad("pcb", "export", "drill", "-o", f"{directory}/", board)
    positions = directory / "positions.csv"
    kicad("pcb", "export", "pos", "--format", "csv", "--units", "mm", "-o", positions, board)
    exposed = PRODUCTION / "ergo"
    with ZipFile(PRODUCTION / "gerber_ergo.zip") as archive:
        for name in archive.namelist():
            if archive.read(name) != (exposed / name).read_bytes():
                raise SystemExit(f"Gerber archive and exposed export differ: {name}")
        plots = [file for file in directory.iterdir() if file.suffix not in (".gbrjob", ".csv")]
        if len(plots) != 8:
            raise SystemExit(f"Expected seven fabrication plots and one drill file, got {len(plots)}")
        for file in plots:
            if plot_payload(file.read_bytes()) != plot_payload(archive.read(file.name)):
                raise SystemExit(f"Gerber archive and final PCB differ: {file.name}")
    if positions.read_bytes() != (exposed / positions.name).read_bytes():
        raise SystemExit("The Ergo placement file does not match the final PCB")
    print("Gerber copper, mask, legend, outline, and drill data match the final PCB; placements match.")


def project_files(destination):
    # Align the existing schematic, project and board filenames. Keep all
    # schematic symbols, wires, annotation and PCB geometry from the originals.
    schematic = (KICAD / "steno.kicad_sch").read_text(encoding="utf-8")
    schematic = re.sub(r'\(project "(?:steno)?"\)', f'(project "{PROJECT}")', schematic)
    (destination / f"{PROJECT}.kicad_sch").write_text(schematic, encoding="utf-8")

    project = json.loads((KICAD / f"{PROJECT}.kicad_pro").read_text(encoding="utf-8"))
    sheet, = project["schematic"]["top_level_sheets"]
    sheet.update(filename=f"{PROJECT}.kicad_sch", name=PROJECT)
    (destination / f"{PROJECT}.kicad_pro").write_text(json.dumps(project, indent=2) + "\n", encoding="utf-8")

    board = (KICAD / f"{PROJECT}.kicad_pcb").read_text(encoding="utf-8")
    board = board.replace('(sheetfile "steno.kicad_sch")', f'(sheetfile "{PROJECT}.kicad_sch")')
    board = board.replace('${SCOTTOKEEBS_KICAD}/3dmodels/', '${KIPRJMOD}/models/')
    (destination / f"{PROJECT}.kicad_pcb").write_text(board, encoding="utf-8")

    symbol_libraries = {}
    # KiCad indents the cached lib_symbols and their nested sub-symbols at
    # different depths. Extract the cached definitions, not the instances.
    for match in re.finditer(r'^\t\t\(symbol "([^:"]+):([^"]+)"\n(.*?)^\t\t\)', schematic, re.M | re.S):
        library, name, definition = match.groups()
        symbol_libraries.setdefault(library, []).append(f'\t(symbol "{name}"\n{definition}\t)\n')
    for library, symbols in symbol_libraries.items():
        path = destination / "symbols" / f"{library}.kicad_sym"
        path.parent.mkdir(exist_ok=True)
        content = "".join(symbols).replace("\n\t\t\t", "\n\t\t")
        path.write_text(f'(kicad_symbol_lib (version 20231120) (generator "kicad_symbol_editor")\n{content})\n', encoding="utf-8")
    library_table(destination, "sym", {name: f"symbols/{name}.kicad_sym" for name in symbol_libraries})


def library_table(destination, kind, paths):
    entries = "".join(
        f'  (lib (name "{name}")(type "KiCad")(uri "${{KIPRJMOD}}/{path}")(options "")(descr ""))\n'
        for name, path in sorted(paths.items())
    )
    (destination / f"{kind}-lib-table").write_text(f"({kind}_lib_table\n  (version 7)\n{entries})\n", encoding="utf-8")


def footprint_libraries(destination):
    import pcbnew

    board = pcbnew.LoadBoard(str(destination / f"{PROJECT}.kicad_pcb"))
    writer = pcbnew.PCB_IO_MGR.FindPlugin(pcbnew.PCB_IO_MGR.KICAD_SEXP)
    origin = pcbnew.VECTOR2I(0, 0)
    paths = {}
    for footprint in board.GetFootprints():
        reference = footprint.GetReference()
        if reference not in PARTS:
            continue
        lib_id = footprint.GetFPID()
        library, name = str(lib_id.GetLibNickname()), str(lib_id.GetLibItemName())
        paths[library] = f"footprints/{library}.pretty"
        path = destination / paths[library]
        path.mkdir(parents=True, exist_ok=True)
        # Undo this instance's placement before writing its library definition.
        footprint.SetPosition(origin)
        footprint.SetOrientationDegrees(0)
        if footprint.IsFlipped():
            footprint.Flip(origin, pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
            footprint.SetOrientationDegrees(0)
        footprint.SetFPID(pcbnew.LIB_ID("", name))
        footprint.SetReference(f"{reference[0]}**")
        footprint.SetValue(name)
        writer.FootprintSave(str(path), footprint)
    library_table(destination, "fp", paths)


def step_models(destination):
    url = f"https://raw.githubusercontent.com/joe-scotto/scottokeebs/{SCOTTOKICAD}/Extras/ScottoKicad/3dmodels"
    for name, digest in MODELS.items():
        path = destination / "models" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with urlopen(f"{url}/{name}", timeout=15) as response:
            data = response.read()
        if hashlib.sha256(data).hexdigest() != digest:
            raise SystemExit(f"Unexpected ScottoKicad model contents: {name}")
        path.write_bytes(data)


def drc_report(project, temporary):
    board = project / f"{PROJECT}.kicad_pcb"
    result = temporary / "drc.json"
    args = ("pcb", "drc", "--schematic-parity", "--severity-all")
    summary = kicad(*args, "--format", "json", "-o", result, board)
    drc = json.loads(result.read_text(encoding="utf-8"))
    violations = drc["violations"]
    counts = Counter((item["severity"], item["type"]) for item in violations)
    errors = sum(count for (severity, _), count in counts.items() if severity == "error")
    unconnected = len(drc["unconnected_items"])
    parity = len(drc["schematic_parity"])
    if errors or unconnected or parity or "Found 0 schematic parity issues" not in summary:
        raise SystemExit(f"DRC: {errors} errors, {unconnected} unconnected items, {parity} schematic parity issues\n{summary}")
    if any(kind == "lib_footprint_issues" for _, kind in counts):
        raise SystemExit("The project's bundled footprint libraries are not available to KiCad")
    report = temporary / "drc.rpt"
    kicad(*args, "-o", report, board)
    # The check's wall-clock timestamp is not part of the design evidence.
    detail = re.sub(r"^\*\* Created on .+ \*\*\n", "", report.read_text(encoding="utf-8"), flags=re.M)
    warnings = "\n".join(f"  {count} {kind}" for (severity, kind), count in sorted(counts.items()) if severity == "warning")
    print(f"DRC: {errors} errors, {unconnected} unconnected items, {parity} schematic parity issues\n{warnings}")
    return (
        f"Stenoboard Ergo v1.0.0 — KiCad CLI {drc['kicad_version']}\n"
        f"{errors} DRC errors; {unconnected} unconnected items; {parity} schematic parity issues.\n"
        f"Warning counts:\n{warnings}\n\n"
        + detail
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify-only", action="store_true", help="compare the manufacturing exports to the PCB and exit")
    options = parser.parse_args()
    with TemporaryDirectory() as work:
        work = Path(work)
        verify_manufacturing(work)
        if options.verify_only:
            return
        project = work / f"{RELEASE}-kicad"
        project.mkdir()
        project_files(project)
        footprint_libraries(project)
        step_models(project)
        report = drc_report(project, work)
        (project / "README.txt").write_text(
            "Stenoboard Ergo v1.0.0\n"
            "Open stenoboard_ergo.kicad_pro in KiCad 10.\n\n"
            "This project pairs the verified Ergo board with the existing steno.kicad_sch\n"
            "electrical schematic. Project/sheet links and STEP paths are local to this\n"
            "directory. Board geometry, routing and the schematic circuit are unchanged.\n"
            "Libraries are extracted from the board and schematic as shipped, not updated\n"
            "from upstream. The original 10.0.4 fabrication files remain the order files.\n\n"
            "Library attributions:\n"
            "  ScottoKicad — Joe Scotto and contributors (switch and diode library parts);\n"
            f"  STEP copies from https://github.com/joe-scotto/scottokeebs/tree/{SCOTTOKICAD}/Extras/ScottoKicad\n"
            "  See https://github.com/joe-scotto/scottokeebs/blob/main/LICENSE.md and\n"
            "  ScottoKicad's upstream library credits for individual model terms.\n"
            "  Device:D — KiCad Library contributors, CC BY-SA 4.0 with library exception;\n"
            "  https://www.kicad.org/libraries/license/\n"
            "  Pico symbol — Nicola Carandini/TPCWare, CC BY-SA 4.0 with library exception;\n"
            "  https://github.com/ncarandini/KiCad-RP-Pico/blob/main/LICENSE\n"
            "  RPi_PicoW_SMD_TH — the footprint embedded in the final board. Raspberry Pi\n"
            "  provides its Pico reference design materials under the terms at:\n"
            "  https://datasheets.raspberrypi.com/pico/pico-datasheet.pdf\n",
            encoding="utf-8",
        )
        (project / f"{RELEASE}-drc.rpt").write_text(report, encoding="utf-8")
        # KiCad may create user-local settings while checking the project.
        members = [*project.glob("*.kicad_pcb"), *project.glob("*.kicad_pro"), *project.glob("*.kicad_sch"),
                   *project.glob("*-lib-table"), *project.glob("symbols/*.kicad_sym"),
                   *project.glob("footprints/*/*.kicad_mod"), *project.glob("models/*/*.step"),
                   project / "README.txt", project / f"{RELEASE}-drc.rpt"]
        with ZipFile(PRODUCTION / f"{RELEASE}-kicad.zip", "w") as archive:
            for path in sorted(members):
                member = ZipInfo(path.relative_to(work).as_posix())
                member.external_attr = 0o100644 << 16
                archive.writestr(member, path.read_bytes(), compress_type=ZIP_DEFLATED)
        (PRODUCTION / f"{RELEASE}-drc.rpt").write_text(report, encoding="utf-8")


if __name__ == "__main__":
    main()
