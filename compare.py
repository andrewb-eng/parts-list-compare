"""Compare what a customer sent with the file that is about to be imported, and name every difference.

    python3 compare.py SENT.csv [MORE.csv ...] IMPORT.csv --out DIFFERENCES.csv --questions QUESTIONS.txt

The last file is the import file, all files before it are what the customer sent. A column that is not found can be
named: --sent "part_number=Digi-Key Part" "quantity=Number to Order", and --import in the same way.
"""
import argparse
import csv
import io
import re
import sys
from collections import Counter
from decimal import Decimal
from itertools import groupby
from pathlib import Path

from rules import objections

USUAL = {  # {column: its usual headings}, written without capitals, spaces and punctuation
    "part_number": ["partnumber", "partno", "pn", "part", "component"], "quantity": ["quantity", "qty"],
    "revision": ["revision", "rev"], "depth": ["depth"], "level": ["level"],
    "parent": ["parent", "nextassembly", "usedon"], "substitutes": ["substitutes"]}
NO_NUMBER = ["", "-", "n/a", "none", "tbd"]  # what stands in the cell when a line has no part number
PASSES = [  # what makes two rows a pair, the strictest first, so that a part with two rows finds the right one
    ["chain", "under", "part_number", "quantity", "revision"], ["chain", "under", "part_number"],
    ["under", "part_number"], ["part_number"], ["bare"]]  # bare: without capitals, signs and zeros in front
CHANGES = {"number": "part_number", "quantity": "quantity", "revision": "revision", "assembly": "under"}
GROUPS = ["changed", "the same", "lost", "added", "no part number", "empty cell"]  # a line is in the first that fits
COLUMNS = ["what", "part_number", "under", "sent_file", "sent_line", "import_line", "sent", "import", "tied_by"]
SAYS = {  # {kind of difference: what the screen says about it, after the line numbers}, for our side
    "lost": "{part}, quantity {alone}. {all}", "added": "{part}, quantity {alone}. {all}", "changed number": "{both}",
    "changed quantity": "{part}, quantity: {both}. {all}", "changed revision": "{part}, revision: {both}",
    "changed assembly": "{part}, assembly: {both}", "no part number": "{alone}"}
ASKS = {  # {kind of difference: the question to the customer}, for somebody who knows the parts and not our files
    "empty cell": 'In line {sent_line} of {sent_file} ({start}) the cell in column "{sent}" is empty, but most beside '
                  "it are filled: could you tell us which part number belongs there, or is it meant to be empty?",
    "no part number": "In line {sent_line} of {sent_file} ({start}) we did not find a part number: could you tell us "
                      "which one belongs there, or is it meant to have none?"}


def refuse(problem):
    """Say in one sentence why a file cannot be used and what to do, and stop with exit code 2."""
    print("error:", " ".join(problem.split()), file=sys.stderr)
    sys.exit(2)


def read_text(path):
    """The text of a file, if it is one."""
    data = path.read_bytes()
    if data.startswith((b"PK", b"\xd0\xcf\x11\xe0")) or b"\0" in data:
        refuse(f"{path.name} is an Excel workbook or no plain text: save the table as CSV UTF-8, with levels as text")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:  # Excel on Windows writes a plain CSV in its own encoding
        return data.decode("cp1252", "replace")


def plain(text):
    """Without capitals, spaces and punctuation, so that Part No. is the same as PART_NO, and bolt-m6 as BOLT-M6."""
    return re.sub(r"[\W_]", "", text).lower()


# A title or an address can stand above the table, so the headings are looked for in the first 21 lines.
def headings_at(lines, named):
    """The place of the line with the most usual headings. If no line has any, it is the first with two filled cells."""
    usual = {plain(heading) for heading in named}.union(*USUAL.values())
    hits = [sum(plain(cell) in usual for cell in cells) for _, cells in lines[:21]]
    filled = [len(cells) - cells.count("") for _, cells in lines[:21]]
    return max(range(len(hits)), key=lambda at: (hits[at], filled[at] if hits[at] else filled[at] > 1))


def read_table(path, named=()):
    """The headings, the lines below them as (line number, {heading: cell}), and how many lines stand above them."""
    text = read_text(path)
    # Most lines of a table have the same number of separators, while the commas in a text come in any number.
    counts = {sign: Counter(line.count(sign) for line in text.splitlines()[:21]) for sign in "\t;,"}
    separator = max(counts, key=lambda sign: max((number * lines for number, lines in counts[sign].items()), default=0))
    reader, lines, start = csv.reader(io.StringIO(text, newline=""), delimiter=separator, strict=True), [], 1
    try:  # without strict, a quote that is never closed takes every line after it into one cell, and nothing is said
        for cells in reader:
            lines.append((start, [cell.strip() for cell in cells]))
            start = reader.line_num + 1  # a cell can hold line breaks, so a line has the number of the row it starts in
    except csv.Error as error:
        refuse(f"{path.name} cannot be read from line {start} on ({error}): look for a quote that is never closed")
    at = headings_at(lines, named) if lines else 0
    if not lines[at + 1:]:
        refuse(f"{path.name} has no rows below its headings: check that it is the right file")
    headings = [heading or f"column {number}" for number, heading in enumerate(lines[at][1], start=1)]
    for heading in [heading for heading in headings if headings.count(heading) > 1]:
        refuse(f"{path.name} has two columns called {heading}: rename one of them")
    for line in [line for line, cells in lines[at + 1:] if any(cells[len(headings):])]:
        refuse(f"{path.name} has more cells than headings on line {line}: put quotes around a cell with a comma")
    rows = [(line, dict(zip(headings, cells + [""] * len(headings)))) for line, cells in lines[at + 1:]]
    return headings, rows, lines[at][0] - 1


def read_file(path, named, import_numbers=None):
    """A file with its columns and rows. For a sent file, the part numbers of the import file help to find its own."""
    headings, lines, above = read_table(path, named.values())
    by_name, columns, taken = {plain(heading): heading for heading in reversed(headings)}, {}, []
    for column, usual in (USUAL | {column: [plain(heading)] for column, heading in named.items()}).items():
        columns[column] = [by_name[name] for name in usual if name in by_name][:1]  # or the one that is named by hand
        taken += [f"{column} = {of} (by {'hand' if column in named else 'heading'})" for of in columns[column]]
        if not columns[column] and (column in named or (column == "part_number" and import_numbers is None)):
            refuse(f"{path.name} has no column {named.get(column, 'for the part number')}: name one of its headings "
                   f"with --sent or --import, they are {', '.join(headings)}")
    # A customer may call the column anything, but its cells are part numbers that the import file has as well.
    if not columns["part_number"]:
        for heading in [heading for heading in headings if plain(heading) not in USUAL["parent"]]:
            arrived = [cells[heading] in import_numbers for _, cells in lines if cells[heading]]
            if arrived and sum(arrived) >= len(arrived) / 2 and [heading] not in columns.values():
                columns["part_number"].append(heading)
        taken.append(f"part_number = {', '.join(columns['part_number']) or 'none, name it with --sent'} (by content)")
    rows = rows_of(path.name, lines, columns, "import" if import_numbers is None else "sent")
    # A file without a revision column has no revisions to compare, and the same goes for the other columns.
    known = {"bare", *(column for column in PASSES[0] if any(row[column] is not None for row in rows))}
    return dict(name=path.name, headings=headings, lines=len(lines), above=above, taken=taken, columns=columns,
                levels=columns["depth"] or columns["level"], rows=rows, known=known)


def rows_of(name, lines, columns, side):
    """One row for every part number of a line. A line without any is a row as well, so that no line is skipped."""
    rows, parts, block = [], columns["part_number"], None
    no_tie = {heading for column in columns if column != "substitutes" for heading in columns[column]}
    for line, cells in lines:
        block = None if any(cells.values()) else block or (name, line)  # where empty lines that follow each other begin
        row = dict.fromkeys(COLUMNS, "") | {column: cells[of[0]] if of else None for column, of in columns.items()}
        row |= {"line": line, f"{side}_line": line, "sent_file": name if side == "sent" else "", "bare": None,
                "start": ", ".join([cell for cell in cells.values() if cell][:3]) or "an empty line", "block": block,
                "ask": side == "sent" and parts and not block,  # an empty line or a column we missed is no question
                side: row["quantity"] or "", "cells": [cell for of, cell in cells.items() if of not in no_tie]}
        if re.fullmatch(r"[0-9]*\.?[0-9]+", row["quantity"] or ""):  # as a number 1 is 1.0, and AR stays a text
            row["quantity"] = Decimal(row["quantity"])
        # In a line with many part numbers, one empty cell between the filled ones is easy to miss.
        if len(parts) >= 4 and sum(cells[of] != "" for of in parts) >= 0.7 * len(parts):
            rows += [row | {"group": "empty cell", "part_number": "", side: of} for of in parts if not cells[of]]
        numbers = [cells[of] for of in parts if cells[of].lower() not in NO_NUMBER]
        rows += [row | {"group": "lost" if side == "sent" else "added", "part_number": part,
                        "bare": plain(part).lstrip("0") or None, "cells": [part, *row["cells"]]} for part in numbers]
        if not numbers:
            rows.append(row | {"group": "no part number", side: row["start"]})
    add_chains(rows)
    return rows


# The same part can stand under several assemblies, so every row gets its chain: the assemblies above it, from the top.
def add_chains(rows):
    """The chain is None if it is not known: the file has no column for it, or nobody can read the place."""
    levels, parts = ({row[column]: row for row in reversed(rows)} for column in ("level", "part_number"))
    top, above = {"part_number": "", "line": 0, "import_line": ""}, {}  # top means no row, above is {depth: row}
    dotted = rows[0]["depth"] is None and any("." in level for level in levels if level)  # no dots mean depths
    for row in rows:
        level, chain = (row["level"] if row["depth"] is None else row["depth"]) or "", [None]
        if dotted and re.fullmatch(r"[0-9]+(\.[0-9]+)*", level):  # before the dots of 1.10.2 stand 1 and 1.10
            chain = [top, *(levels.get(level[:dot.start()]) for dot in re.finditer(r"\.", level))]
        elif not dotted and re.fullmatch("[0-9]+", level):  # they are the last rows before it with smaller depths
            above = {depth: other for depth, other in above.items() if depth < int(level)}
            chain = [top, *above.values()]
            above[int(level)] = row
        row["chain"] = None if None in chain else tuple(other["part_number"] for other in chain)
        row["under"] = row["chain"][-1] if row["chain"] else row["parent"]
        row["over"] = chain[-1] if row["chain"] else parts.get(row["parent"], top)  # the assembly right above


def compare(sent_paths, import_path, sent_names, import_names):
    """The sent files and the import file, with every row in its group and with what changed between two partners."""
    if len({path.name for path in sent_paths}) < len(sent_paths):
        refuse("two of the sent files have the same name: rename one of them, so that every line can be found again")
    imported = read_file(import_path, import_names)
    numbers = {row["part_number"] for row in imported["rows"] if row["group"] == "added"}
    sent = [read_file(path, sent_names, numbers) for path in sent_paths]
    for columns in PASSES:  # each pass works on what the ones before left over
        for file in sent:
            both = [column for column in columns if column in file["known"] & imported["known"]]
            waiting = {}
            for row in [row for row in imported["rows"] if row["group"] == "added"]:
                waiting.setdefault(tuple(row[column] for column in both), []).append(row)
            for row in file["rows"]:
                key = tuple(row[column] for column in both)
                if row["group"] == "lost" and waiting.get(key) and None not in key:
                    pair(row, waiting[key].pop(0))
    # A part can come back under another number, and then a reference designator or a maker's number still shows it.
    all_sent = [row for file in sent for row in file["rows"]]
    here, there = only_once(all_sent), only_once(imported["rows"])
    for row in all_sent:
        shared = [cell for cell in row["cells"] if cell in here and cell in there and there[cell]["group"] == "added"]
        if row["group"] == "lost" and shared:
            row["tied_by"] = max(shared, key=len)
            pair(row, there[row["tied_by"]])
    for file in sent:
        file["nothing"] = not any(row["import_line"] or row["part_number"] in numbers for row in file["rows"])
    return sent, imported


def only_once(rows):
    """{cell: its row} for every cell with a letter and a digit in it that stands on only one row."""
    times = Counter(cell for row in rows for cell in set(row["cells"]))
    return {cell: row for row in rows for cell in row["cells"]
            if times[cell] == 1 and re.search("[A-Za-z]", cell) and re.search("[0-9]", cell)}


def pair(row, other):
    """Make two rows partners and note what changed. None means that a file does not say, and that is no change."""
    row["import_line"], other["changes"] = other["line"], []
    row["changes"] = [{"what": f"changed {word}", "sent": str(row[column]), "import": str(other[column])}
                      for word, column in CHANGES.items()
                      if None not in (row[column], other[column]) and row[column] != other[column]]
    row["group"] = other["group"] = "changed" if row["changes"] else "the same"


def differences(sent, imported):
    """One dict for every difference, with all columns of --out. A row that has no partner is a difference itself."""
    rows = [row for file in [*sent, imported] for row in file["rows"]]
    return [row | change for row in rows for change in row.get("changes", [{"what": row["group"]}])]


def count_lines(files):
    """{group: lines}. A line with several part numbers counts once, and as lost only if none of them has a partner."""
    return Counter(min((row["group"] for row in rows), key=GROUPS.index)
                   for file in files for _, rows in groupby(file["rows"], lambda row: row["line"]))


# Hundreds of lost rows can have one cause, and the assemblies above them show it better than a long list.
def incomplete(sent, imported):
    """How many assemblies arrived while a row right below them is lost, in how many places, and how many lost all."""
    rows = [row for file in sent for row in file["rows"]]
    # A parent column can name an assembly that has no row of its own, or several. Then its number shows if it arrived.
    there = {plain(row[key] or "").lstrip("0") for row in imported["rows"] for key in ("part_number", "under")}
    places = {(row["sent_file"], row["over"]["line"], row["under"]) for row in rows
              if row["group"] == "lost" and row["under"]
              and (row["over"]["import_line"] or not row["chain"] and plain(row["under"]).lstrip("0") in there)}
    assemblies = {part for _, _, part in places}
    filled = {part for row in rows if row["import_line"] for part in row["chain"] or [row["under"]]}
    return len(assemblies), len(places), len(assemblies - filled)


def total(files, part):
    """The quantity in all rows of a part. A text such as AR cannot be added up, so it stands behind the sum."""
    given = [row["quantity"] for file in files for row in file["rows"] if row["part_number"] == part]
    numbers = [quantity for quantity in given if isinstance(quantity, Decimal)]
    texts = sorted({quantity for quantity in given if isinstance(quantity, str)} - {""})
    return " + ".join([str(sum(numbers))] * bool(numbers or not given) + texts) or "no quantity"


def show(what, found, sent, imported):
    """At most 20 lines about one kind. A repeated change, such as AR to 0, is one line, like empty lines in a row."""
    groups, changed = {}, what.startswith("changed")
    for one in found:
        key = (one["sent"], one["import"]) if changed else one["block"] or len(groups)
        groups.setdefault(key, []).append(one)
    print(f"\n{what.capitalize()}: {len(found)}")
    for one, *others in list(groups.values())[:20]:
        part, under, old, new = one["part_number"], one["under"], one["sent"], one["import"]
        text = f"{one['sent_file'] or 'import'} line {one['line']}" + f", import line {one['import_line']}" * changed
        text += ": " + SAYS[what].format(
            part=f"{part} under {under}" if under else part, both=f"sent {old or 'blank'}, import {new or 'blank'}",
            alone=old or new or ("blank" if one["quantity"] == "" else "not known"),  # not known without its column
            all=f"All its rows: sent {total(sent, part)}, import {total([imported], part)}")
        text += f", both have {one['tied_by']}" * bool(one["tied_by"])
        like = "Empty lines right below it" if one["block"] else "Other rows with this change, of any part"
        text += f". {like}: {len(others)}, and --out FILE.csv names them all" * bool(others)
        print("  " + " ".join(text.split()))
    if len(groups) > 20:
        print(f"  and {sum(map(len, list(groups.values())[20:]))} more. --out FILE.csv gets all of them.")


# An answer that only the customer has should not cost anybody a second mail, so all questions are ready to send.
def questions(found):
    """The text for the customer, with one numbered sentence for every point that only the customer can explain."""
    start = "Could you help us with these points in your lists? In brackets you see how each line begins."
    asked = [ASKS[what].format(**one) for what in ASKS for one in found if one["what"] == what and one["ask"]]
    return [start] * bool(asked) + [f"{number}. {' '.join(text.split())}" for number, text in enumerate(asked, 1)]


def report(sent, imported, found):
    """Everything on the screen, and the exit code: 1 if there is something to look at, else 0."""
    flat = sum(not file["levels"] for file in sent)
    if flat and imported["levels"]:  # without this sentence, hundreds of rows can look lost although none is missing
        print(f"Careful: the import file has levels, and {flat} sent file{'s have' if flat > 1 else ' has'} none. "
              "An assembly that is used several times stands once in such a list and several times in the import file, "
              "so rows can be named as added or changed although nothing is wrong. If such a list also holds other "
              "versions, crossed-out lines or documents, their rows are named as lost although they do not belong in "
              "this import. The questions and the lines about files of which nothing was found still hold.")
    lost = Counter(one["sent_file"] for one in found if one["what"] == "lost")
    names = ", ".join(f"{name} ({rows})" for name, rows in lost.most_common())
    print(f"Rows lost: {lost.total()}" + f", from {names}" * (len(sent) > 1 and len(lost) > 0))
    assemblies, places, emptied = incomplete(sent, imported)
    if places:
        print(f"{assemblies} different assemblies" if assemblies > 1 else "1 assembly", "arrived incomplete, in",
              f"{places} place{'s' * (places > 1)}. {emptied} of them lost every part below them.")
    elif lost:
        print("No assembly that arrived is known to have lost rows.")
    unknown = {file["name"]: file["headings"] for file in sent if not file["columns"]["part_number"]}
    for file in [file for file in sent if file["nothing"]]:
        print(f"{file['name']}: nothing of it was found in the import file"
              + ", because no part number column was recognized in it" * (file["name"] in unknown))
    for side, files, left in ("Lines sent", sent, "lost"), ("Lines in the import file", [imported], "added"):
        lines = count_lines(files)
        groups = [f"{lines[group]} {group}" for group in ("the same", "changed", left, "no part number")]
        print(f"{side}: {sum(lines.values())} = {' + '.join(groups)}")
    print("\n=== How the files were read ===\nOnly the part number, quantity, revision and assembly above are "
          "compared, and no other column such as the unit or the description.")
    for file in [*sent, imported]:
        print(f"{file['name']}: {', '.join(file['taken'])}. Lines above the headings: {file['above']}")
        place = "depth" if file["columns"]["depth"] else "level"
        odd = {row["line"]: row[place] for row in file["rows"] if row["under"] is None and row["group"] not in ASKS}
        if odd and file["levels"]:  # otherwise a part that has moved to another assembly would pass in silence
            print(f"Not compared: the assembly above {len(odd)} of {file['lines']} lines in {file['name']}, because the"
                  f" {place} could not be read or leads to none, first on line {min(odd)} ({odd[min(odd)] or 'blank'})")
    for columns in ["quantity"], ["revision"], ["depth", "level", "parent"]:  # a parent cannot be named by hand
        without = [file["name"] for file in [*sent, imported] if not any(file["columns"][of] for of in columns)]
        if without:
            print(f"Not compared: no {' or '.join(columns[:2])} column was found in {', '.join(without)}. "
                  "If there is one, name it with --sent or --import.")
    print("\n=== To check on our side ===")
    for name, headings in unknown.items():  # a column that is named by hand has to be in every sent file
        print(f'\nNo part number column was recognized in {name}: {"compare it alone and " * (len(sent) > 1)}name it '
              f'with --sent "part_number=HEADING", where HEADING is one of {", ".join(headings)}')
    ours = [one for one in found if not (one["what"] in ASKS and one["ask"]) and one["sent_file"] not in unknown]
    for what in sorted({one["what"] for one in ours}, key=list(SAYS).index):
        show(what, [one for one in ours if one["what"] == what], sent, imported)
    rules, why, objected = objections(imported)
    print(f"\n{len(rules)} of 6 rules from ION's public manual apply to {imported['name']}, because it has {why}.")
    for what, lines in objected.items():
        print(f"  {what}: line {', '.join(map(str, lines[:5]))}" + f" and {len(lines) - 5} more" * (len(lines) > 5))
    print("The rules look only at the rows that are there, so a missing row can go unnoticed.")
    asked = questions(found)
    more = [f"and {len(asked[21:])} more. --questions FILE.txt gets all of them."] * bool(asked[21:])
    print("\n=== To ask the customer ===", *(asked[:21] or ["No question."]), *more, sep="\n  ")
    return 1 if found or objected else 0


def main():
    parser = argparse.ArgumentParser(description="Compare what a customer sent with the file that is to be imported.")
    parser.add_argument("sent_files", nargs="+", type=Path, metavar="SENT.csv")
    parser.add_argument("import_file", type=Path, metavar="IMPORT.csv")
    parser.add_argument("--sent", nargs="+", default=[], metavar="COLUMN=HEADING", help="columns of the sent files")
    parser.add_argument("--import", nargs="+", default=[], metavar="COLUMN=HEADING", dest="imported")
    parser.add_argument("--out", type=Path, metavar="FILE.csv", help="a table with every difference")
    parser.add_argument("--questions", type=Path, metavar="FILE.txt", help="the questions to the customer, for a mail")
    args = parser.parse_args()
    names = [dict(text.partition("=")[::2] for text in texts) for texts in (args.sent, args.imported)]
    if not {*names[0], *names[1]} <= {"part_number", "quantity", "revision", "depth", "level"}:
        refuse("--sent and --import take COLUMN=HEADING, and COLUMN is part_number, quantity, revision, depth or level")
    try:
        sent, imported = compare(args.sent_files, args.import_file, *names)
        found = differences(sent, imported)
        if args.out:
            with args.out.open("w", newline="", encoding="utf-8-sig") as file:
                csv.writer(file).writerows([COLUMNS, *([one[column] for column in COLUMNS] for one in found)])
        if args.questions:
            args.questions.write_text("\n".join([*questions(found), ""]), encoding="utf-8")
    except OSError as error:  # a file to read that is not there, or a folder to write into
        refuse(f"{error.filename} cannot be opened ({error.strerror}): check the name and the folder")
    return report(sent, imported, found)


if __name__ == "__main__":
    sys.exit(main())
