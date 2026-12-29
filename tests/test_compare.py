"""Tests for the functions of compare.py and rules.py. All files in here are small invented examples."""
import sys

import pytest

from compare import (compare, count_lines, differences, incomplete, main, questions, read_file, read_table, report,
                     total)
from rules import objections


def write(folder, **texts):
    """Write invented examples and return their paths."""
    for name, text in texts.items():
        (folder / f"{name}.csv").write_bytes(text if isinstance(text, bytes) else text.encode())
    return [folder / f"{name}.csv" for name in texts]


def run(folder, imported, **sent):
    """The sent files, the import file and what is different between them."""
    files = compare(write(folder, **sent), *write(folder, imported=imported), {}, {})
    return *files, differences(*files)


@pytest.mark.parametrize("data", [
    "part no.;Qty\nØ4 PIN;2\n".encode("cp1252"), b"\xef\xbb\xbfPART_NO\tqty\r\n\xc3\x984 PIN\t2\r\n",
    'Pump, red, 2026\nPage 1, 2, 3\n\nPart No;Text;Qty\nØ4 PIN;"hard, 4 mm; 3/4"" tape";2\n'
    'NUT;M6, hard, new;1,5\nTAG;a, b;1,0\n'])
def test_tables_are_read_as_excel_saves_them(tmp_path, data):
    [path] = write(tmp_path, bill=data)
    row, *_ = read_file(path, {})["rows"]
    assert (row["part_number"], row["quantity"]) == ("Ø4 PIN", 2)
    assert read_table(path)[0][0] in ("part no.", "PART_NO", "Part No")  # without the byte order mark in front


def test_the_headings_are_the_line_with_the_most_usual_headings(tmp_path):
    title = "Part:,pump,Rev:,C\n" + "x\n" * 19  # it has two usual headings as well, but fewer cells
    [path] = write(tmp_path, bill=title + 'Item,Part Number,Text,Qty,Unit\n1,"SEAL\n7",ring,2,EA\n2,BOLT,M6,8,EA\n')
    headings, lines, above = read_table(path)
    assert headings == ["Item", "Part Number", "Text", "Qty", "Unit"] and above == 20
    assert [line for line, _ in lines] == [22, 24]  # the first cell with a line break takes two rows of the text


@pytest.mark.parametrize("data, sentence", [
    ("", "has no rows"), ("part,qty\n", "has no rows"), ("part,qty,qty\nA,1,1\n", "two columns called qty"),
    ("part,qty\nPIN, 4 MM,1\n", "more cells than headings on line 2"), (b"p\0a\0r\0t\0", "no plain text"),
    ('part,qty\nNUT,1\n"PIN,1\nBOLT,1\n', "from line 3 on")])
def test_a_file_that_cannot_be_used_gets_one_sentence(tmp_path, capsys, data, sentence):
    with pytest.raises(SystemExit) as stop:
        read_file(*write(tmp_path, bill=data), {})
    error = capsys.readouterr().err
    assert stop.value.code == 2 and sentence in error and "bill.csv" in error and error.count("\n") == 1


def test_part_numbers_are_found_by_what_the_import_file_has(tmp_path):
    [path] = write(tmp_path, sent="Next Assembly;Used On;Left;Right;Text\nP;P;S-1;S-9;S-1\nP;P;S-2;S-8;tape\n;;;;tag\n")
    file = read_file(path, {}, {"P", "S-1", "S-2", "S-9"})
    assert file["columns"]["part_number"] == ["Left", "Right"]  # at least half of the filled cells, and no parents
    assert [row["part_number"] for row in file["rows"]] == ["S-1", "S-9", "S-2", "S-8", ""]


def test_the_screen_says_which_columns_were_taken_and_how(tmp_path):
    [path] = write(tmp_path, bill="part,Part No,Qty,Net-Qty\nring,SEAL,9,2\n")
    taken = ["part_number = Part No (by heading)", "quantity = Net-Qty (by hand)"]
    assert read_file(path, {"quantity": "net qty"})["taken"] == taken


@pytest.mark.parametrize("table, chains", [
    ("depth,part\n1,PUMP\n2,BODY\n3,SEAL\n,TAG\n2,MOTOR\n",
     [("",), ("", "PUMP"), ("", "PUMP", "BODY"), None, ("", "PUMP")]),
    ("level,part\n1,PUMP\n1.10.1,SEAL\n1.10,BODY\n1.10,COPY\n1.3.1,TAG\n",
     [("",), ("", "PUMP", "BODY"), ("", "PUMP"), ("", "PUMP"), None]),
    ("level,part\n1,PUMP\n2,BODY\n2,MOTOR\n", [("",), ("", "PUMP"), ("", "PUMP")]),
    ("part\nPUMP\nBODY\n", [None, None])])
def test_every_row_gets_the_assemblies_above_it(tmp_path, table, chains):
    assert [row["chain"] for row in read_file(*write(tmp_path, bill=table), {})["rows"]] == chains


@pytest.mark.parametrize("head, cells, lines, first", [
    ("Level", ["1", ".2", "..3", "..3", ".2"], 4, "3 (.2)"), ("Depth", ["1", "2", "", "3", "2"], 1, "4 (blank)"),
    ("Depth", ["1.0", "2.0", "3.0", "3.0", "2.0"], 5, "2 (1.0)"),
    ("Level", ["1", "1.1", "1.10.1", "1.1.1", "1.2"], 1, "4 (1.10.1)")])
def test_an_odd_level_and_a_column_that_is_not_found_are_said(tmp_path, capsys, head, cells, lines, first):
    rows = zip(cells, ["PUMP,A", "BODY,B", "SEAL,A", "NUT,A", "MOTOR,C"])
    sent = f"{head},Part No,Rev,Menge\n" + "".join(f"{cell},{row},1\n" for cell, row in rows) + ",,,\n"
    tree = "depth,part,rev,qty\n1,PUMP,A,1\n2,BODY,B,1\n3,NUT,A,1\n2,MOTOR,C,1\n3,SEAL,A,1\n"  # the SEAL has moved
    assert report(*run(tmp_path, tree, sent=sent)) == 1
    assert [line for line in capsys.readouterr().out.splitlines() if line.startswith("Not compared")] == [
        f"Not compared: the assembly above {lines} of 6 lines in sent.csv, because the {head.lower()} could not be "
        f"read or leads to none, first on line {first}",
        "Not compared: no quantity column was found in sent.csv. If there is one, name it with --sent or --import."]


def test_two_rows_of_a_part_are_not_mixed_up(tmp_path):
    assert run(tmp_path, "part,qty\nBOLT,8\nBOLT,4\n", sent="part,qty\nBOLT,4\nBOLT,8\n")[2] == []


def test_a_part_in_other_capitals_is_the_same_part(tmp_path):
    [row] = run(tmp_path, "part,qty\nBOLT-M6,8\n", sent="part,qty\nbolt-m6,8\n")[2]
    assert (row["what"], row["sent"], row["import"]) == ("changed number", "bolt-m6", "BOLT-M6")


def test_a_cell_ties_two_rows_only_if_it_stands_once_on_each_side(tmp_path):
    sent = "part,qty,place,maker\nA-1,1,R1,X9\nB-1,1,R2 R3,X8\nC-1,1,R4,X7\n###,1,red,EA\n"
    imported = "part,qty,place,maker\nA-2,1,R1,\nB-2,1,R2 R3,X8\nC-2,1,R4,\nC-3,1,R4,\n***,1,red,EA\n"
    rows = [(row["what"], row["part_number"], row["tied_by"]) for row in run(tmp_path, imported, sent=sent)[2]]
    assert rows == [("changed number", "A-1", "R1"), ("changed number", "B-1", "R2 R3"), ("lost", "C-1", ""),
                    ("lost", "###", ""), ("added", "C-2", ""), ("added", "C-3", ""), ("added", "***", "")]


def test_every_sent_file_is_compared_on_the_columns_that_it_has(tmp_path):
    head = "depth,part,qty\n1,PUMP,1\n2,LEFT,1\n"
    sent, _, found = run(tmp_path, head + "2,RIGHT,1\n3,SEAL,2\n2,TAG,5\n2,TAG,1\n",
                         tree=head + "3,SEAL,2\n2,RIGHT,1\n3,SEAL,2\n", flat="part,qty\nTAG,1\nTAG,5\n")
    assert [(row["what"], row["under"], row["sent_line"]) for row in found] == [("lost", "LEFT", 4)]
    assert count_lines(sent) == {"the same": 6, "lost": 1}


def test_an_empty_cell_is_a_question_if_seven_of_ten_are_filled(tmp_path):
    sent, _, found = run(tmp_path, "part\nA\nB\nC\nD\nA\nB\nD\nA\n", sent="-1;-2;-3;-4\nA;B;C;D\nA;B;;D\nA;;;D\n")
    assert [(row["what"], row["sent_line"], row["sent"]) for row in found] == [("empty cell", 3, "-3"), ("lost", 4, "")]
    assert count_lines(sent) == {"the same": 3}  # one part of line 4 has arrived, so the line itself is not lost


def test_the_screen_adds_up_shortens_and_counts(tmp_path, capsys):
    parts = "".join(f"P-{number},AR\n" for number in range(25))
    lost = "BOLT,4\nBOLT,4\nSEAL,AR\nSEAL,2\n" + "".join(f"Q-{number},1\n" for number in range(23))
    files = run(tmp_path, "part,qty\nBOLT,8\n" + parts.replace("AR", "0"), sent="part,qty\n" + lost + parts)
    assert report(*files) == 1
    screen = capsys.readouterr().out
    assert "BOLT, quantity: sent 4, import 8. All its rows: sent 8, import 8" in screen
    assert ("P-0, quantity: sent AR, import 0. All its rows: sent AR, import 0. Other rows with this change, of any "
            "part: 24, and --out FILE.csv names them all\n") in screen
    assert "Lost: 26" in screen and "  and 6 more. --out FILE.csv gets all of them." in screen
    assert "Lines sent: 52 = 0 the same + 26 changed + 26 lost + 0 no part number" in screen
    assert [total(files[0], part) for part in ("SEAL", "BOLT", "NUT")] == ["2 + AR", "8", "0"]


def test_every_difference_has_its_words_on_the_screen(tmp_path, capsys):
    sent = "depth,part,rev,qty\n1,PUMP,A,1\n2,BODY,,1\n3,NUT,A,4\n2,RING,A,\n"
    report(*run(tmp_path, "depth,part,rev,qty\n1,PUMP,,1\n2,BODY,A,1\n2,NUT,A,4\n2,TAG,A,3\n", sent=sent))
    ours = capsys.readouterr().out.split("=== To check on our side ===")[1].splitlines()
    assert [line for line in ours if " line " in line][:5] == [
        "  sent.csv line 5: RING under PUMP, quantity blank. All its rows: sent no quantity, import 0",
        "  import line 5: TAG under PUMP, quantity 3. All its rows: sent 0, import 3",
        "  sent.csv line 2, import line 2: PUMP, revision: sent A, import blank",
        "  sent.csv line 3, import line 3: BODY under PUMP, revision: sent blank, import A",
        "  sent.csv line 4, import line 4: NUT under BODY, assembly: sent BODY, import PUMP"]


@pytest.mark.parametrize("sent, imported, counts", [
    # BODY loses all in two places, MOTOR keeps the NUT of its lost PIN, and SEAL does not count: it is lost itself.
    ("depth,part\n1,PUMP\n2,BODY\n3,SEAL\n4,RING\n2,BODY\n3,SEAL\n4,RING\n2,MOTOR\n3,PIN\n4,NUT\n",
     "depth,part\n1,PUMP\n2,BODY\n2,BODY\n2,MOTOR\n3,NUT\n", (2, 3, 1)),
    # BODY keeps its SEAL in the first place, loses it in the second one, and in the third one it is lost itself.
    ("level,part\n1,PUMP\n1.1,BODY\n1.1.1,SEAL\n1.2,MOTOR\n1.2.1,BODY\n1.2.1.1,SEAL\n1.3,BODY\n1.3.1,SEAL\n",
     "level,part\n1,PUMP\n1.1,BODY\n1.1.1,SEAL\n1.2,MOTOR\n1.2.1,BODY\n", (2, 2, 0)),
    # In a table with a parent column, the assembly at the top has no row of its own.
    ("parent,part\nPUMP,BODY\nPUMP,TAG\nBODY,SEAL\nTAG,PIN\n", "depth,part\n1,PUMP\n1,BODY\n", (2, 2, 1)),
    # Such an assembly counts only if the import file has it, as a part like PUMP above or as a parent like LEFT.
    ("parent,part\n007-left,A-1\n007-left,A-2\nRIGHT,B-1\n", "parent,part\n7-LEFT,A-1\n", (1, 1, 0)),
    # BODY has come back as CASE, and only its own row shows that.
    ("parent,part,maker\nPUMP,BODY,X9\nBODY,SEAL,X8\n", "parent,part,maker\nPUMP,CASE,X9\n", (1, 1, 1)),
    # The first of the two rows of BODY is lost, but the other one has arrived, and so BODY counts like PUMP.
    ("parent,part\nPUMP,BODY\nPUMP,NUT\nMOTOR,BODY\nBODY,SEAL\n", "parent,part\nPUMP,NUT\nMOTOR,BODY\n", (2, 2, 1)),
    ("part\nBODY\nSEAL\n", "part\nBODY\n", (0, 0, 0))])
def test_assemblies_that_lost_rows_are_counted_by_number_and_by_place(tmp_path, sent, imported, counts):
    assert incomplete(*run(tmp_path, imported, sent=sent)[:2]) == counts


def test_the_result_starts_with_a_summary_that_names_the_files_with_losses(tmp_path, capsys):
    tree = "depth,part\n1,PUMP\n2,BODY\n"
    report(*run(tmp_path, tree + "2,NUT\n", flat="part\nTAG\n", whole="part\nNUT\n", tree=tree + "3,SEAL\n3,PIN\n"))
    assert capsys.readouterr().out.splitlines()[1:4] == [  # below the warning of the next test
        "Rows lost: 3, from tree.csv (2), flat.csv (1)",
        "1 assembly arrived incomplete, in 1 place. 1 of them lost every part below them.",
        "flat.csv: nothing of it was found in the import file"]
    report(*run(tmp_path, "part\nTAG\nNUT\n", flat="part\nTAG\n", whole="part\nNUT\n"))
    assert capsys.readouterr().out.startswith("Rows lost: 0\nLines sent: 2 = 2 the same")
    report(*run(tmp_path, "parent,part\nLEFT,A-1\n", sent="parent,part\nLEFT,A-1\nRIGHT,B-1\nRIGHT,B-2\n"))
    assert "Rows lost: 2\nNo assembly that arrived is known to have lost rows.\n" in capsys.readouterr().out


@pytest.mark.parametrize("imported, sent, none", [
    ("depth,part\n1,PUMP\n", {"flat": "part\nPUMP\n"}, "1 sent file has none"),
    # A parent column has no levels either, but a level column has them, also next to files without any.
    ("level,part\n1,PUMP\n", {"flat": "part,text\nPUMP,\n,tape\n", "used": "used on,part\nPUMP,NUT\n",
                               "tree": "level,part\n1,PUMP\n"}, "2 sent files have none"),
    ("level,part\n1,PUMP\n", {"tree": "depth,part\n1,PUMP\n"}, ""),
    ("used on,part\nPUMP,NUT\n", {"flat": "part\nNUT\n", "tree": "depth,part\n1,PUMP\n"}, "")])
def test_sent_files_without_levels_get_a_warning_before_every_count(tmp_path, capsys, imported, sent, none):
    files = run(tmp_path, imported, **sent)
    report(*files)
    warning = (f"Careful: the import file has levels, and {none}. An assembly that is used several times stands once "
               "in such a list and several times in the import file, so rows can be named as added or changed although "
               "nothing is wrong. If such a list also holds other versions, crossed-out lines or documents, their rows "
               "are named as lost although they do not belong in this import. The questions and the lines about files "
               "of which nothing was found still hold.\n") * bool(none)
    screen = capsys.readouterr().out
    assert screen.startswith(warning + "Rows lost: ") and screen.count("Careful") == bool(none)
    assert len(questions(files[2])) == 2 * ("used" in sent) and "Careful" not in " ".join(questions(files[2]))


def test_only_what_the_customer_knows_becomes_a_question(tmp_path, capsys, monkeypatch):
    asked = tmp_path / "questions.txt"
    files = write(tmp_path, bill="Part no.;Text\nSEAL;ring\nBOLT;M6\ntbd;\"Paint,\nred\"\n" + ";tape\n" * 24,
                  imported="part,text\nSEAL,ring\n,glue\n")
    monkeypatch.setattr(sys, "argv", ["compare.py", *map(str, files), "--questions", str(asked)])
    assert main() == 1
    assert questions([]) == []
    ours, customer = capsys.readouterr().out.split("=== To ask the customer ===\n")
    assert "Lost: 1\n  bill.csv line 3: BOLT" in ours and "No part number: 1\n  import line 3: glue" in ours
    text = asked.read_text(encoding="utf-8").splitlines()
    assert text[1] == ("1. In line 4 of bill.csv (tbd, Paint, red) we did not find a part number: "
                       "could you tell us which one belongs there, or is it meant to have none?")
    assert len(text) == 26 and "25. In line 29 of bill.csv (tape)" in text[25]
    assert customer.splitlines() == [f"  {line}" for line in [
        *text[:21], "and 5 more. --questions FILE.txt gets all of them."]]


def test_empty_lines_stand_together_on_our_side(tmp_path, capsys):
    files = run(tmp_path, "part\nSEAL\nBOLT\nNUT\n\n\n", sent="part,text\nSEAL,\n,\nBOLT,\n" + ",\n" * 40)
    assert report(*files) == 1 and questions(files[2]) == []
    screen = capsys.readouterr().out
    assert "Lines sent: 43 = 2 the same + 0 changed + 0 lost + 41 no part number" in screen
    assert "No part number: 43\n  sent.csv line 3: an empty line\n  sent.csv line 5: an empty line. " in screen
    assert "Empty lines right below it: 39, and --out FILE.csv names them all\n  import line 5: an empty line" in screen


def test_a_column_that_we_did_not_recognize_is_no_question_to_the_customer(tmp_path, capsys):
    sent = "Item Number,Description,Qty\nPUMP-100,pump,1\nHOUSING-10,housing,1\nK-1,,1\nK-2,,1\n,,\nK-3,,1\n"
    files = run(tmp_path, "part,qty\nPUMP-100,1\nHOUSING-10,1\n", sent=sent)
    report(*files)
    summary, ours = capsys.readouterr().out.split("=== To check on our side ===")
    assert "nothing of it was found in the import file, because no part number column was recognized in it\n" in summary
    assert ('No part number column was recognized in sent.csv: name it with --sent "part_number=HEADING", where '
            "HEADING is one of Item Number, Description, Qty\n") in ours and "sent.csv line" not in ours
    assert questions(files[2]) == []
    assert [row["sent_line"] for row in files[2] if row["sent_file"]] == [2, 3, 4, 5, 6, 7]  # --out still gets them
    report(*run(tmp_path, "part,qty\nPUMP-100,1\nHOUSING-10,1\n", sent=sent, other="part\nPUMP-100\n"))
    assert "recognized in sent.csv: compare it alone and name it with --sent" in capsys.readouterr().out


@pytest.mark.parametrize("option", ["--out", "--questions"])
def test_a_folder_that_does_not_exist_gets_one_sentence(tmp_path, capsys, monkeypatch, option):
    files = write(tmp_path, sent="part\nSEAL\n", imported="part\nSEAL\n")
    monkeypatch.setattr(sys, "argv", ["compare.py", *map(str, files), option, str(tmp_path / "nowhere/result.x")])
    with pytest.raises(SystemExit) as stop:
        main()
    error = capsys.readouterr().err
    assert stop.value.code == 2 and "nowhere/result.x cannot be opened" in error and error.count("\n") == 1


def test_the_screen_says_what_is_not_compared(tmp_path, capsys):
    assert report(*run(tmp_path, "part,qty,unit\nWIRE,100,M\n", sent="parent,part,qty,unit\nREEL,WIRE,100,FT\n")) == 0
    screen = capsys.readouterr().out
    assert ("Only the part number, quantity, revision and assembly above are compared, and no other column such as the "
            "unit or the description.\n") in screen
    assert [line.split(". ")[0] for line in screen.splitlines() if line.startswith("Not compared")] == [
        "Not compared: no revision column was found in sent.csv, imported.csv",
        "Not compared: no depth or level column was found in imported.csv"]  # a parent column says the assembly as well


@pytest.mark.parametrize("place, cells, said", [
    ("depth", ["1,P,A,1,Q[A];R[-]", "2,Q,A,0.5,", "2,R,A,0,"], {}),
    ("depth", ["1,P,,1,", "2,,A,1,"], {"revision is empty": [2], "part_number is empty": [3]}),
    ("depth", ["1,P,A,AR,"], {"quantity is AR, not a number": [2]}),
    ("depth", ["1,P,A,1,", "3,Q,A,1,"], {"depth 3 comes right after depth 1": [3]}),
    ("depth", ["x,P,A,1,"], {"depth is x, not a whole number from 1": [2]}),
    ("level", ["1,P,A,1,", "1.1,Q,A,1,", "1.1,R,A,1,"], {"level 1.1 is on more than one row": [3, 4]}),
    ("level", ["1,P,A,1,", "1.10.1,Q,A,1,"], {"level 1.10 is missing, and there are rows below it": [3]}),
    ("depth", ["1,P,A,1,Q[A];R"], {"substitute R is not written as part_number[revision]": [2]})])
def test_the_six_rules(tmp_path, place, cells, said):
    text = "\n".join([f"{place},part_number,revision,quantity,substitutes", *cells])
    rules, _, objected = objections(read_file(*write(tmp_path, bill=text), {}))
    assert objected == said and len(rules) == {"depth": 4, "level": 5}[place]
