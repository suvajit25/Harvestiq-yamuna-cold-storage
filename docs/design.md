# HarvestIQ Design Document: Yamuna Cold Storage (Release 1.0)

Dec 18, 2026 · Project team: Sarthak Rane, Suvajit Palta, Mandeep Kaur, Rudraksh Bhadane.

**Unit of quantity: quintal (Qtl, 100 kg)**, as the client's requirements state (R5). Other units found in the twelve monthly files, in raw lines: Bags (1,481 lines; 1 bag = 50 kg = 0.5 quintal) and Kg (263 lines; 1 kg = 0.01 quintal). Quintal itself is used on 737 lines. No tonnes appear. The conversion is written once, in `sql/10_quantity_to_quintal.sql`; the rule is in `docs/rules/quantity_units.md`.

## 1. Summary for the client

This document sets out how we will answer one question for Yamuna Cold Storage: was buying and storing potato last year worth it? We ask for the Director’s written approval before the build goes past the first slice (all twelve files loaded with counts reconciled, plus one month of public prices, due 22 December 2026).

- **Data:** 2,481 ledger rows in twelve monthly files (December 2025 to November 2026), joined to daily Agra and Farrukhabad potato prices from Agmarknet.
- **Every row accounted for:** each row ends as loaded, loaded with a stated correction, or set aside with a reason. From a first pass over the files we expect to set aside 63 rows (49 exact duplicates and 14 test entries) and load 2,418.
- **Result of storing:** per lot, sale value less the purchase value of the quantity sold, less storage loss (weight loss and bags written off from remarks), less chamber cost of Rs 28 per bag per month (March to November), shown month by month. The formula is in section 9.
- **Buying and selling against the mandi:** every purchase and sale is compared with the Agra price on its day by size (Gulla with the maximum, Medium with the modal, Kirri with the minimum).
- **Main risks:** unclear size and variety labels, amounts that do not match quantity times rate, and market data gaps (section 11).
- **Still needs your answer:** the opening stock at 1 December 2025 per chamber, and the other open points in section 12 (for example "Seed size" and Azadpur sales).
- **Until you approve:** only the first slice is built (12 files loaded and reconciled, plus one month of public prices). Nothing else is started until your written approval.

## 2. Scope and the question we answer

Release 1.0 gives one true, checked picture of the past year; it does not forecast. The owners need it before deciding in March 2027 how much potato to buy.

| In scope | Out of scope |
| --- | --- |
| Twelve monthly ledger files, December 2025 to November 2026 | Rent from farmers who store their own potato (separate register) |
| Agmarknet daily prices and arrivals, potato, Agra and Farrukhabad | Loans to farmers against stored stock (agreed 11 December) |
| Clean tables, measures, storage result | Forecasting prices or arrivals (Release 2.0) |
| Streamlit dashboard, findings report (six pages at most), data quality note |  |

The users are the two owners (dashboard, findings), the munim (data quality, payments) and the store manager (storage loss).

## 3. What we found in the ledger files

The files hold 2,481 rows and match the count in the requirements document. A first pass, before any cleaning, shows the problems below. Counts are from the raw files; the final counts will appear in the data quality note.

| Column | What we saw | Rows | Proposed handling |
| --- | --- | --- | --- |
| TXN\_DATE | Five formats (2026-03-03, 27-03-2026, 27/03/26, 31-Mar-26, 3-Mar-26). All parse; all fall in the month of their file | 2,481 | Parse by pattern into one date; day-first |
| TYPE | Kharid, Purchase, PUR (1,767); Bikri, Sale, Nikasi-Sale (714) | 2,481 | Map to purchase or sale |
| VARIETY | 11 spellings of 4 varieties; "3797?" | 213 with "3797?" | Map spellings; "3797?" is treated as 3797 and every such row is flagged (client decision) |
| GRADE | 11 spellings; “Large”, “Mid” and “Seed size” are not in the agreed list | 213 “Seed size” | Map to Gulla, Medium or Kirri; “Seed size” held back for a decision |
| QTY, UNIT, BAGS | Bags 1,481, Qtl 737, Kg 263; BAGS blank on 1,182 rows and different from QTY on 520 of 992 bag rows | all | Convert QTY by UNIT to quintal; BAGS used only as a cross-check |
| RATE | Under 100 on 559 rows (per kg); otherwise per quintal | all | Rate under 100 is per kg, multiplied by 100 |
| AMOUNT | Matches quantity times rate within 2% on 2,379 rows; the rest are off by about 10% or by a factor of 10 | 87 (after test rows) | Keep as received, flag, report the difference |
| PAY\_DATE | Blank on 189 rows; impossible dates such as 2026-01-32 on 106; before the transaction date on 16 | 311 | Invalid dates become empty with a flag; delay not computed for them |
| PARTY\_CODE | Blank on 80 rows (63 purchases, 17 sales). Buyer codes T1 to T5 do not line up with buyer names: every buyer name appears under every code | 80 | Fill a blank farmer code only when name and mobile match exactly one existing code (57 of 63 purchase lines); otherwise make a new code F9001 upwards (6 lines); key buyers by normalised name (client decision) |
| MARKET | Sales: Agra, AGRA, Agra Mandi (338), Direct (124), Azadpur (133), Farrukhabad (119); purchases: Gate or blank | all | Map spellings; Direct is compared with Agra (client decision); Azadpur needs a decision |
| CHAMBER | 1, 2, 3, 4, Ch-2, IV, blank | 355 blank | Map Ch-2 to 2 and IV to 4 (client confirmed); blank stays unknown |
| Duplicates | Exact copies of another row | 49 | Set aside, listed |
| Test rows | Party named Test, Demo or test entry, quantity 1 | 15 (14 after duplicates) | Set aside, listed |

Several things do not fit the background in the requirements document: purchases occur in every month (91 to 191 rows a month, not only February and March), and sales occur from December, not only from June. We ask in section 12 whether every row is own-account trade.

## 4. Data flow

- **Input files:** 12 monthly ledger CSVs (Dec 2025 to Nov 2026, 2,481 rows), the opening stock at 1 December 2025 per chamber (from the client), and Agmarknet daily potato prices for Agra and Farrukhabad.
- **Cleaning steps:** load as received; set aside exact duplicates and test rows; standardise dates, spellings and units (quintal); flag amount and payment-date problems; replace farmer names with codes.
- **Output tables:** ledger_disposition, fact_transaction, fact_opening_stock, dimension tables (farmer code, buyer, chamber, market, calendar), fact_public_price, and the marts for price gap, stock, storage result and payment delay.

One command runs the whole chain below, from the files as received to the dashboard, and gives the same tables every time.

```mermaid
flowchart LR
    A[Ledger files<br/>12 monthly CSVs, as received] --> B[Load<br/>raw tables, nothing edited]
    B --> C[Validate<br/>loaded, corrected, set aside]
    D[Agmarknet files<br/>Agra, Farrukhabad, raw] --> E[Daily price table<br/>one row per market and day]
    C --> F[Clean tables<br/>documented SQL, codes only]
    E --> F
    F --> G[Measures<br/>each defined once]
    G --> H[Dashboard and report<br/>plus data quality note]
```

Ledger rows and public prices meet only in the clean tables; every later number comes from the measures, each defined in one place. Raw files stay outside version control and are never edited by hand: every correction is a rule in code with a stated reason.

## 5. Tables and how they are built

Tables are DuckDB tables stored as Parquet and built by numbered SQL files kept in the repository, each with a header saying what it holds and why. A table is rebuilt from its inputs on every run; nobody edits a table by hand.

| Layer | Table | One row is | Built from |
| --- | --- | --- | --- |
| Raw | raw\_ledger | One line of a ledger file, with file name and line number | The twelve CSVs as received, all columns as text |
| Raw | raw\_agmarknet | One line of a downloaded price file, with file name and download date | The Agmarknet files as downloaded |
| Staging | stg\_ledger | One ledger line with parsed dates, mapped type, variety, size, market and chamber, quantity in quintal and rate per quintal | raw\_ledger plus mapping tables kept in the repository |
| Control | ledger\_disposition | One raw line and its fate: loaded, loaded with correction, or set aside, with the rule and reason | Every validation rule, in a fixed order |
| Clean | fact\_transaction | One purchase or sale | stg\_ledger rows that were loaded |
| Clean | dim\_party\_farmer | One farmer code (no name, no mobile) | Party code, or a new code made for blank ones |
| Clean | dim\_party\_buyer | One buyer, keyed by normalised name (five buyers). The old codes T1 to T5 are kept as an attribute; the mapping is in the decision log | Buyer name in the ledger and an alias table kept in the repository |
| Clean | dim\_chamber | One chamber, 1 to 4 | Chamber mapping |
| Clean | fact\_opening\_stock | One chamber, variety and size at 1 December 2025: quintal and cost per quintal | The opening stock sheet from the client, loaded as received |
| Clean | dim\_market | One market (Agra, Farrukhabad, Direct, Azadpur) and the Agmarknet name it maps to | Market mapping |
| Clean | dim\_calendar | One day, with month, week and whether the storage-cost months apply | Generated |
| Clean | fact\_public\_price | One market, variety and day: minimum, modal, maximum (Rs per quintal) and arrivals | raw\_agmarknet after checks |
| Marts | mart\_price\_gap, mart\_stock, mart\_storage\_result, mart\_payment\_delay | One lot, month or transaction, as named | The measures in section 9 |

The link between a ledger row and its price is a join on market and date. Rows with no matching price stay in the table with the reason recorded, because acceptance requires them to be listed as unmatched.

Farmer names and mobile numbers exist only in raw\_ledger. Farmer codes are the only farmer identity in every later table, in the dashboard and in the logs.

## 6. Every row accounted for

Each raw line gets exactly one fate in ledger\_disposition, and for every file the equation rows in = loaded + loaded with correction + set aside must hold. The run stops with a clear message if it does not.

**Rules, applied in this order**

1. **Exact duplicate:** a line identical in every column to an earlier line is set aside; the first copy is kept. Expected: 49 lines.
2. **Test row:** party name Test, Demo or test entry, with quantity 1. Set aside and listed. Expected: 14 lines after duplicates (15 in the raw files, one of them also a duplicate). Each test line shares its transaction number with a real line, which is loaded.
3. **Loaded with a stated correction:** a value is changed or blanked by a named rule. The rules are: an impossible payment date is blanked (104 lines); a blank farmer code is filled from name and mobile, or given a new code (63 lines: 57 filled, 6 new codes); a payment date before the transaction date is flagged (16 lines). Buyers are keyed by name, so a blank buyer code needs no correction.
4. **Loaded:** everything else. Spelling, date-format and unit changes are mapping rules, counted in the data quality note by rule but not as corrections of the client’s data.

A failed run-stopping check (section 7) stops the run, as the requirements ask. A line that breaks a row rule is not allowed to stop the run: it is flagged or set aside with its reason, and we expect no set-asides beyond rules 1 and 2 until the client answers the open points.

**Expected reconciliation by file** (from the raw files; final counts will be produced by the pipeline)

| File month | Rows in file | Set aside (duplicate or test) | Loaded |
| --- | --- | --- | --- |
| 2025-12 | 196 | 5 | 191 |
| 2026-01 | 260 | 8 | 252 |
| 2026-02 | 253 | 3 | 250 |
| 2026-03 | 261 | 3 | 258 |
| 2026-04 | 262 | 7 | 255 |
| 2026-05 | 224 | 3 | 221 |
| 2026-06 | 204 | 5 | 199 |
| 2026-07 | 189 | 9 | 180 |
| 2026-08 | 144 | 4 | 140 |
| 2026-09 | 136 | 4 | 132 |
| 2026-10 | 161 | 6 | 155 |
| 2026-11 | 191 | 6 | 185 |
| **Total** | **2,481** | **63** | **2,418** |

Lines whose amount differs from quantity times rate (85 loaded lines) are not set aside. They stay in the data with a flag, and the difference is reported in the data quality note.

## 7. Checks

Checks are written as pandera schemas and run on every column at every run; each rule has its own automated test. There are two kinds. A **run-stopping** check halts the pipeline with a message naming the file, line and rule. A **row flag** keeps the line in the data, marks it, and counts it in the data quality note.

| Column | Run-stopping check | Row flag |
| --- | --- | --- |
| All files | Exactly twelve files, one per month; header columns exactly as expected; rows in = loaded + corrected + set aside for each file |  |
| TXN\_NO | Present; seven characters | Same number on two lines with different content (14 test lines each share a number with a real line) |
| TXN\_DATE | Parses in one of the five known formats; falls in the month of its file |  |
| TYPE | One of the six known spellings |  |
| PARTY\_CODE | When present: F or T followed by digits; farmer lines start with F, buyer lines with T | Blank (80 lines): farmer codes filled, buyers keyed by name |
| PARTY\_NAME, MOBILE | Never copied past the raw table | Mobile not ten digits; two names under one code |
| VARIETY | Every spelling is in the mapping table | "3797?" mapped to 3797 and flagged (210 lines) |
| GRADE | Every spelling is in the mapping table | Mapped as “unclassified” until decided (“Seed size”) |
| QTY | Numeric and above zero | Above the 99th percentile of its unit; quantity 1 |
| UNIT | Bags, Qtl or Kg |  |
| RATE | Numeric and above zero | Under 100 (taken as per kg); more than three times or less than a third of the Agra modal price on the day |
| AMOUNT | Numeric and above zero | Differs from quantity times rate by more than 2% (85 loaded lines) |
| MARKET | Every spelling is in the mapping table; sales have a market | Azadpur has no public price in scope (127 loaded lines); Direct (122) is compared with Agra |
| PAY\_DATE |  | Impossible date (104 lines, blanked); before the transaction date (16); blank (184) |
| CHAMBER | One of 1, 2, 3, 4, Ch-2, IV (taken as 4) or blank | Blank (347 loaded lines) |
| BAGS | Numeric when present | Different from QTY on a bag line (506 loaded lines) |
| REMARKS |  | Rotten or sprouting text (feeds the loss measure) |
| Public prices | Positive; minimum not above modal and modal not above maximum; rupees per quintal; one row per market, variety and day | Days with no data (listed, never filled silently) |

Counts in the last two columns are from the raw files after duplicates and test lines are removed. The pipeline recomputes them on every run.

## 8. Public market data

All market prices come from Agmarknet, the Government of India’s agricultural market information network, for potato at the Agra and Farrukhabad markets, from 1 December 2025 to the latest date available. Prices are minimum, maximum and modal in rupees per quintal; arrivals are reported daily. Public data is never edited by hand.

| Use | Source | Why |
| --- | --- | --- |
| Main source for the whole year | CEDA Agri Market Data (Ashoka University), a cleaned copy of Agmarknet with one download per commodity and state | Easiest complete start; updated monthly, so the latest weeks may be missing |
| Latest weeks and spot checks | Agmarknet portal, Price and Arrivals reports | The original reports; may need several downloads for a long range |
| Second check on prices | data.gov.in, Variety-wise Daily Market Prices | Same data as datasets; not every resource has an API |

One main source is used for the year. The other two fill gaps or check numbers, and the data quality note says which source each day came from.

**How we will get and keep it**

1. Download the full period for Uttar Pradesh potato, a month or a quarter at a time to avoid timeouts.
2. Save each file untouched in a raw folder, with the download date in its name. Never open and re-save it in a spreadsheet. Record a checksum for each file, and the exact steps, in the repository.
3. Load with code. Check one row per market, variety and day; prices positive; minimum not above modal and modal not above maximum; unit rupees per quintal; arrivals unit read from the unit column.
4. Keep a mapping of market names as the source spells them to our two markets, and write down every mapping.
5. List every day with no data for each market. We do not fill gaps. If a comparison uses the previous trading day, that is stated and the number of such days is counted.

**Matching ledger lines to prices**

| Ledger line | Compared with |
| --- | --- |
| Purchase (market Gate or blank) | Agra price on the purchase date |
| Sale in Agra (Agra, AGRA, Agra Mandi: 338 raw lines) | Agra price on the sale date |
| Sale in Farrukhabad | Farrukhabad price on the sale date |
| Sale at Azadpur (133 raw lines) | No price in scope: listed as unmatched with the reason, unless the client asks us to add Azadpur |
| Sale marked Direct (124 raw lines) | Agra price on the sale date, by the same size rule (client decision) |

Size decides which price is used: Gulla with the maximum, Medium with the modal, Kirri with the minimum. Agmarknet reports minimum, modal and maximum for a day, not a price for each of the client’s sizes, so this is the client’s agreed rule and not a market quote for that size. If a market reports several varieties on one day, we compare with the one the client chooses (open point 3).

## 9. Measures

Each measure is defined once, in one SQL file under marts, and the dashboard and report read only from there. These definitions use the business rules agreed in the requirements document (bag 50 kg; rate under 100 is per kg; size against price statistic; weight loss 1% a month for four months then 1.5%; chamber cost Rs 28 per bag per month, March to November) and the client's decisions of 23 December 2026.

| Measure | Definition | Req. |
| --- | --- | --- |
| Quantity | In quintal: bags times 0.5, kilograms divided by 100, quintal as is | R5 |
| Rate | Rupees per quintal: the rate if it is 100 or more, else the rate times 100 | R8 |
| Value | Quantity times rate; the ledger AMOUNT is kept beside it and the difference reported | R2 |
| Purchase price gap | Quantity-weighted average purchase rate by day, variety and size, less the Agra price for that size on the day (Gulla maximum, Medium modal, Kirri minimum), in rupees per quintal and in per cent | R12 |
| Sale price gap | Average sale rate less the price of the market sold in on the day, by the same size rule. A sale marked Direct is compared with the Agra price on the sale day | R13 |
| Volume | Quintal bought and sold by month | R15 |
| Farmer payment delay | Days from the purchase date to the payment date | R14 |
| Buyer payment delay | Days from the sale date to the date the buyer's amount was fully received | R14 |
| Opening stock | Quintal and cost per quintal at 1 December 2025, by chamber, variety and size, as supplied by the client; the first lots in the first-in-first-out match | R16 |
| Stock (mart\_stock) | Quintal and bags on own account by month and chamber. A lot is in stock from its purchase month until its sale month, both months included. Quantity is after weight loss and write-offs | R16 |
| Storage loss | Weight loss by rule 4 (1% a month for the first four months, 1.5% a month after) plus bags written off from the remarks, 50 kg a bag. The store manager's counts are not used | R17 |
| Result of storing | See below, per quintal and in total, by month of sale | R18 |
| Agra arrivals | Weekly arrivals beside weekly modal price, March to November (should have) | R19 |

**Result of storing.** Sales are matched to purchases first in, first out, within variety and size, starting with the opening stock, so each sale can be traced to the lot it came from. For each lot, the result deducts both the storage loss and the chamber cost:

```math
\text{result} = \text{sale value} - \text{purchase value of the quantity sold} - \text{storage loss} - \text{chamber cost}
```

```math
\text{storage loss} = (\text{weight lost} + \text{bags written off}) \times \text{purchase rate per quintal}
```

```math
\text{chamber cost} = 28 \times \text{bags in store} \times \text{months in store between March and November}
```

The purchase value is counted only for the quantity that was sold. The cost of the quintal that was lost is therefore deducted once, as storage loss, and the total deducted equals the cost of the whole lot plus the chamber cost. Months held are counted in days divided by 30. Chamber cost is counted on the bags in store in each month.

*Illustration with made-up numbers, not ledger data.* A lot of 100 quintal (200 bags) is bought at Rs 800 a quintal and held for six months with no sales in between. Weight lost is 4 months at 1% plus 2 months at 1.5%, which is 7 quintal. The remaining 93 quintal sell at Rs 1,100.

| Line | Working | Rupees |
| --- | --- | --- |
| Sale value | 93 x 1,100 | 102,300 |
| Purchase value of the quantity sold | 93 x 800 | -74,400 |
| Storage loss | 7 x 800 | -5,600 |
| Chamber cost | 28 x 200 bags x 6 months | -33,600 |
| **Result** | | **-11,300** |

Acceptance item 3 is met by a lot view: for potato bought in March and sold in September, one table lists purchase, months held, quintal lost, bags written off, chamber cost, sale and result line by line.

**Opening stock and the quantity gap.** In the ledger after duplicates and test lines are removed, sales are 253,950 quintal and purchases are 209,350 quintal, so sales exceed purchases by 44,600 quintal. The running balance is negative from December 2025 and reaches its lowest point, about 46,800 quintal short, on 26 November 2026, before any weight loss is counted. We handle it in this order:

1. The client supplies the opening stock at 1 December 2025 per chamber, variety and size, with the cost per quintal. It is loaded as received and used as the first lots in the match.
2. If the opening stock does not cover all sales, the quantity left over is not given a cost. It is shown as its own line, "sales not covered by stock", by month, in quintal. It is left out of the storage result, and it is listed in the data quality note and on the dashboard. We do not estimate it.
3. The 44,600 quintal figure and the opening stock are compared in the data quality note, so the owners can see how much of the gap the opening stock explains.

## 10. Privacy, targets and plan

**Privacy.** The ledger holds farmers’ names and mobile numbers. They stay in the raw files, which are kept out of version control, and appear nowhere else: not in tables after raw, the dashboard, the report, logs, screenshots or the repository. Farmers are identified by code only. A blank code is filled only when name and mobile match exactly one existing code; otherwise the line gets a new code in the series F9001 upwards, numbered in order of first appearance, so every run gives the same codes. Villages are kept in the raw files only. Log messages name the file, line and rule and never print a row value; a logging filter masks mobile numbers and names as a second safety net. A search script (`scripts/check_no_personal_data.py`) looks for every farmer name, mobile number and village from the raw files in all logs, outputs and repository files, and fails the build if it finds one.

**Measurable targets** (to agree with the client)

| Target | How it is checked |
| --- | --- |
| Rows in = loaded + corrected + set aside, for each of the twelve files | Reconciliation table, run-stopping check |
| Every purchase and sale has a matching Agra or Farrukhabad price, or is listed as unmatched with a reason | Unmatched list, counted in the data quality note |
| Two runs on a clean machine give the same tables and row counts | Run twice in CI, compare |
| One command rebuilds everything from the files as received and the public data as downloaded | Reviewer runs it |
| A test for every validation rule and every measure | Automated tests on every pull request |
| No farmer name or mobile number outside the raw files | Output scan test |
| Dashboard opens in under 5 seconds on an ordinary laptop and is usable on a phone screen | Timed on the test address; checked at phone width |
| Findings in plain words, six pages at most, each finding traced to a table | Review with the client |

**Plan** (dates from the requirements document)

| Date | Milestone |
| --- | --- |
| 19 Dec 2026 | This design document submitted; written approval needed before the build goes past the first slice |
| 22 Dec 2026 | First slice on the test server: all twelve files loaded with counts reconciled, one month of public prices joined |
| Week of 21 Dec | One client change request, answered in two working days with impact, effort and risk |
| 26 Dec 2026 | Data quality note and clean tables for all twelve months; public data for both markets |
| 31 Dec 2026 | All measures and the dashboard working on the test address |
| 5 Jan 2027 | Client’s acceptance test and list of findings |
| 8 to 11 Jan 2027 | Client walkthrough |
| 12 Jan 2027 | Release 1.0: tagged source, dashboard address, run logs for all twelve months, data quality note, design document, findings report, release note, demo video (8 minutes at most) |

Until the Director approves this document in writing, the only work done is the first slice: all twelve files loaded and reconciled, plus one month of public prices. Dates after the first slice assume approval; if approval comes later, they move by the same number of days, to be agreed with the client.

A status note goes to the client every Friday by 6 pm. Work is in one repository, through reviewed pull requests, with a decision log (decision-log.md).

## 11. Risks

| Risk | Effect | What we do |
| --- | --- | --- |
| Opening stock is not supplied, or does not cover the 44,600 quintal gap | Sales without a purchase cost; the storage result covers less of the year | Ask for the opening stock figures and cost (open point 1); show uncovered sales as their own line; never estimate |
| Ledger may mix own-account and other trade: purchases appear in every month and sales from December | The storage result would include stock that is not the company's own | Ask the client (open point 2); filter by agreed rule; show the rule in the data quality note |
| Size labels outside the agreed list ("Seed size" on 206 loaded lines; "Large" and "Mid" on others) | Wrong comparison price, because size picks maximum, modal or minimum | Hold unclassified lines out of the size-based measures until the client decides; report their count |
| 85 loaded lines where amount differs from quantity times rate by about 10% or a factor of 10 | Money totals disagree depending on which column is trusted | Price measures use the rate; values are recomputed; the difference is reported by month (open point 4) |
| Quantity unit unclear: BAGS differs from QTY on 506 loaded bag lines | Quantity errors change loss, stock and results | Convert from QTY and UNIT; use BAGS only as a cross-check and report disagreements |
| Remarks carry the write-offs but only one wording gives a count ("rotten 3 bags", 324 loaded lines) | Write-offs may be understated or repeated | Count bags only where the remark gives a number; log the reading; report the count of remarks without a number |
| "3797?" treated as 3797 on 210 loaded lines | If it was another variety, variety totals and price comparison shift | Flag every such line so the owners can filter them out |
| Buyer codes T1 to T5 do not match buyer names | Buyer totals would be wrong if codes were used | Key buyers by normalised name; merge of "Gupta Traders" and "Agra Mandi - Gupta Traders" logged (open point 8) |
| Public price gaps or a late source update for Agra or Farrukhabad | Some days have no comparison | Use the second source to fill or check; list missing days; never fill silently |
| Prices are not given by size | The size rule is a proxy, not a quote | State this in the report; use the agreed rule consistently |
| Sales at Azadpur (127 loaded lines) have no price in scope | These lines are unmatched | List them; ask the client to add Azadpur (open point 6) |
| Payment dates blank (184) or impossible (104) | Payment delays are understated or missing | Report counts, exclude from averages, never guess a date |
| Personal data leaks into outputs | Breach of the client's trust and the project's conditions | Codes only after raw; output scan test; raw files outside the repository |
| Time: approval came after the 19 December target, so later dates may move | Slip in the first slice and the dates after it | Keep the first slice small (load, reconcile, one month of prices); agree moved dates with the client |

## 12. Decisions and open points

**Decisions from the client (23 December 2026)**

| No. | Decision | Applies in |
| --- | --- | --- |
| 1 | The net storage result deducts both the storage loss (including remarks write-offs) and the chamber cost of Rs 28 per bag per month; the formula is shown | Section 9 |
| 2 | A sale marked "Direct" is compared with the Agra price on the sale day | Sections 8 and 9 (sale price gap) |
| 3 | "3797?" is treated as 3797, and every such row is flagged | Sections 3 and 7 |
| 4 | Chamber IV is chamber 4 | Sections 3 and 7 |
| 5 | A lot belongs to stock from its purchase month until its sale month | Section 9 (mart\_stock) |
| 6 | Bags written off come from the remarks; weight loss follows rule 4 of the requirements; the store manager's counts are not used | Section 9 (storage loss) |
| 7 | The opening stock at 1 December 2025, per chamber, is part of the design; uncovered quantity is handled as set out in section 9 | Sections 5 and 9 |
| 8 | dim\_party\_buyer is keyed by normalised name; the mapping from the old codes T1 to T5 is recorded in the decision log | Section 5, decision log |
| 9 | Every assumption is recorded in the decision log (decision-log.md); these changes are made in this document, not as a later revision | This document |

**Still open.** Until they are answered we use the default shown, and we state it in the data quality note.

| No. | Question | Our default until answered | With | Needed by |
| --- | --- | --- | --- | --- |
| 1 | What is the opening stock at 1 December 2025: quintal, variety, size and chamber, and the cost per quintal? | None; sales that cannot be covered stay on their own line, without a cost | Munim, store manager | Before the stock measures (26 Dec) |
| 2 | Are all ledger lines own-account trade? Purchases appear in every month and sales from December | All lines are own account | Munim | 26 Dec |
| 3 | Which Agmarknet variety and grade do we compare with, when Agra reports more than one? | The variety most often reported at Agra | Director | 26 Dec |
| 4 | When amount differs from quantity times rate, which is right? | Rate is right; amount is reported as a difference | Munim | 26 Dec |
| 5 | Which size is "Seed size", and are "Large" and "Mid" the same as Gulla and Medium? | Large as Gulla, Mid as Medium; Seed size unclassified | Store manager | 26 Dec |
| 6 | Should Azadpur sales be compared with a price, and which? | Listed as unmatched | Director | 26 Dec |
| 7 | The sale gap in the requirements uses the modal price of the market sold in, but the agreed size rule uses maximum, modal or minimum. Which one? | Size rule; modal shown beside it | Director | 26 Dec |
| 8 | Are "Gupta Traders" and "Agra Mandi - Gupta Traders" the same buyer? | Yes, merged into one buyer | Munim | 26 Dec |
| 9 | Does a blank payment date mean unpaid? Is the payment date the date the full amount arrived? | Blank means unpaid or not recorded; the date is the full payment date | Munim | 26 Dec |

**Approval**

| | For Yamuna Cold Storage and Agro Pvt. Ltd. | For the project team |
| --- | --- | --- |
| Name | Rakesh Agarwal | |
| Designation | Director | Team Lead |
| Signature | | |
| Date | | |

We confirm that the first slice (all twelve files loaded and reconciled, plus one month of public prices) is the only work done until this document is approved in writing.
