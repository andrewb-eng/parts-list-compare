# Compare a customer's parts list with your import file

This tool shows which rows of a customer's parts list were lost, added or changed in your import file, before you import it into ION, First Resonance's manufacturing software.

## A request for nine rows

Say a customer asks you to add nine missing rows to one assembly. Comparing everything they sent with the import file shows this:

![Nine rows are missing from one assembly, and 558 of 1,141 from the whole file.](picture.png)

In total, 558 of 1,141 rows are missing, and 28 different assemblies are empty. Some of them are used several times, so this affects 42 places.

All this has one cause. Six of the 61 parts lists keep the part number in another column, and the script that makes the import file only looks in the usual one. The fix is that the script reads that column too. This brings back all 558 rows, so nobody adds rows by hand.

The lists are real, from the Apollo Guidance Computer. I made up the request and broke the script on purpose as a test.

## Try it

You need Python 3.11 or later, and pytest only for `make test`.

```bash
make demo
```

This writes the complete parts list to `out/sent.csv` and the incomplete import file to `out/import_shortcut.csv`. Now compare them:

```bash
python3 compare.py out/sent.csv out/import_shortcut.csv
```

The output begins with:

```text
Rows lost: 558
28 different assemblies arrived incomplete, in 42 places. 28 of them lost every part below them.
```

For your own files, put the import file last:

```bash
python3 compare.py SENT.csv IMPORT.csv --out DIFFERENCES.csv --questions QUESTIONS.txt
```

## What comes out

Lost, added and changed rows are ours to check, because we made the import file. A row without a part number in the customer's list becomes a question to them.

In this example from NASA JPL's open-source rover, an order list stands in for the import file. `--sent` names the columns to use.

```bash
python3 compare.py rover/now/bom_v2.0.3_board_ref_parts.csv rover/now/bom_v2.0.3_other_parts.csv rover/now/digikey_bom_4-20-2023.csv --sent "part_number=Digi-Key Part" "quantity=Number to Order"
```

Among other lines, it prints:

```text
=== To check on our side ===
  bom_v2.0.3_board_ref_parts.csv line 31, import line 23: sent CF14JT68R0CT-ND, import CF18JT68R0CT-ND, both have R18 R19 R20 R22 R23 R24
=== To ask the customer ===
  1. In line 9 of bom_v2.0.3_board_ref_parts.csv (A8, J1 J5, male power header) we did not find a part number: could you tell us which one belongs there, or is it meant to have none?
```

The files give different part numbers for the same six resistors. This can be on purpose, so the tool only reports it.

## What it cannot do

- I have never run it in ION or tried it on a customer's file.
- It does not know which file is right.
- It reads only CSV, no drawings or Excel workbooks.
- It compares only the part number, quantity, revision and assembly.
- It can name rows as lost that do not belong in the import, such as lines crossed out in the customer's list. When I compare the 61 single Apollo lists with the joined file `out/sent.csv`, it names 385 rows as lost although none is missing, and 180 of them are crossed out.
- If both files are in one system that has a compare button, use that.

## How it was made

AI coding agents wrote the code under my direction. The Apollo lists come from the [Virtual AGC project](apollo/SOURCE.md) (CC0 1.0), the rover lists from [NASA JPL's open-source rover](rover/SOURCE.md) (Apache License 2.0).
