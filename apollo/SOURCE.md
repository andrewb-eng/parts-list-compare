# The Apollo Guidance Computer's parts lists

Public records of the Apollo guidance and navigation hardware, transcribed by the Virtual AGC project from scanned 1960s engineering drawings. License: CC0 1.0, stated in the project's `LICENSE.txt` and on its pages.

- Parts lists and the notes on their two layouts: https://github.com/virtualagc/virtualagc/tree/schematics/DrawingTree (branch `schematics`, commit `6d4825d48a3cae2cf8bf001c0e4bc853f4d44532`, 2025-02-23)
- Scanned sheet index, and what the drawing numbers mean: https://virtualagc.github.io/virtualagc/ElectroMechanical.html. That page gives 2003100-021 as a part number of the Block II Apollo Guidance Computer (AGC).

Fetched December 24 and 25, 2026. Code copied them and kept only letters, digits and plain punctuation:

- `lists/`: the 61 parts lists that version 021 of drawing 2003100 needs, one file per drawing, in the archive's own two layouts. The NOTE column (comments by the transcribers) is left out. There is no revision column in any of them, and the lists of materials on the scans that were opened have none either.
- `agc_drawings.csv`: for the drawing numbers in those lists that have a scan, the newest revision in the scan index and the title. Two of its 170 rows, 1010364 and 1010733, are drawings that no list names.

A part number is a drawing number and a version: 2003120-131 is version 131 of drawing 2003120. TBD stands where the original drawing gives no part number. Lists for at least seven assemblies are not in the archive in the version that this computer asks for.
