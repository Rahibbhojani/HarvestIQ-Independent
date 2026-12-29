# HarvestIQ Phase 1 — technical design for review

**Status:** Draft for design approval. This is an AI-assisted independent prototype, not an approved team release. No client data is included in this public document. Further implementation beyond design corrections and the first slice is paused pending client and team approval; existing exploratory prototype work is not evidence of acceptance.

## 1. Pipeline

Read-only monthly source files → schema and hash audit → row disposition ledger → conservative normalization → Pandera checks → local Parquet tables → DuckDB analytical views → Streamlit dashboard. Separate government price and market-day arrivals imports retain provenance.

## 2. Tables and how they are built

| Table or output | Grain / construction |
|---|---|
| `pattis` | One eligible sale lot; surrogate lot key, standardized dates, market, variety, size, kg, gross and deduction amounts, net value and recorded payment-date status. |
| `markets`, `sizes`, `agents`, `calendar` | Distinct validated categories, pseudonymous party aliases and calendar dates. Party aliases do not identify verified growers. |
| `row_ledger.csv`, `monthly_reconciliation.csv` | One disposition per input file/CSV line and counts by source file and disposition. |
| `lot_measures` | Per-kg gross, commission, freight, labour and net values and deduction ratio from curated lots. |
| `weekly_metrics` | Volume-weighted measures by market, variety, size and Monday-start week. |
| `matched_markets` | Azadpur–Parala pairs joined on identical variety, size and week; dashboard also shows comparable groups across mandis. |
| `public_prices`, `gross_vs_public` | Optional validated price-plus-arrival source, with exact market, variety and date joins; absent benchmarks remain null. |
| `ogd_price_quotes.csv` | Separate variety/grade-level public price-only input, normalized and deduplicated. |
| `ogd_arrivals.csv` | Separate all-grade daily market arrivals and weighted modal prices; no allocation to variety/size. |
| `agent_delays`, `variety_size_share` | Recorded payment-date statistics by pseudonymous party and weight shares by variety and size. |

No member dimension or member-specific view is approved. No lots are assigned to a grower until the committee confirms the identity field and the society verifies mappings.

## 3. Accounting for all source rows

Preserve original source bytes and record per-file SHA-256. Verify expected file structure and columns. Maintain a private ledger keyed by file and CSV line with reason codes. Each row is loaded, loaded with a correction, or set aside; source row count must equal the sum of these disjoint dispositions, both per month and in total. Exact duplicate repeats, conflicting or missing transaction references, non-sale/test records and unresolved inputs are held rather than silently discarded. Multiple reasons may apply to a row. Reconciliation and quality reports are generated on rebuild; no full-year acceptance claim is made while held rows remain.

## 4. Validation and business rules

- Validate dates, units, positive quantities and prices, categories, uniqueness of lot keys, nonnegative deductions and the gross-to-net equation.
- Normalize box and crate weights and price units using documented provisional rules. Check recorded amounts against calculated gross; rounding and reconciliation tolerance require approval.
- Freight column wins when nonblank; use explicitly stated remarks only if blank. No default market freight. Missing/ambiguous values remain held. Commission and labour assumptions remain subject to approval.
- EL and XL share canonical comparison size XL; the raw source stays unchanged. Other uncertain category equivalences remain separate. A payment date is not proof of full receipt.
- Validate public source coverage, units, date range and uniqueness; record conflicting quotes and missing days without imputation.
- Synthetic automated tests cover units, deductions, reconciliation, public imports and freight precedence. Full updated private-data rebuild and acceptance checks must be completed before release.

## 5. Measures

- Gross = quantity kg × normalized selling price per kg.
- Commission, freight and labour are calculated at the applicable rate and deducted from gross.
- Net = gross − commission − freight − labour; net/kg = net ÷ kg.
- Market and society comparisons use SUM(net)/SUM(kg), not an unweighted mean or gross-price ranking. Show commission, freight and labour totals and per kg per market. Gross is only a calculation/reconciliation input. Compare same variety, normalized size and week where eligible matching data exist.
- Public modal prices are converted from INR/quintal to INR/kg; compare eligible lot net/kg against unique market/date/variety quotes. CA store stays separate and uses the sale-month mean of unique Azadpur daily modal quotes for the same variety (equal weight per reported day, assumption pending approval). Chandigarh uses Chandigarh quotes only; each eligible lot missing a unique quote is explicitly unmatched. Public grade is not society size and the net-vs-modal difference is indicative, not public grower net. All-grade arrivals remain at market-day grain. No imputation.
- Recorded payment delays and deduction ratios are not proof of full payment or orchard profit.

## 6. Public market data

- [Government variety-wise daily market prices](https://www.data.gov.in/resource/variety-wise-daily-market-prices-data-commodity) — price-only Apple quotes; retain variety and grade, document INR/quintal unit assumption and confirm metadata.
- [Agmarknet 2.0 market reports](https://agmarknet.gov.in/alltypeofreports) — daily Apple all-grade arrival quantities (metric tonnes) and weighted modal prices (INR/quintal).
- Target period: December 2025–November 2026; preserve original CSVs, download dates, file hashes, mappings, missing dates and invalid/conflicting record counts locally. See [price import](OGD_PRICE_IMPORT.md) and [arrival import](AGMARKNET_ARRIVALS.md).

## 7. Risks and approval gates

Unresolved deduction rules, missing or conflicting records, uncertain party identity, rate units, payment settlement and public market coverage may affect representativeness and comparability. Maintain decision/assumption and reconciliation logs privately for authorised review. Committee access is aggregate-only unless explicitly authorised; member-specific access requires verified identity, written approval and tested server-side authorisation. No confidential raw data, private outputs or credentials belong in a public repo or public deployment.

Approve the design and outstanding rules first, then reconcile the prototype with the approved scope, rebuild, verify all checks, review findings and complete client acceptance. No January release date or member-view scope is settled.
