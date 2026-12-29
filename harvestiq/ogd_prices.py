"""Price-only OGD import; independent of the complete price+arrivals gate."""
import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path

from .market_quality import START, END, MARKETS

SOURCE_URL = 'https://www.data.gov.in/resource/variety-wise-daily-market-prices-data-commodity'
UNIT_REFERENCE = 'https://agmarknet.gov.in/DailyDataEntry/UserManual.pdf'
ALIASES = {
    ('NCT of Delhi', 'Delhi', 'APMC Azadpur'): 'Azadpur',
    ('NCT of Delhi', 'Delhi', 'Azadpur APMC'): 'Azadpur',
    ('Himachal Pradesh', 'Shimla', 'SMY Parala'): 'Parala',
    ('Himachal Pradesh', 'Shimla', 'SMY Bhattakufar'): 'Bhattakufar',
    ('Chandigarh', 'Chandigarh', 'Chandigarh'): 'Chandigarh',
    ('Chandigarh', 'Chandigarh', 'APMC Chandigarh'): 'Chandigarh',
}
FIELDS = ['date', 'market', 'variety', 'grade', 'min_rs_qtl', 'modal_rs_qtl', 'max_rs_qtl']
REQUIRED = {'Arrival_Date', 'Commodity', 'District', 'Grade', 'Market', 'Max_Price',
            'Min_Price', 'Modal_Price', 'State', 'Variety'}


def import_prices(paths, out, download_date):
    """Retain source grade; collapse identical aliases, quarantine conflicting quotes."""
    date.fromisoformat(download_date)
    grouped = defaultdict(list)
    sources, invalid, excluded = [], [], Counter()
    counts = Counter()
    for path in map(Path, paths):
        raw = path.read_bytes()
        with path.open(encoding='utf-8-sig', newline='') as f:
            reader = csv.DictReader(f)
            if not REQUIRED.issubset(reader.fieldnames or []):
                raise ValueError(f'Missing required OGD columns: {path.name}')
            n = 0
            for line, r in enumerate(reader, 2):
                n += 1
                market = ALIASES.get(tuple((r.get(k) or '').strip() for k in ('State','District','Market')))
                if market is None or (r.get('Commodity') or '').strip().casefold() != 'apple':
                    excluded['other_market_or_commodity'] += 1
                    continue
                try:
                    day = datetime.strptime(r['Arrival_Date'], '%d/%m/%Y').date()
                    if not START <= day <= END:
                        excluded['outside_period'] += 1
                        continue
                    counts[market] += 1
                    variety, grade = r['Variety'].strip(), r['Grade'].strip()
                    prices = tuple(Decimal(r[k]) for k in ('Min_Price','Modal_Price','Max_Price'))
                    if not variety or not grade or not all(v.is_finite() for v in prices):
                        raise ValueError('Missing grade, variety or nonfinite price')
                    if not 0 < prices[0] <= prices[1] <= prices[2]:
                        raise ValueError('Invalid price order')
                    grouped[(day.isoformat(),market,variety,grade)].append(prices)
                except (ValueError, InvalidOperation, TypeError, AttributeError):
                    invalid.append({'file':path.name,'line':line,'market':market})
            sources.append({'file':path.name,'sha256':hashlib.sha256(raw).hexdigest(),'rows':n})
    rows, conflicts, duplicates = [], [], Counter()
    for key, prices in sorted(grouped.items()):
        if len(set(prices)) != 1:
            conflicts.append(dict(zip(FIELDS[:4],key)))
            continue
        duplicates[key[1]] += len(prices)-1
        rows.append(dict(zip(FIELDS,(*key,*[format(v,'f') for v in prices[0]]))))
    if not rows:
        raise ValueError('No valid required market price observations')
    all_days = {(START+timedelta(days=i)).isoformat() for i in range((END-START).days+1)}
    coverage = {}
    for m in (*MARKETS,'Chandigarh'):
        market_rows = [r for r in rows if r['market']==m]
        days = {r['date'] for r in market_rows}
        coverage[m] = {'source_rows':counts[m], 'valid_unique_rows':len(market_rows),
                       'identical_duplicates_removed':duplicates[m], 'days_present':len(days),
                       'days_missing':len(all_days-days),'missing_dates':sorted(all_days-days)}
    quality = {'status':'price_only_provisional','source_url':SOURCE_URL,
               'download_date':download_date,'unit_reference':UNIT_REFERENCE,
               'price_unit':'INR/quintal (Agmarknet standard; no unit column in this export)',
               'arrivals_status':'not provided in these exports; do not impute',
               'sources':sources,'coverage':coverage,'excluded':dict(excluded),
               'invalid':invalid,'conflicting_keys':conflicts,'valid_unique_rows':len(rows)}
    out = Path(out)
    out.mkdir(parents=True,exist_ok=True)
    with (out/'ogd_price_quotes.csv').open('w',encoding='utf-8',newline='') as f:
        writer = csv.DictWriter(f,fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    quality['mapped_sha256'] = hashlib.sha256((out/'ogd_price_quotes.csv').read_bytes()).hexdigest()
    (out/'ogd_price_quality.json').write_text(json.dumps(quality,indent=2)+'\n',encoding='utf-8')
    return quality


def load_quotes(out):
    """Verify derived CSV hash before use; return pandas data and provenance."""
    import pandas as pd
    out = Path(out)
    meta = json.loads((out/'ogd_price_quality.json').read_text(encoding='utf-8'))
    path = out/'ogd_price_quotes.csv'
    if hashlib.sha256(path.read_bytes()).hexdigest() != meta['mapped_sha256']:
        raise ValueError('OGD derived CSV hash mismatch; rerun import')
    return pd.read_csv(path), meta


def compare_lots(lots, public):
    """One output per eligible lot; net vs public modal, not a grower assignment.

    CA store uses the mean of unique Azadpur daily modal quotes in the sale
    month for the same variety, an explicit provisional benchmark assumption.
    Other markets use exact market/day/variety. No missing quote is imputed.
    """
    import pandas as pd
    cols=['lot_code','market','variety','size','dispatch_date','quantity_kg',
          'net_value','commission','freight','labour']
    g=lots[cols].copy()
    if not g.lot_code.is_unique:
        raise ValueError('Eligible lot code must be unique')
    g['net_per_kg']=g.net_value/g.quantity_kg
    g['dispatch_date']=pd.to_datetime(g.dispatch_date).dt.strftime('%Y-%m-%d')
    g['sale_month']=g.dispatch_date.str[:7]
    g['variety_key']=g.variety.str.casefold()
    q=public.copy()
    q['variety_key']=q.variety.str.casefold()
    q['date']=pd.to_datetime(q.date).dt.strftime('%Y-%m-%d')
    q['sale_month']=q.date.str[:7]
    q['public_modal_per_kg']=pd.to_numeric(q.modal_rs_qtl)/100
    q=q.rename(columns={'grade':'public_grade','date':'dispatch_date'})
    keys=['market','variety_key','dispatch_date']
    q=q.loc[~q.duplicated(keys,keep=False)]
    daily=g[g.market!='CA store'].merge(
        q[keys+['public_grade','public_modal_per_kg']],on=keys,how='left',
        validate='many_to_one')
    daily['benchmark_market']=daily.market
    daily['benchmark_days']=daily.public_modal_per_kg.notna().astype(int)
    daily['match_status']=daily.public_modal_per_kg.notna().map({
        True:'Exact market/day/variety; public grade vs size unverified',
        False:'Unmatched: no unique public market/day/variety quote'})
    month_keys=['sale_month','variety_key']
    monthly=q[q.market=='Azadpur'].groupby(month_keys,as_index=False).agg(
        public_modal_per_kg=('public_modal_per_kg','mean'),
        benchmark_days=('dispatch_date','nunique'))
    ca=g[g.market=='CA store'].merge(monthly,on=month_keys,how='left',validate='many_to_one')
    ca['benchmark_market']='Azadpur'
    ca['public_grade']='Mixed/unspecified; daily unique variety quotes'
    ca['benchmark_days']=ca.benchmark_days.fillna(0).astype(int)
    ca['match_status']=ca.public_modal_per_kg.notna().map({
        True:'Azadpur sale-month mean of unique daily quotes (provisional)',
        False:'Unmatched: no unique Azadpur quote in sale month'})
    result=pd.concat([daily,ca],ignore_index=True)
    result['net_gap_per_kg']=result.net_per_kg-result.public_modal_per_kg
    assert len(result)==len(g) and result.lot_code.is_unique
    return result.drop(columns=['variety_key']).sort_values('lot_code').reset_index(drop=True)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source',required=True,nargs='+',type=Path)
    p.add_argument('--download-date',required=True)
    p.add_argument('--out',type=Path,default=Path('outputs'))
    a = p.parse_args()
    q = import_prices(a.source,a.out,a.download_date)
    print(json.dumps({
        'status':q['status'],'valid_unique_rows':q['valid_unique_rows'],
        'coverage':{m:{k:v for k,v in s.items() if k!='missing_dates'} for m,s in q['coverage'].items()},
        'invalid_count':len(q['invalid']),'conflicting_count':len(q['conflicting_keys'])},indent=2))


if __name__ == '__main__':
    main()
