# Decision log: HarvestIQ Release 1.0, Yamuna Cold Storage

Every decision and assumption behind the design document (design.md) is recorded here, with its source. Client decisions are marked D; team assumptions are marked A. A new entry is added for each change; an entry is never deleted, only marked as replaced.

Project team: Sarthak Rane, Suvajit Palta, Mandeep Kaur, Rudraksh Bhadane.

## Client decisions

| ID | Date | Decision | Source | Where it applies |
| --- | --- | --- | --- | --- |
| D-01 | 23 Dec 2026 | The net storage result deducts both storage loss (including remarks write-offs) and the chamber cost of Rs 28 per bag per month. The formula is shown in the design document. | Rakesh Agarwal, review message, point 1 | design.md section 9 |
| D-02 | 23 Dec 2026 | A sale marked "Direct" is compared with the Agra price on the sale day. | Review message, point 2 | Sections 8 and 9 |
| D-03 | 23 Dec 2026 | "3797?" is treated as 3797, and every such row is flagged. | Review message, point 3 | Sections 3 and 7 |
| D-04 | 23 Dec 2026 | Chamber IV is chamber 4. | Review message, point 4 | Sections 3 and 7 |
| D-05 | 23 Dec 2026 | A lot belongs to stock from its purchase month until its sale month. | Review message, point 5 | mart_stock, section 9 |
| D-06 | 23 Dec 2026 | Bags written off come from the remarks; weight loss follows rule 4 of the requirements; the store manager's counts are not used. | Review message, point 6 | Section 9 |
| D-07 | 23 Dec 2026 | The opening stock at 1 December 2025 per chamber is added to the design. Uncovered quantity is handled as in section 9. | Review message, point 7 | Sections 5 and 9 |
| D-08 | 23 Dec 2026 | dim_party_buyer is keyed by normalised name. The mapping from T1 to T5 is recorded here. | Review message, point 8 | Section 5 |
| D-09 | 23 Dec 2026 | Each assumption is recorded in this log, and the section 12 additions are made in design.md, not as a later revision. | Review message, point 9 | This log, design.md |
| D-10 | 23 Dec 2026 | Only the first slice (12 files loaded and reconciled, plus one month of public prices) is built until the Director approves in writing. | Review message, closing request | All build work |

## Team assumptions

| ID | Assumption | Reason | Status |
| --- | --- | --- | --- |
| A-01 | Dates are day first. Five formats are read by pattern: 2026-03-03, 27-03-2026, 27/03/26, 31-Mar-26, 3-Mar-26. | All ledger dates parse this way and fall in the month of their file. | Applied |
| A-02 | A bag is 50 kg; a rate under 100 is per kg and is multiplied by 100 to give rupees per quintal. | Business rules 1 and 2 in the requirements. | Applied |
| A-03 | When AMOUNT differs from quantity times rate by more than 2%, the rate is taken as right; AMOUNT is kept and the difference is reported. | The rate is what is compared with the market; 85 loaded lines differ by about 10% or a factor of 10. | Open point 4 |
| A-04 | Sizes map as follows. Gulla, Big, Bada, Large: Gulla. Medium, Gola, Mid: Medium. Kirri, Small, Chhatta: Kirri. "Seed size": unclassified. | The requirements list Gulla/Big/Bada, Medium/Gola, Kirri/Small/Chhatta; "Large" and "Mid" are assumed; "Seed size" is not in the agreed list. | Open point 5 |
| A-05 | Varieties map as follows. Pukhraj, Kufri Pukhraj, PUKHRAJ: Pukhraj. Bahar, Kufri Bahar: Bahar. Chipsona, Kufri Chipsona, CHIPSONA-1, 3797 and "3797?": Chipsona. Safed: Safed. Rows with "3797?" carry a flag. | The requirements say 3797, Chipsona and Kufri Chipsona are the same potato; "3797?" follows D-03. | Applied |
| A-06 | For an exact duplicate, the first copy is kept and later copies are set aside. | Rule 1 of row accounting. | Applied |
| A-07 | A test row has a party name of Test, Demo or test entry, and quantity 1. It is set aside. Its real twin, with the same transaction number, is loaded. | 14 test rows (after duplicates), each with a real twin. | Applied |
| A-08 | Chamber "Ch-2" is 2. A blank chamber stays unknown. IV is 4 (D-04). | The requirements list Ch-2 and IV as spellings. | Applied |
| A-09 | An impossible payment date is blanked and flagged. A blank payment date means unpaid or not recorded. A payment date is the date the full amount arrived. | 104 loaded lines have impossible dates; business rule 6. | Open point 9 |
| A-10 | Months held are days divided by 30, with loss applied for part months. | The requirements give a rate per month but no counting rule. | Applied |
| A-11 | Chamber cost is Rs 28 per bag in store per month, counted only in March to November; bags are quintal in store divided by 0.5. | Business rule 5 and D-01. | Applied |
| A-12 | Sales are matched to purchases first in, first out, within variety and size, starting with the opening stock. | Needed to trace each sale to a lot (acceptance item 3). | Applied |
| A-13 | A remark "rotten N bags" writes off N bags of 50 kg on that line. "Sprouting" has no quantity and writes off nothing. "Loan adjusted" and "chamber 2 shifted" do not change quantities. | D-06. Only "rotten 3 bags" carries a number in the files. | Applied |
| A-14 | Market names map as follows. Agra, AGRA, Agra Mandi: Agra. Purchases at Gate or with no market: compared with Agra. Direct: Agra (D-02). Azadpur: unmatched. | D-02; the requirements name only Agra and Farrukhabad. | Open point 6 |
| A-15 | "Gupta Traders" and "Agra Mandi - Gupta Traders" are the same buyer. This gives five buyers. | The requirements say buyers appear under more than one name; five buyers also matches the five codes T1 to T5. | Open point 8 |
| A-16 | Sales not covered by opening stock plus purchases are not given a cost. They are shown on their own line and left out of the storage result. | Sales exceed purchases by 44,600 quintal; a cost would have to be invented. | Applied |
| A-17 | When Agra reports more than one variety on a day, the variety most often reported is used. | Needed until the client chooses. | Open point 3 |
| A-18 | "From purchase month until sale month" counts both months. A lot sold in September is in September's stock. | The client's rule D-05 does not say if the sale month is included. | Applied |
| A-19 | A blank farmer code is filled only when name and mobile match exactly one existing code (names alone are not enough: 181 names cover 413 codes). Otherwise the line gets a generated code F9001 upwards, one per distinct name and mobile, numbered in order of first appearance. | Farmers appear as codes only; the numbering depends only on the input files, so runs repeat. This replaces the earlier idea of a secret key. | Applied |
| A-20 | CEDA Agri Market Data is the main source for public prices; the Agmarknet portal and data.gov.in fill gaps and check numbers. | LogicVeda delivery note LV/DEL/NOTE/2026-151. | Applied |
| A-21 | All ledger lines are own-account trade. | The requirements exclude farmers' rent; purchases occur in every month, so this needs confirming. | Open point 2 |
| A-22 | The village column is kept in the raw files only and is not carried into any clean table. | The task treats an address as personal data, and a village is address-level. | Applied |
| A-23 | The clean data has one quantity column, qty_qtl, in quintal. Bags are derived in the marts as quintal x 2 when the chamber cost needs them. The raw QTY, UNIT and BAGS columns stay in raw_ledger. | BRD R5; one unit in the clean data. | Applied |
| A-24 | Personal data is checked by a search script over logs, outputs and repository files, using the names, mobile numbers and villages in the raw files. Log messages never print a row value. | Acceptance item 6; Annexure A.4. | Applied |

## Buyer mapping, old codes to normalised names (D-08)

The old codes T1 to T5 do not line up with buyer names: every buyer name appears under every code. The code is therefore kept only as an attribute (legacy_code) and the key is the normalised name. Counts are sale lines in the loaded data.

| Buyer key | Names in the ledger | T1 | T2 | T3 | T4 | T5 | Blank | Sale lines |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| BUYER_BIHAR_PATNA | Bihar buyer - Patna | 30 | 16 | 16 | 21 | 26 | 2 | 111 |
| BUYER_CHIPS_FACTORY_HARYANA | Chips factory (Haryana) | 37 | 21 | 17 | 21 | 21 | 4 | 121 |
| BUYER_DELHI_AZADPUR_AGENT | Delhi Azadpur agent | 35 | 17 | 21 | 19 | 9 | 0 | 101 |
| BUYER_GUPTA_TRADERS | Gupta Traders; Agra Mandi - Gupta Traders (merged, see A-15) | 78 | 31 | 46 | 47 | 35 | 7 | 244 |
| BUYER_KOLKATA_POTATO_CO | Kolkata Potato Co | 41 | 16 | 15 | 18 | 24 | 4 | 118 |

Normalisation rule: lower-case, trim spaces, then look the name up in the alias table kept in the repository. A name that is not in the table stops the run with a message.
