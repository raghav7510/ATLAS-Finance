# ATLAS Finance — News Impact Intelligence Blueprint

**Status:** Proposed architecture; not yet implemented  
**Planning date:** 22 December 2026  
**Universe:** NIFTY 500, with market-wide macro coverage  
**Application:** Existing Streamlit application; preserve the ATLAS visual identity  
**Primary use case:** Explain which news/events may be material to the next Indian trading session and identify directly or indirectly exposed listed companies.

---

## 1. Product definition

News Impact Intelligence is an event-centric research workspace, not a headline feed and not an automated buy/sell recommender.

It should answer five questions:

1. What happened, and what is the primary source?
2. When did the information first become publicly available relative to the Indian market session?
3. Which listed issuer(s), sectors and indices are directly or indirectly exposed?
4. What is the plausible transmission mechanism and direction of impact, and how confident is the evidence?
5. What did the market actually do after the event, relative to an appropriate benchmark?

The product must distinguish **potential impact** (a pre-market research assessment) from **realised market reaction** (an observed, timestamped return). A positive headline is not automatically a positive stock signal. Expectations, valuation, prior price movement, offsetting facts and market-wide conditions can reverse the apparent direction.

### Product labels

Use these terms consistently:

- **Event:** A distinct, potentially price-relevant information item.
- **Source observation:** A source-specific article, filing, RSS item or announcement about an event.
- **Issuer exposure:** A documented relationship between an event subject and a listed security.
- **Impact assessment:** A reasoned hypothesis with evidence, not a forecast guarantee.
- **Next-session watch:** An event surfaced for research before the next completed NSE equity session.
- **Realised reaction:** Observed return and abnormal return after the event.

Do not use labels such as "AI prediction", "sure-shot", "will rise tomorrow" or "guaranteed impact".

---

## 2. Main user workflows

### A. Next-session briefing

At the end of a trading session, or before the next session:

- List material events published since the previous session cut-off.
- Separate events into market-wide, sector-wide and issuer-specific groups.
- Identify direct issuers and evidence-backed related companies.
- Show plausible positive, negative, mixed or indeterminate transmission channels.
- Rank items by evidence-backed materiality and confidence.
- Show source publication time, Atlas first-seen time, source link and data freshness.
- Highlight items whose source timestamp or first-publication time is uncertain.

### B. Single-stock news profile

From Stock Intelligence, a user selects an NSE symbol or ISIN and sees:

- Recent company-specific news and official disclosures.
- Related events affecting a parent, subsidiary, joint venture, major customer/supplier or sector.
- The exact relationship path and evidence for indirect exposure.
- Impact rationale, direction, confidence and alternative interpretation.
- Prior events of a similar type and observed post-event performance, where sample size is sufficient.

### C. Market / sector event monitor

Examples include RBI policy, Union Budget, crude-oil shocks, currency moves, trade restrictions, regulatory changes, commodity prices, elections, geopolitical events and large sector disruptions.

The system should map the event to documented sector/company exposures rather than indiscriminately attaching every macro headline to all stocks.

### D. Post-event review

After the next session completes, compare the original assessment with observed returns:

- Stock close-to-close return.
- Market- and sector-benchmark-adjusted return.
- Where timestamp and intraday data are reliable, open-to-close and close-to-open decomposition.
- One-, three- and five-session follow-through.
- Whether the event was already reflected in price before publication.
- Confounding events and data gaps.

This feedback loop is necessary to test whether the scoring system adds value.

---

## 3. Navigation and UI proposal

Add a new top-level workspace named **News Impact** (working name: **News Impact Intelligence**).

Keep the first release narrow:

1. **Next Session:** ranked event briefing, grouped by market/sector/company.
2. **Stock Impact:** symbol search, direct and related-company event timeline.
3. **Event Detail:** source evidence, extracted facts, affected instruments, impact rationale and alternative scenarios.
4. **Impact Review:** realised reaction and historical event-study diagnostics.

A compact event row/card should show:

- Event headline and event category.
- Issuer / sector / instrument tags.
- Published at (source time) and first seen at (Atlas retrieval time), both in IST where valid.
- Source name and primary-source indicator.
- Potential direction: positive / negative / mixed / indeterminate.
- Materiality and confidence as separate fields.
- Exposure type: direct / subsidiary / parent / customer / supplier / JV / sector / macro.
- Assessment status: new / reviewed / superseded / disputed / stale.

Do not use a single opaque "impact score" without showing its components. Do not display a numerical probability until it is calibrated on out-of-sample historical data.

---

## 4. Source strategy and rights

### Tier 1 — primary and official sources

Prioritise issuer/exchange/regulator documents for facts:

- NSE corporate announcements, board meetings, corporate actions and other RSS feeds: https://www.nseindia.in/static/rss-feed
- NSE corporate-filings announcements and downloadable CSV: https://www.nseindia.com/companies-listing/corporate-filings-announcements
- SEBI corporate-filings directory linking exchange filing categories: https://www.sebi.gov.in/curation/corporate_filings.html
- BSE corporate announcements and disclosures, subject to permitted access and data rights.
- RBI, Ministry of Finance, PIB and other regulator/government publications for macro and policy events.
- Company investor-relations pages and filed annual reports/results for relationship evidence, subject to source terms.

An official filing should outrank a media paraphrase when establishing what the issuer disclosed. The original document must remain linked and retrievable.

### Tier 2 — reputable media

Use licensed APIs or permitted publisher feeds for context, early discovery and corroboration. Store publisher, canonical URL, publication timestamp, retrieval timestamp and licensing/redistribution constraints.

Provider evaluation candidates:

- Alpha Vantage News & Sentiment: https://www.alphavantage.co/documentation/ — documents news/sentiment coverage and ticker/topic filtering; verify current plan limits, India coverage, latency and commercial rights before adoption.
- NewsAPI: https://newsapi.org/pricing — its free Developer tier currently documents a 24-hour article delay, so it must not be the only source for next-session alerts.
- Other licensed vendors may be evaluated against coverage, latency, historical depth, entity mapping, rate limits, cost and redistribution rights.

### Source policy

- No undocumented NSE/BSE JSON endpoints as a production dependency.
- No bypassing access controls, cookie restrictions or anti-bot measures.
- No scraping proprietary publisher sites or redistributing copyrighted article text without permission.
- RSS availability does not automatically grant republication rights.
- Store short factual summaries and links; avoid copying full article bodies.
- Source failures must be visible. Never silently replace an unavailable primary source with an unrelated aggregator.

A provider register must record access method, permitted use, retention, attribution, rate limits, latency, uptime and commercial/redistribution rights before production integration.

---

## 5. Canonical data model

Keep raw observations immutable. Normalized events, entity links and impact assessments are separate records so that a changed model or corrected entity match does not rewrite source evidence.

### 5.1 Source observation

Suggested fields:

- `observation_id` — stable internal ID.
- `source_id`, `source_name`, `source_type` — exchange / regulator / issuer / publisher / aggregator.
- `source_url`, `canonical_url`, `source_record_id`.
- `headline`, `snippet` (only within permitted content limits).
- `published_at`, `published_at_timezone`, `published_at_confidence`.
- `first_seen_at`, `retrieved_at`, `updated_at`.
- `content_hash`, `duplicate_cluster_id`, `language`.
- `rights_policy_id`, `fetch_status`, `raw_metadata`.

### 5.2 Normalized event

Suggested fields:

- `event_id`, `event_type`, `event_subtype`.
- `event_title`, `factual_summary`, `key_facts`.
- `event_time`, `event_time_confidence`, `first_public_time`.
- `materiality`, `novelty`, `surprise` (unknown if no defensible baseline).
- `direction` — positive / negative / mixed / indeterminate.
- `direction_rationale`, `alternative_scenarios`.
- `extraction_version`, `review_status`, `supersedes_event_id`.

An event may have multiple source observations. Syndicated copies should not be counted as independent confirmation.

### 5.3 Event-to-instrument exposure

- `event_id`, `instrument_id` (canonical NSE:ISIN), `exposure_type`.
- `relationship_id`, `relationship_path`.
- `exposure_strength`, `evidence_source_url`, `evidence_quote_or_reference`.
- `effective_from`, `effective_to`, `confidence`, `review_status`.

### 5.4 Impact assessment

- `event_id`, `instrument_id`, `assessment_timestamp`.
- `horizon` (next session / 1-3 sessions / 1-5 sessions).
- `direction`, `materiality_score`, `confidence_score`.
- `source_quality_component`, `novelty_component`, `directness_component`, `exposure_component`, `timing_component`.
- `rationale`, `risks_and_offsets`, `model_version`, `human_review_status`.

### 5.5 Realised reaction

- `event_id`, `instrument_id`, `event_session_date`.
- `pre_event_close`, `next_open`, `next_close`, `benchmark_return`, `sector_return`.
- `close_to_close_return`, `overnight_gap`, `intraday_return`.
- `abnormal_return`, `car_1d`, `car_3d`, `car_5d`.
- `price_provider`, `price_as_of`, `price_freshness`, `calculation_version`.

All price fields must inherit Atlas's existing provider and freshness disclaimers. Missing data remains null, not zero.

---

## 6. Entity resolution and affiliated-company mapping

This is the most important accuracy risk after source quality.

### Direct matching

Resolve issuer identity through canonical instrument records:

1. Exact ISIN where present.
2. Exact NSE symbol against the dated instrument snapshot.
3. Exact legal issuer name and verified aliases only as candidate-generation inputs.
4. Human review for ambiguous names, abbreviations and similarly named groups.

A company-name text mention alone is not sufficient to link an event to a stock.

### Relationship graph

Create a versioned relationship registry with explicit edges:

- parent / subsidiary;
- promoter or group company (clearly distinguished from legal ownership);
- joint venture / associate;
- customer / supplier;
- lender / borrower;
- competitor / peer;
- sector / commodity / geographic exposure.

Each edge needs source evidence, relationship type, confidence and effective dates. Relationship data must not be inferred from a language model or copied from an unverified web snippet without review.

### Propagation rules

- Direct issuer disclosure: highest directness.
- Subsidiary or parent event: propagate only where ownership/control and economic relevance are evidenced.
- Customer/supplier event: propagate only if the commercial relationship and materiality are documented.
- Competitor event: label as competitive read-through, not a direct exposure.
- Sector event: map only to the relevant sector classification and documented sensitivities.
- Macro event: use explicit exposure logic (e.g. input costs, FX, rates, regulation); show the mechanism.

Indirect exposure must always show the relationship path and evidence. Do not assign the same impact direction to every company in a group.

---

## 7. Event taxonomy

Initial controlled taxonomy:

| Category | Examples | Typical exposure mechanism |
|---|---|---|
| Earnings / guidance | Results, profit warning, outlook revision | Earnings expectations |
| Orders / contracts | Large order win, cancellation, execution delay | Revenue visibility and margins |
| Management / governance | Resignation, investigation, auditor issue | Execution, trust and governance risk |
| Capital allocation | Buyback, dividend, fundraise, dilution | Per-share value, leverage, liquidity |
| M&A / restructuring | Acquisition, merger, demerger, stake sale | Synergies, dilution, valuation, execution |
| Regulation / litigation | RBI/SEBI/CCI action, court ruling | Compliance cost, business restrictions |
| Operations | Plant shutdown, accident, capacity expansion | Production, cost, supply |
| Commodity / FX | Crude, metals, gas, INR moves | Input cost, export/import exposure |
| Macro / rates | RBI policy, inflation, budget, fiscal policy | Discount rates, demand, credit |
| Geopolitical / trade | Tariffs, sanctions, conflict, shipping disruption | Supply chain, trade access, energy |
| Sector structure | Competitor capacity, pricing, industry policy | Competitive intensity and margins |

Keep unknown categories as `other_unclassified` pending review rather than forcing a label.

---

## 8. Impact assessment methodology

### Separate materiality from confidence

- **Materiality:** How economically important could the event be for the issuer/sector?
- **Confidence:** How strong is the evidence that the event is correctly understood and linked to that issuer?
- **Direction:** What is the plausible earnings/cash-flow/valuation transmission direction?
- **Timing:** Is the information likely to be available to the next trading session, or was it already reflected?

A high-materiality event with low confidence must not be presented as a high-conviction signal.

### Initial transparent ranking (not a probability)

A first-pass triage score may combine:

- source authority and document quality;
- issuer/event specificity;
- economic materiality;
- novelty versus previously known information;
- directness and evidence quality of issuer exposure;
- publication timing relative to the next session;
- corroboration by independent sources.

Display component values and missing components. Do not fabricate a "surprise" score when no consensus or prior-expectation baseline exists. Do not count syndicated duplicates as corroboration.

Do not train a predictive model until sufficient timestamped events and reliable price histories have accumulated. First ship deterministic rules and a manual review path.

### Market-session clock

Use Atlas's NSE market calendar, with an explicit calendar-coverage status:

- Before open: potentially relevant to today's session if published and first seen before the configured cutoff.
- During session: classify as intraday; do not label as next-day by default.
- After regular close: candidate for the next completed trading session.
- Weekend / exchange holiday: carry forward to the next completed session.
- Unknown publication timestamp or incomplete calendar year: label timing uncertain; do not infer a next-session date.

Use source publication time and Atlas first-seen time separately. A late-ingested article published earlier must not be treated as newly disclosed information.

---

## 9. Validation and historical event studies

A news module is not validated by showing plausible summaries. It needs outcome testing.

For events with reliable timestamps and price observations:

1. Define the first-publication event time and map it to the NSE trading session.
2. Define the estimation window and event windows before examining outcomes.
3. Estimate normal returns using a market model or a documented benchmark model.
4. Calculate abnormal return (AR) and cumulative abnormal return (CAR).
5. Compare event categories and exposure types only when sample sizes are adequate.
6. Inspect pre-event returns for leakage, anticipation or prior price movement.
7. Flag confounding announcements and overlapping events.
8. Report sample size, median/mean, dispersion, missingness and confidence intervals; avoid conclusions from tiny samples.

Initial descriptive windows: event session (0), next session (+1), and +3/+5 sessions. The exact window depends on whether the event arrived before open, intraday or after close. The estimation window must not overlap the event window.

Event-study literature emphasises the event-time definition and abnormal returns versus expected returns; longer windows also raise confounding-event risk. See:
- https://pmc.ncbi.nlm.nih.gov/articles/PMC8968242/
- https://pmc.ncbi.nlm.nih.gov/articles/PMC9264305/
- https://www.nber.org/system/files/working_papers/w3148/w3148.pdf

Do not claim that a subsequent stock move was caused by a headline merely because it followed the headline. The module should report association and methodology limitations, not causal certainty.

### Evaluation metrics

- Entity-link precision / recall on a reviewed test set.
- Event classification precision / recall by category.
- Duplicate-cluster accuracy.
- Timestamp/session assignment accuracy.
- Directional assessment hit rate, reported only with a defined baseline and out-of-sample split.
- Abnormal-return distribution by category and horizon.
- Coverage, freshness, source failure and manual-review rates.
- Calibration metrics if a probabilistic model is introduced later.

---

## 10. Proposed architecture inside the current repository

Keep the existing Streamlit app and add importable modules incrementally:

```text
atlas/
  news/
    __init__.py
    contracts.py             # typed source/event/exposure/assessment schemas
    source_registry.py       # permitted source metadata and policies
    rss_ingestion.py         # official/public RSS adapters
    article_ingestion.py     # licensed news API adapters
    deduplication.py         # canonical URL, content hash, similarity clusters
    event_normalization.py   # taxonomy and fact extraction
    entity_resolution.py    # issuer / instrument linking
    relationships.py        # evidence-backed company relationship graph
    impact_assessment.py    # transparent rules and rationale
    session_mapping.py       # NSE calendar and event timing
    event_study.py           # realised returns and abnormal-return calculations
    repository.py            # persistence boundary
```

Do not create empty modules in advance. Implement one tested vertical slice at a time.

### Storage

For initial local/Streamlit deployment, use a small durable relational store only if persistence is available and properly configured. SQLite is acceptable for local development and tests, but Streamlit Community Cloud's ephemeral filesystem must not be treated as durable production storage. A managed PostgreSQL service is the preferred later option for shared, persistent use.

Keep raw source observations, normalized events, relationship edges, assessments and realised reactions in separate tables. Use unique constraints and idempotent upserts. Retain source hashes and model versions.

### Ingestion cadence

- Official RSS / filings: poll on a bounded schedule and on manual refresh; respect source terms and rate limits.
- Media APIs: provider-specific cadence, quotas and latency.
- Session briefing: generate from events ingested before a stated cutoff.
- Post-event reaction: calculate only after the relevant market session is complete and price data passes freshness checks.

The Streamlit app itself should not be relied on as a background scheduler. A separate scheduled GitHub Action or managed worker can be considered only after source permissions, credentials, persistence and retry semantics are established.

---

## 11. Delivery plan

### Phase N0 — Blueprint and source/rights register
- Approve taxonomy, data contracts, user workflows and provider constraints.
- Create source register with access method, licensing, latency and retention policy.
- Decide initial primary source set and permitted media source.
- Define reviewed test fixtures for issuer resolution and event classification.

**Exit:** documented data rights and a source contract; no unverified production scraping.

### Phase N1 — Official-event ingestion vertical slice
- Ingest one or more permitted official RSS feeds.
- Persist immutable source observations and retrieval metadata.
- Normalize event categories conservatively.
- Deduplicate repeated observations.
- Show source health and unclassified items.

**Exit:** repeatable ingestion; idempotency; provenance; tests for malformed feeds, duplicates, missing timestamps and source outages.

### Phase N2 — Direct issuer mapping and Stock Impact
- Map direct company announcements to canonical NSE:ISIN instruments.
- Build single-stock event timeline.
- Add exact source links and timestamp/session mapping.
- Quarantine ambiguous entity matches.

**Exit:** reviewed entity-link test set meets an agreed precision threshold; no fuzzy silent mapping.

### Phase N3 — Related-company relationship graph
- Import documented parent/subsidiary/JV/customer/supplier relationships.
- Add source and effective dates to every edge.
- Display relationship path and indirect-exposure label.
- Start with manually curated high-value relationships; expand only with reliable evidence.

**Exit:** every propagated event has a traceable relationship edge and review status.

### Phase N4 — Next-session impact assessment
- Add transparent materiality, direction, exposure and confidence components.
- Add alternative scenarios and explicit uncertainty.
- Build Next Session briefing and event-detail screens.
- Human review controls for high-materiality/low-confidence cases.

**Exit:** reproducible assessment output; no probability claim; no next-session label with uncertain timestamps/calendar.

### Phase N5 — Realised reaction and event-study validation
- Join events to validated price histories and benchmarks.
- Calculate returns, abnormal returns and CAR windows.
- Add pre-event run-up and confounding-event warnings.
- Build Impact Review and category-level diagnostics.

**Exit:** methodology tests, adequate sample disclosure, no look-ahead bias and no causal claims from simple chronology.

### Phase N6 — Model-assisted extraction (optional)
- Use an LLM only to extract candidate facts, entities, event category and rationale from retrieved source material.
- Require source citations at claim level.
- Validate output against schemas and known facts.
- Keep deterministic rules and human review as fallback.
- Evaluate against a manually labelled corpus before enabling automated assessments.

**Exit:** measured precision, versioned prompts/models, reproducible audit trail and safe failure behaviour.

---

## 12. Security, compliance and product boundaries

- ATLAS remains a research/analytics project, not a SEBI-registered investment adviser or research analyst.
- Do not generate personalised buy/sell instructions.
- Do not imply access to material non-public information. Only use lawfully public information.
- Respect publisher and exchange terms, copyright and redistribution rights.
- Do not store secrets in code or commit provider API keys.
- Escape/sanitize untrusted headlines and snippets before rendering HTML.
- Validate source URLs and avoid fetching arbitrary user-supplied URLs from the server.
- Keep audit logs of source observation, transformation version, assessment version and manual review.
- Make stale, missing, disputed and low-confidence data visible.

---

## 13. Definition of done for the first useful release

The first release is useful only when a user can:

1. Open News Impact and see a timestamped list of official events.
2. Click an event and open the original filing/source.
3. See the issuer mapped to the correct canonical instrument or see it quarantined as ambiguous.
4. Open a stock profile and see direct company events.
5. Understand why an event is considered potentially material, with evidence and uncertainty.
6. See whether the event arrived before, during or after the relevant market session.
7. Later inspect the realised market reaction without confusing correlation with causation.

A headline feed with generic positive/negative sentiment does not satisfy this definition.
