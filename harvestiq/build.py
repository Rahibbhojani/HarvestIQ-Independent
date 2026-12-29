from __future__ import annotations
import argparse, hashlib, json
from pathlib import Path
import pandas as pd
import duckdb
from .clean import load_and_clean
from .schema import validate
from .market_quality import check_market,REQUIRED,MARKETS,START,END

ROOT=Path(__file__).resolve().parents[1]
PUBLIC_COLS=['date','market','commodity','variety','min_rs_qtl','modal_rs_qtl','max_rs_qtl','arrivals','arrivals_unit']
TABLES=['lot_measures','weekly_metrics','matched_markets','gross_vs_public','agent_delays','variety_size_share']

def market_data(mapped=None, provenance=None):
    if mapped is None:
        return pd.DataFrame({c:pd.Series(dtype='float64' if c in ('min_rs_qtl','modal_rs_qtl','max_rs_qtl','arrivals') else 'str') for c in PUBLIC_COLS}), {'status':'missing_market_data','valid_rows':0,'coverage':{m:{'days_present':0,'days_missing':365,'missing_dates':pd.date_range(START,END).strftime('%Y-%m-%d').tolist()} for m in MARKETS}}
    if provenance is None: raise ValueError('Mapped public prices require provenance JSON')
    meta=json.loads(Path(provenance).read_text())
    for key in ['source_url','download_date','raw_file','raw_sha256','mapping_notes']:
        if not meta.get(key): raise ValueError('Public market provenance missing '+key)
    raw=Path(provenance).parent/meta['raw_file']
    if not raw.is_file() or hashlib.sha256(raw.read_bytes()).hexdigest()!=meta['raw_sha256']:
        raise ValueError('Original public download missing or hash mismatch')
    quality=check_market(mapped)
    if not quality['schema_valid'] or quality['errors'] or not quality['valid_rows']:
        raise ValueError('Market data validation failed; correct mapping code, never edit raw download')
    p=pd.read_csv(mapped,keep_default_na=False)[PUBLIC_COLS]
    for c in ['min_rs_qtl','modal_rs_qtl','max_rs_qtl','arrivals']: p[c]=pd.to_numeric(p[c])
    for c in ['market','variety','commodity','arrivals_unit']: p[c]=p[c].str.strip()
    quality['status']='validated_mapped_data_coverage_review_required'; quality['provenance']={k:meta[k] for k in ['source_url','download_date','raw_sha256','mapping_notes']}
    return p,quality

def build(client_zip,out,mapped=None,provenance=None):
    out=Path(out); out.mkdir(exist_ok=True,parents=True)
    p,ledger,source=load_and_clean(client_zip)
    if p.empty: raise ValueError('No usable lots; fix approved rules before continuing')
    p=validate(p)
    public,quality=market_data(mapped,provenance)
    p.to_parquet(out/'pattis.parquet',index=False)
    public.to_parquet(out/'public_prices.parquet',index=False)
    ledger.to_csv(out/'row_ledger.csv',index=False)
    months=ledger.groupby(['file','status']).size().unstack(fill_value=0).reset_index()
    months=months.set_index('file').reindex([m['file'] for m in source['months']],fill_value=0).reset_index()
    months['total_rows']=months.drop(columns='file').sum(axis=1)
    assert months.total_rows.tolist()==[m['source_rows'] for m in source['months']]
    months.to_csv(out/'monthly_reconciliation.csv',index=False)
    p[['market']].drop_duplicates().sort_values('market').to_parquet(out/'markets.parquet',index=False)
    p[['size']].drop_duplicates().sort_values('size').to_parquet(out/'sizes.parquet',index=False)
    p[['agent_code']].dropna().drop_duplicates().sort_values('agent_code').to_parquet(out/'agents.parquet',index=False)
    pd.DataFrame({'date':pd.date_range(START,END).strftime('%Y-%m-%d')}).to_parquet(out/'calendar.parquet',index=False)
    # No member table until identity field is confirmed. No false farmer attribution.
    con=duckdb.connect()
    for name in ['pattis','public_prices']:
        # Only paths are interpolated after escaping single quotes.
        path=str((out/f'{name}.parquet').resolve()).replace("'","''")
        con.execute(f"CREATE VIEW {name} AS SELECT * FROM read_parquet('{path}')")
    con.execute((ROOT/'sql/analytics.sql').read_text())
    for name in TABLES:
        data=con.execute(f'SELECT * FROM {name} ORDER BY ALL').df()
        data.to_parquet(out/f'{name}.parquet',index=False)
    summary=con.execute('SELECT count(*) lots, sum(quantity_kg) kg, sum(gross_value) gross, sum(net_value) net, sum(net_value)/sum(quantity_kg) net_per_kg FROM lot_measures').fetchone()
    matches=con.execute('SELECT count(*) FROM matched_markets').fetchone()[0]
    public_matches=con.execute('SELECT count(*) FROM gross_vs_public WHERE public_modal_per_kg IS NOT NULL').fetchone()[0]
    # Aggregate data only, no raw row values.
    issues=ledger.reason_codes.str.split(';').explode().value_counts().to_dict()
    report={'freight_rule_version':'column_then_remarks_v1','design_rule_version':'net_el_xl_v2','stage':'provisional independent build – client rules not approved','source_rows':len(ledger),'source_hashes':source['months'],'status_counts':ledger.status.value_counts().to_dict(),'reason_counts':issues,'market_quality':quality,
            'measures':dict(zip(['lots','kg','gross','net','net_per_kg'],summary)),
            'matched_weekly_pairs':matches,'public_quote_matches':public_matches,
            'release_ready':False,'release_blockers':['Client design and outstanding rule approvals','Member identity and full payment definition unresolved','Public price provenance and actual coverage review','Team repository and release acceptance']}
    assert sum(report['status_counts'].values())==len(ledger)
    (out/'quality_report.json').write_text(json.dumps(report,indent=2)+'\n')
    con.close()
    return report

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--client-zip',required=True,type=Path); ap.add_argument('--out',type=Path,default=ROOT/'outputs'); ap.add_argument('--market-csv',type=Path); ap.add_argument('--provenance',type=Path); args=ap.parse_args()
    r=build(args.client_zip,args.out,args.market_csv,args.provenance)
    print(json.dumps({k:r[k] for k in ('stage','source_rows','status_counts','measures','matched_weekly_pairs','public_quote_matches','release_ready')},indent=2))
if __name__=='__main__': main()
