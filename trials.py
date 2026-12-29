"""Two trials of compare.py on real files: 61 parts lists of the Apollo Guidance Computer, and the lists of a rover.

    python3 trials.py

It joins the 61 lists into one file, out/sent.csv, and once more with one bad line switched on, out/import_shortcut.csv.
compare.py has to name every row that the bad line loses. All numbers go to results.json.
"""
import csv
import json
import re
from collections import Counter
from pathlib import Path

from compare import compare, count_lines, differences, incomplete, read_table
from rules import objections

HERE = Path(__file__).parent
LISTS = sorted((HERE / "apollo" / "lists").glob("*.csv"))  # 2003035E.csv is the list on drawing 2003035, revision E
COMPUTER = "2003100-021"  # version 021 of drawing 2003100
ROVER = ["bom_v2.0.3_board_ref_parts.csv", "bom_v2.0.3_other_parts.csv", "digikey_bom_4-20-2023.csv"]

# No list has a revision column, so the revision of a part is the newest one that was scanned, or the one of its list.
REVISIONS = {cells["drawing_number"]: cells["newest_revision_scanned"]
             for _, cells in read_table(HERE / "apollo" / "agc_drawings.csv")[1]}
REVISIONS |= {path.name[:7]: path.stem[7:] for path in LISTS}


def read_list(path, shortcut):
    """{assembly: [(part, quantity)]} for every version of a drawing. Column -21 of drawing 2003100 is 2003100-021."""
    headings, lines, _ = read_table(path)
    lists = {}
    for version in [heading for heading in headings if re.fullmatch("0|-[0-9]+", heading)]:
        rows = lists[path.name[:7] + ("" if version == "0" else f"{int(version):04}")] = []
        for _, cells in reversed(lines):  # drawings count their lines from the bottom up
            # THE BAD LINE, switched on by us for the test, so that it is known what is lost. It skips every line
            # without a DRAWING entry, and six lists have no such column.
            if shortcut and not cells.get("DRAWING"):
                continue
            part, quantity = cells.get("DRAWING"), cells[version]
            if part is None:  # in those six lists the column of a version has the part number, as in 1004301-001,58
                part, _, own_quantity = cells[version].partition(",")
                quantity = own_quantity or cells["QTY"]
            if not cells.get("STRIKE") and part not in ("", "-", "X") and quantity not in ("", "-", "X"):
                rows.append((part, quantity))
    if len(lists) == 1:
        lists[path.name[:7]] = rows  # a part number without a version means the only one
    return lists


# The import takes one file for the whole product, with the rows of an assembly right below it and one level deeper.
def join(lists, assembly, depth):
    rows = []
    for part, quantity in lists.get(assembly, []):
        rows += [(depth, part, quantity), *join(lists, part.split(" OR ")[0], depth + 1)]
    return rows


def write_bill(path, shortcut):
    """Join the 61 lists into one file in the layout of the manual."""
    lists = {version: rows for file in LISTS for version, rows in read_list(file, shortcut).items()}
    with path.open("w", newline="", encoding="utf-8") as file:
        bill = csv.writer(file, lineterminator="\n")
        bill.writerow(["depth", "part_number", "revision", "quantity", "substitutes"])
        for depth, listed, quantity in [(1, COMPUTER, "1"), *join(lists, COMPUTER, 2)]:
            part, *others = listed.split(" OR ")  # either part will do, and the first one is opened
            if re.match("SEE NOTE|TBD", part):
                part = ""  # the list has only a note where the part number goes
            bill.writerow([depth, part, REVISIONS.get(part[:7], ""), "0" if quantity == "AR" else quantity,
                           ";".join(f"{other}[{REVISIONS.get(other[:7], '')}]" for other in others)])
    return path


def apollo():
    """The numbers of the first trial."""
    full, short = write_bill(HERE / "out/sent.csv", False), write_bill(HERE / "out/import_shortcut.csv", True)
    [sent], imported = compare([full], short, {}, {})
    lines, kinds = count_lines([sent]), Counter(one["what"] for one in differences([sent], imported))
    assemblies, places, emptied = incomplete([sent], imported)
    raw, joined = compare(LISTS, full, {}, {})
    empty = [one for one in differences(raw, joined) if one["what"] == "empty cell"]
    odd = [path for path in LISTS if "DRAWING" not in read_table(path)[0]]
    return {
        "apollo_lists": len(LISTS), "apollo_lists_other_layout": len(odd),
        "apollo_rows_sent": sent["lines"], "apollo_rows_shortcut": imported["lines"],
        "apollo_rows_same": lines["the same"], "apollo_rows_lost": lines["lost"],
        "apollo_rows_added": kinds["added"], "apollo_rows_changed": lines["changed"],
        "apollo_rows_without_number": lines["no part number"], "apollo_assemblies_that_lost_rows": assemblies,
        "apollo_assembly_places_that_lost_rows": places, "apollo_assemblies_empty": emptied,
        "apollo_rules_that_apply": len(objections(imported)[0]),
        "apollo_rules_that_notice_the_loss": len(objections(imported)[2].keys() - objections(sent)[2].keys()),
        "apollo_files_nothing_arrived": sum(file["nothing"] for file in raw),
        "apollo_files_nothing_arrived_shortcut": sum(file["nothing"] for file in compare(LISTS, short, {}, {})[0]),
        "apollo_empty_cells": len(empty), "apollo_empty_cell_place":
        ", ".join(f"{one['sent_file']} line {one['sent_line']}, column {one['sent']}" for one in empty),
    } | odd_lists(odd, short)


# The bad line loses these six lists, so compare.py must not be silent about a line whose numbers did not arrive.
def odd_lists(paths, short):
    arrived = {cells["part_number"] for _, cells in read_table(short)[1]} - {""}
    lines = silent = 0
    for path in paths:
        named = {one["sent_line"] for one in differences(*compare([path], short, {}, {}))}
        for line, cells in read_table(path)[1]:
            lines += 1
            silent += line not in named and not arrived & set(cells.values())
    return {"odd_lists_lines": lines, "odd_lists_lines_silent": silent}


def rover(state):
    """The numbers of the second trial, for the lists now or for the lists before the project corrected one cell."""
    *lists, order = [HERE / "rover" / state / name for name in ROVER]
    sent, imported = compare(lists, order, {"part_number": "Digi-Key Part", "quantity": "Number to Order"}, {})
    found = differences(sent, imported)
    lines, kinds = count_lines(sent), Counter(one["what"] for one in found)
    return {
        "rover_lines_sent": sum(file["lines"] for file in sent), "rover_rows_ordered": imported["lines"],
        f"rover_{state}_same": lines["the same"], f"rover_{state}_other_quantity": kinds["changed quantity"],
        f"rover_{state}_other_number": kinds["changed number"], f"rover_{state}_lost": lines["lost"],
        f"rover_{state}_added": kinds["added"], f"rover_{state}_without_number": lines["no part number"],
        "rover_corrected_line_found": ("DC7G3HWA", "754-2186-ND") in [(one["sent"], one["import"]) for one in found]}


def main():
    (HERE / "out").mkdir(exist_ok=True)
    numbers = apollo() | rover("now") | rover("before")
    (HERE / "results.json").write_text(json.dumps(numbers, indent=2) + "\n", encoding="utf-8")
    print("""Trial 1: {apollo_lists} parts lists of the Apollo Guidance Computer are joined into one file, out/sent.csv.
  It has {apollo_rows_sent} rows. One bad line in the code, switched on by us, leaves {apollo_rows_shortcut} of them.
  compare.py: {apollo_rows_lost} rows lost, {apollo_rows_same} the same, {apollo_rows_without_number} without a number.
  {apollo_assemblies_that_lost_rows} assemblies arrive incomplete, in {apollo_assembly_places_that_lost_rows} places,
  and {apollo_assemblies_empty} of them have lost every part below them.
  Rules from ION's manual: {apollo_rules_that_apply} of 6 apply, {apollo_rules_that_notice_the_loss} notice the loss.
  The bad line skips {apollo_lists_other_layout} lists. They have {odd_lists_lines} lines,
  and compare.py is silent about {odd_lists_lines_silent} of them.
  Nothing is found of {apollo_files_nothing_arrived} lists in the full file,
  and of {apollo_files_nothing_arrived_shortcut} lists in the short one.
  Empty cells to ask about: {apollo_empty_cells}, {apollo_empty_cell_place}.
Trial 2: two parts lists of a rover, {rover_lines_sent} lines, and its order list, {rover_rows_ordered} rows.
  Today: {rover_now_same} the same, {rover_now_other_quantity} other quantity, {rover_now_other_number} other numbers,
  {rover_now_lost} lost, {rover_now_added} added, {rover_now_without_number} without a part number.
  Before the project corrected one cell itself: {rover_before_other_number} other numbers.""".format(**numbers))


if __name__ == "__main__":
    main()
