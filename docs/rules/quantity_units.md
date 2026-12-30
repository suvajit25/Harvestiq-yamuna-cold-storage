# Quantity unit rule

**Unit of quantity in all clean data: quintal (Qtl), 100 kg.** Source: client requirements, R5.

| Unit in the files | Raw lines | Conversion to quintal | Source |
| --- | --- | --- | --- |
| Qtl | 737 | quantity as is | |
| Bags | 1,481 | quantity x 0.5 (1 bag = 50 kg) | Business rule 1 |
| Kg | 263 | quantity / 100 | 1 quintal = 100 kg |
| Tonne | 0 | not present; a tonne would stop the run with a message | |

Counts are raw lines in the twelve files, before duplicates and test lines are set aside.

- The conversion is written once, as the macro `qty_to_qtl` in `sql/10_quantity_to_quintal.sql`. Every later table calls it (BRD R10).
- A unit that is not Qtl, Bags or Kg stops the run with the message "Unknown quantity unit: <unit>". No quantity is guessed.
- Clean tables hold one quantity column, `qty_qtl`. The raw QTY, UNIT and BAGS columns stay in `raw_ledger`.
- Bags are derived only in the marts (`qty_qtl x 2`), for the chamber cost.
- Tests: `tests/test_quantity_units.py`.

# Farmer code rule

- A farmer with a ledger code (F1000 to F1419) keeps it.
- A line with a blank code takes an existing code only when its name and mobile match exactly one existing code.
- Otherwise it gets a generated code F9001 upwards, one per distinct name and mobile, in order of first appearance.
- Names, mobile numbers and villages stay in the raw files. Tests: `tests/test_farmer_codes.py`, `tests/test_no_personal_data.py`. Check: `python scripts/check_no_personal_data.py RAW_DIR OUTPUT_DIR LOG_DIR .`
