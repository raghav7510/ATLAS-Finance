# Bank and NBFC screening input contract

ATLAS provides a separate calculation and threshold-screening path for banks and lending NBFCs. It is deliberately separate from the generic industrial-company fundamental screener.

## Data entry

Use the in-app **Download bank / NBFC filing-input template**. One row represents one company and one reporting period. The uploaded CSV must contain:

| Field | Definition |
|---|---|
| `Symbol` | ATLAS/NSE symbol, repeated for each period |
| `source_reference` | URL or stable reference to the exact company filing/source |
| `statement_scope` | `consolidated` or `standalone`; cannot change within one symbol's history |
| `currency` | Currency code, e.g. INR |
| `unit_scale` | Numeric scale applied to all monetary fields (1 for rupees, 100000 for lakh-denominated input, 10000000 for crore-denominated input) |
| `period_type` | `annual` or `quarterly` |
| `period_end` | Reporting period end date |
| `net_interest_income` | Reported net interest income |
| `average_interest_earning_assets` | Average interest-earning assets for the same reporting period |
| `net_income` | Reported net profit attributable to the chosen statement scope |
| `average_total_assets` | Average total assets for the period |
| `average_equity` | Average equity for the period |
| `gross_npa`, `gross_advances` | Gross non-performing assets and gross advances |
| `net_npa`, `net_advances` | Net non-performing assets and net advances |
| `npa_provisions` | Provisions used for the displayed provision-coverage calculation |
| `capital_adequacy_pct` | Reported capital adequacy ratio in percentage points |
| `loan_impairment_charge` | NBFC impairment/provision charge for the period |
| `average_gross_advances` | Average gross advances for the same period |

All required columns must exist in the template. Individual metric inputs may be blank where the filing does not disclose them; the resulting metric remains unavailable. Each symbol must use one consistent statement scope, currency, scale and reporting frequency across its rows. Do not mix consolidated and standalone values, currencies, scales or annual and quarterly periods.

## Calculations

- **NIM:** net interest income / average interest-earning assets × 100.
- **ROA:** net income / average total assets × 100.
- **ROE:** net income / average equity × 100.
- **GNPA:** gross NPA / gross advances × 100.
- **NNPA:** net NPA / net advances × 100.
- **Provision coverage:** NPA provisions / gross NPA × 100. The exact provision definition must be checked against the source filing.
- **NBFC credit cost:** loan impairment charge / average gross advances × 100. It is a reported-period ratio and is not annualised.
- **Capital adequacy:** accepted as a reported percentage; ATLAS does not derive regulatory capital or risk-weighted assets.

Ratios with missing or non-positive denominators are unavailable. Monetary amounts must use the same currency and unit scale within each company.

## Screening

The bank filter supports NIM, ROA, ROE, GNPA, NNPA, provision coverage and capital adequacy thresholds. The lending-NBFC filter adds credit cost. Filters apply to the latest supplied reporting period per symbol; missing values fail an active threshold.

## Important limitations

- Inputs are user-supplied and filing-referenced. ATLAS does not yet automatically ingest bank/NBFC regulatory disclosures or verify that values were transcribed correctly.
- Regulatory definitions can differ across issuers and reporting periods. Verify NPA, provision and capital-adequacy definitions in the original filing.
- NIM, credit cost and return ratios are sensitive to averaging conventions and annualisation. ATLAS uses the average balances supplied in the file and does not annualise quarterly ratios.
- This is a calculation and discovery workflow, not a credit rating, investment recommendation or regulatory compliance assessment.
- The current module covers banks and lending NBFCs only. Insurers and other financial institutions need separate definitions.
