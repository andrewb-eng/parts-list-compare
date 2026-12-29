# The parts lists of a rover

These are the parts lists for the control board of the open-source rover of NASA's Jet Propulsion Laboratory. The files are unchanged.

- Repository: https://github.com/nasa-jpl/open-source-rover, folder `electrical/pcb/control_board/BOM`
- `now/`: commit `725d5b7e10a92ba8dc64480ce287313c68fa150f` of December 9, 2026 (UTC)
- `before/`: commit `300986dd937dbbd08acef2a35ed2d5d4626fb4b7` of the same day, 49 minutes earlier
- License: Apache License 2.0, in the file `LICENSE` as the project gives it. Copyright 2018 California Institute of Technology. Government Sponsorship Acknowledged.

Each folder has three lists:

- `bom_v2.0.3_board_ref_parts.csv`: the parts on the circuit board
- `bom_v2.0.3_other_parts.csv`: the other parts
- `digikey_bom_4-20-2023.csv`: the order list for Digi-Key, a seller of electronic parts

Two things are different between `before/` and `now/`. The project corrected one cell of the board list itself: the Digi-Key number of the part A37 was DC7G3HWA and is now 754-2186-ND. And the column Customer Reference of the order list now has the places on the board, such as U5 U6, where it had the names of the lines, such as A37.

Lists like these can differ from each other on purpose. Some parts are bought elsewhere, and more pieces can be ordered than the board needs. `compare.py` says where the lists differ and not which one is right.
