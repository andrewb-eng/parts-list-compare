"""Tests for trials.py with small invented examples, and for the README, whose example and counts have to be real."""
import csv
import json
import re
import shlex
import subprocess
import sys
from pathlib import Path

from trials import LISTS, join, read_list, read_table, write_bill

DEMO = Path(__file__).parent.parent


def test_both_layouts_give_the_same_rows_and_the_bad_line_loses_one_of_them(tmp_path):
    usual, other = tmp_path / "2000001A.csv", tmp_path / "2000001B.csv"
    usual.write_text("-1\t-21\tDRAWING\tSTRIKE\n4\t\t1000009\t\nAR\t1\t2000002\t\n1\t1\t1000007\tX\n")
    other.write_text("QTY\t-1\t-21\tSTRIKE\n4\t1000009\tX\t\nAR\t2000002\t2000002,1\t\n1\t1000007\t\tX\n")
    rows = {"2000001-001": [("2000002", "AR"), ("1000009", "4")], "2000001-021": [("2000002", "1")]}
    assert read_list(usual, False) == read_list(other, False) == read_list(usual, True) == rows
    assert read_list(other, True) == {"2000001-001": [], "2000001-021": []}


def test_the_rows_of_an_assembly_stand_right_below_it():
    lists = {"A": [("B", "2"), ("C OR D", "1")], "B": [("E", "4")], "C": [("F", "1")]}
    assert join(lists, "A", 2) == [(2, "B", "2"), (3, "E", "4"), (2, "C OR D", "1"), (3, "F", "1")]


def test_the_readme_shows_real_output_and_only_real_counts(tmp_path):
    (DEMO / "out").mkdir(exist_ok=True)
    write_bill(DEMO / "out/sent.csv", False)
    write_bill(DEMO / "out/import_shortcut.csv", True)
    text = (DEMO / "README.md").read_text(encoding="utf-8")
    prose = "".join(text.split("```")[::2])
    assert text.count("```") == 2 * len(re.findall(r"```(?:bash|text)\n", text))  # every block is checked below
    own_files = "python3 compare.py SENT.csv IMPORT.csv --out DIFFERENCES.csv --questions QUESTIONS.txt"
    commands = [one for one in re.findall(r"```bash\n(.*?)\n```", text, re.S) if one not in ("make demo", own_files)]
    for command, shown in zip(commands, re.findall(r"```text\n(.*?)```", text, re.S), strict=True):
        done = subprocess.run([sys.executable, *shlex.split(command)[1:]], cwd=DEMO, capture_output=True, text=True)
        assert set(shown.splitlines()) <= {"", *done.stdout.splitlines()} and "Careful" not in done.stdout
    # The rows that the 61 single lists seem to lose, and how many of them are crossed out, are not in the results.
    out, asked = tmp_path / "out.csv", tmp_path / "asked.txt"
    done = subprocess.run([sys.executable, "compare.py", *LISTS, "out/sent.csv", "--out", out, "--questions", asked],
                          cwd=DEMO, capture_output=True, text=True)
    assert done.stdout.startswith("Careful: the import file has levels, and 61 sent files have none. ")
    assert "Careful" not in asked.read_text(encoding="utf-8")
    struck = {(path.name, str(line)) for path in LISTS for line, cells in read_table(path)[1] if cells.get("STRIKE")}
    found = csv.DictReader(out.read_text(encoding="utf-8-sig").splitlines())
    lost = [(one["sent_file"], one["sent_line"]) in struck for one in found if one["what"] == "lost"]
    example = f"it names {len(lost)} rows as lost although none is missing, and {sum(lost)} of them are crossed out"
    assert f"\nRows lost: {len(lost)}, from " in done.stdout and prose.count(example) == 1
    # Every number of the prose, in its order. A 29 for the 28 would be wrong, although 29 is in the results as well.
    results = json.loads((DEMO / "results.json").read_text())
    missing, sent, empty, places, other_layout, lists = [results["apollo_" + name] for name in (
        "rows_lost", "rows_sent", "assemblies_empty", "assembly_places_that_lost_rows", "lists_other_layout", "lists")]
    nine = len(read_list(DEMO / "apollo/lists/2003120F.csv", False)["2003120-131"])  # the assembly in the picture
    resistors = len(re.search("both have (.*)", shown)[1].split())
    digits = re.sub(r"(?i)\b(six|nine)\b", lambda word: {"six": "6", "nine": "9"}[word[0].lower()], prose)
    counts = [int(count.replace(",", "")) for count in re.findall(r"(?<![\w.])\d[\d,]*\b(?!\.\d)", digits)]
    assert counts == [nine, nine, nine, missing, sent, missing, sent, empty, places, other_layout, lists, missing,
                      resistors, lists, len(lost), sum(lost)]
    assert re.findall(r"\d+\.\d+", prose) == ["3.11", "1.0", "2.0"]  # of Python and of the two licenses
    assert "It compares only the part number, quantity, revision and assembly." in prose
