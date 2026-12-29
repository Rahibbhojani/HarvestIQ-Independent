# Government daily price-only benchmark

Source: [data.gov.in variety-wise market prices](https://www.data.gov.in/resource/variety-wise-daily-market-prices-data-commodity).
Agmarknet's [manual](https://agmarknet.gov.in/DailyDataEntry/UserManual.pdf) documents standard INR/quintal prices. The export does not contain its own unit column; confirm against source metadata for acceptance.

Download the original Apple price CSVs for Delhi and Shimla districts between 2025-12-01 and 2026-11-30. Preserve unchanged files locally. Copy them into `data/market/` using names `azadpur_apple_prices.csv` and `shimla_apple_prices.csv`. This directory and generated outputs are ignored by Git.

From the project directory, with the virtual environment active:

```powershell
python -m harvestiq.ogd_prices --source data/market/azadpur_apple_prices.csv data/market/shimla_apple_prices.csv --download-date 2026-12-30
python -m pytest -q
python -m streamlit run app.py
```

Use the actual download date rather than the example if different. The import stores the original filenames, SHA-256 hashes, coverage, invalid/conflicting keys and output hash in a local JSON. It filters the three required markets, joins documented Azadpur alias names, preserves varieties and grades, removes identical duplicate quotes, and excludes conflicting keys. Missing days are reported, not set to zero.

The Public benchmark tab compares eligible lot net realisation per kg with unique daily public prices when market, variety and date match, except CA store: sale-month mean of unique daily Azadpur modal quotes for the same variety (provisional equal-day-weighted assumption). Chandigarh quotes require explicit supported Chandigarh source labels; missing quotes leave individual eligible lots unmatched. It preserves public grade and society size independently. Different public grades on the same date/market/variety are not arbitrarily selected. Comparison is indicative because grade-to-size compatibility is unconfirmed.

Arrivals quantity is unavailable in the price exports; this price-only path does not pass the existing full price+arrivals data gate or represent client acceptance. Keep all source downloads and output data private until authorized. The existing society build must already exist in outputs.
