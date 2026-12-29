# Daily market arrivals (all grades)

Official source: [Agmarknet 2.0 All Type of Report](https://agmarknet.gov.in/alltypeofreports).
Select Market Wise, Fruits, Apple, Both Arrival Quantity & Weighted Average Modal prices,
Date Wise, 2025-12-01 to 2026-11-30, and the required markets. Download original CSV files.
The official exports explicitly label arrival quantities as Metric Tonnes and modal prices
as Rs./Quintal. They contain market-day all-grades totals, not variety-specific quantities.
Never distribute or duplicate these totals across individual society sizes or public grades.

Copy unedited CSVs into the locally ignored data/market directory, named
azadpur_arrivals.csv and shimla_arrivals.csv. Then run:

```powershell
python -m harvestiq.ogd_arrivals --source data/market/azadpur_arrivals.csv data/market/shimla_arrivals.csv --download-date 2026-12-30
python -m pytest -q
python -m streamlit run app.py
```

Use the actual download date if different. The importer validates explicit units,
period, required markets, positive prices, nonnegative arrivals, and market-day uniqueness.
Conflicting duplicate keys are quarantined. Separate local output CSV and JSON preserve
source and derived hashes, coverage and any invalid rows. Missing days are not zero-filled.
The Market arrivals tab plots reported daily amounts and monthly reported-day totals,
with all-grades weighted modal prices converted to INR/kg. Market and date filters apply;
variety and society size filters do not. Original processed client data remains private.

Market-day arrivals complement the variety-level price-only OGD import; a many-to-one
market-date match does not establish variety- or size-level arrival quantities.
Source values and outstanding client business rules remain subject to acceptance.
