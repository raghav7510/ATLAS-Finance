# Fundamental Screener — validation sample

**Validation date:** 21 December 2026  
**Statement period reviewed:** FY2025-26 (year ended 31 March 2026)  
**Universe:** five Indian listed companies across industrial, technology, consumer, bank and NBFC business models  
**Reference source:** DalalOS structured financials sourced from BSE XBRL filings. This was used as an independent cross-check of the screening methodology; it is not the Yahoo Finance provider used by the application.

## 1. Sample and observed filing metrics

All values below are consolidated, INR, FY2025-26. Growth is year-on-year from FY2024-25 as returned by the reference source. Margins are fractions converted to percentages.

| Company | Business type | Revenue growth | Net profit growth | EBITDA margin | Net margin |
|---|---|---:|---:|---:|---:|
| Reliance Industries | Energy / diversified | 9.75% | 17.77% | 19.33% | 8.90% |
| Infosys | IT services | 9.61% | 10.18% | 26.09% | 16.50% |
| Hindustan Unilever | FMCG | 2.13% | 41.12%* | 24.52% | 23.36%* |
| HDFC Bank | Private sector bank | 5.21% | 7.39% | Not applicable / not returned | 15.34% |
| Cholamandalam Investment & Finance | NBFC | 20.59% | 22.75% | Not applicable / not returned | 16.59% |

* **Not like-for-like.** The reference source flags a demerger/spin-off between the comparison periods for Hindustan Unilever. Its reported year-on-year profit growth and net margin should not be interpreted as clean organic operating improvement. This is an important false-positive risk for a generic growth screener.

## 2. What the sample validates

- Revenue, net profit and net margin are available across the five tested business types, but the meaning and denominator of the top line differ.
- EBITDA margin is available for the three non-financial businesses. It is not supplied for the bank or NBFC sample; the screener must not replace missing EBITDA with zero or derive a generic EBITDA proxy.
- Bank and NBFC revenue is represented by total income in the reference data, not the same revenue-from-operations definition used for industrial and service companies.
- Financial institutions have specialised indicators (for example net interest income, NIM, asset quality and capital adequacy) that are not represented by generic EBITDA, debt/equity or industrial cash-conversion filters.
- Corporate actions can invalidate a simple adjacent-period growth comparison even where both reported values are positive.

## 3. Required product safeguards

1. **Sector-aware applicability:** EBITDA margin, debt/equity, cash conversion and free-cash-flow filters must not be treated as universally comparable across banks/NBFCs/insurers and non-financial companies.
2. **Comparability warnings:** the current Yahoo adapter does not provide a sufficiently robust corporate-action/restatement comparability contract. Growth must be labelled as provider-period comparison and may be distorted by mergers, demergers, acquisitions, discontinued operations, exceptional items and restatements.
3. **Statement scope:** consolidated and standalone statements must never be mixed in one peer comparison. The current Yahoo adapter does not explicitly expose a verified scope contract in the ATLAS data model; this remains an open limitation.
4. **Units and currencies:** the current metrics table does not carry a formal per-field unit contract. Values from different companies must not be compared in absolute terms until currency, scale and provider units are normalised and displayed.
5. **Source provenance:** provider, retrieval timestamp, reporting period and source status remain mandatory display fields. Third-party Yahoo statements must not be represented as verified filings.

## 4. Validation boundary

This exercise validates the **screening assumptions and sector edge cases** against an independent BSE-XBRL-derived reference sample. It does **not** establish numerical parity between Yahoo Finance and the reference source because the live Yahoo statement payloads used by the application were not captured in this validation run.

It also does not validate the full NIFTY 500, every accounting line-item alias, historical restatements, quarterly YTD handling, or all corporate-action adjustments.

## 5. Source filing references

- [Reliance Industries — FY26 consolidated filing](https://www.bseindia.com/XBRLFILES/IFIndasDuplicateUploadDocument/Integrated_Finance_Ind_As_500325_2442026225329_IFIndAs.html)
- [Infosys — FY26 consolidated filing](https://www.bseindia.com/XBRLFILES/IFIndasDuplicateUploadDocument/Integrated_Finance_Ind_As_500209_2342026204642_IFIndAs.html)
- [Hindustan Unilever — FY26 consolidated filing](https://www.bseindia.com/XBRLFILES/IFIndasDuplicateUploadDocument/Integrated_Finance_Ind_As_500696_30042026090629_IFIndAs.html)
- [HDFC Bank — FY26 consolidated filing](https://www.bseindia.com/XBRLFILES/IFBankingDuplicateUploadDocument/IFBanking_500180_28042026113318_IFBanking.html)
- [Cholamandalam Investment & Finance — FY26 consolidated filing](https://www.bseindia.com/XBRLFILES/IFNBFCDuplicateUploadDocument/Integrated_Finance_NBFC_511243_3042026224034_IFNBFC.xml)

## 6. Decision

The current screener is suitable as a **bounded exploratory tool**, not yet as a cross-sector quality-ranking engine. Before adding composite scores or broadening automatic coverage, ATLAS needs sector-aware metric applicability, explicit statement scope and units, and a reproducible comparison of captured Yahoo payloads against filing-based values.
