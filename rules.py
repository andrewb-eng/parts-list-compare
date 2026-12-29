"""Six rules from ION's public manual, as a first check of an import file. They look only at the
rows that are there, so a missing row can go unnoticed.

Words in quotes are from https://docs.firstresonance.io, December 2026: the pages ion-importers and mbom-imports, and
editing-build-requirements for quantity 0. This is not ION, and no file was tried on ION."""
import re
from collections import Counter


# "Imports are all-or-nothing", and the manual wants a part number and a revision on every row.
def empty_cells(rows):
    for column in ("part_number", "revision"):
        yield from ((row, f"{column} is empty") for row in rows if not row[column])


# "How many of this part are needed in the parent assembly" is a number, and as required (AR) is "quantity 0".
def quantities(rows):
    for row in rows:
        if not re.fullmatch(r"[0-9]+(\.[0-9]+)?", str(row["quantity"])):
            yield row, f"quantity is {row['quantity'] or 'empty'}, not a number"


# "The top-level assembly is depth 1, its direct components are depth 2", so after a jump an assembly is missing.
def depth_steps(rows):
    above = 0
    for row in rows:
        if not re.fullmatch("[1-9][0-9]*", row["depth"]):
            yield row, f"depth is {row['depth'] or 'empty'}, not a whole number from 1"
            continue
        if int(row["depth"]) > above + 1:
            yield row, f"depth {row['depth']} comes right after depth {above}"
        above = int(row["depth"])


# "Spreadsheet software often rewrites a level of 1.10 as 1.1, which collides with the row that is already 1.1."
def repeated_levels(rows):
    times = Counter(row["level"] for row in rows)
    for row in rows:
        if times[row["level"]] > 1:
            hint = " (if these are depths, name the column depth)" if row["level"].isdigit() else ""
            yield row, f"level {row['level']} is on more than one row{hint}"


# A level names the assembly that a row belongs to, so that assembly has to be in the file too.
def missing_parents(rows):
    levels = {row["level"] for row in rows}
    for row in rows:
        parent = row["level"].rpartition(".")[0]
        if not re.fullmatch(r"[0-9]+(\.[0-9]+)*", row["level"]):
            yield row, f"level is {row['level'] or 'empty'}, not written like 1 or 1.10.2"
        elif parent and parent not in levels:
            yield row, f"level {parent} is missing, and there are rows below it"


# "Alternative parts, formatted as part_number[revision];part_number[revision]."
def substitutes(rows):
    for row in rows:
        for part in row["substitutes"].split(";") if row["substitutes"] else []:
            if not re.fullmatch(r"[^\[\]]+\[[^\[\]]+\]", part):
                yield row, f"substitute {part or 'after the last semicolon'} is not written as part_number[revision]"


def objections(file):
    """The rules that apply to a file, why, and {what they object to: the lines where it is}."""
    reads = {empty_cells: ["part_number", "revision"], quantities: ["quantity"], depth_steps: ["depth"],
             repeated_levels: ["level"], missing_parents: ["level"], substitutes: ["substitutes"]}
    has, found = [column for column, headings in file["columns"].items() if headings], {}
    if "depth" not in has and "level" not in has:
        return [], "no depth or level column and so is not in the layout of ION's import", found
    rules = [rule for rule in reads if set(reads[rule]) <= set(has)]
    for rule in rules:
        for row, what in rule(file["rows"]):
            found.setdefault(what, []).append(row["line"])
    return rules, f"the columns {', '.join(has)}", found
