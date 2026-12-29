# Architecture
Read-only source archive -> schema and row ledger -> conservative normalization -> Pandera checks -> Parquet -> DuckDB SQL -> Streamlit.

The pipeline preserves original source files and records explicit reasons for held rows. Market comparisons use weighted values and matched variety, size and week. Public data requires original-file provenance and is never invented or imputed. Member identity and payment confirmation require client review.

Use synthetic tests in CI. Private data and derived outputs stay on approved local storage.
