-- 10_quantity_to_quintal.sql
-- Rule Q1: the one unit for quantity in all clean data is the QUINTAL (1 Qtl = 100 kg). Source: BRD requirement R5.
-- Rule Q2: 1 Bag = 50 kg = 0.5 Qtl (BRD business rule 1).   1 Kg = 0.01 Qtl.
-- Rule Q3: a unit that is not Qtl, Bags or Kg stops the run with a message. No quantity is guessed.
-- This is the only place the conversion is written (BRD R10). Every later table calls this macro.

CREATE OR REPLACE MACRO qty_to_qtl(qty, unit) AS
    CASE lower(trim(unit))
        WHEN 'qtl'  THEN qty
        WHEN 'bags' THEN qty * 0.5
        WHEN 'kg'   THEN qty / 100.0
        ELSE error('Unknown quantity unit: ' || coalesce(unit, '(blank)'))
    END;

-- Clean quantity view. The raw QTY, UNIT and BAGS columns stay in raw_ledger only.
-- The only quantity column after this step is qty_qtl.
CREATE OR REPLACE VIEW stg_ledger_quantity AS
SELECT
    txn_no,
    qty_to_qtl(CAST(qty AS DOUBLE), unit) AS qty_qtl
FROM raw_ledger;
