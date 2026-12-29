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
    for m in MARKETS:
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
    """A unique day/market/variety quote only; public grade is NOT society size."""
    import pandas as pd
    g = lots.groupby(['market','variety','size','dispatch_date'],as_index=False).agg(
        kg=('quantity_kg','sum'), gross_value=('gross_value','sum'))
    g['gross_per_kg'] = g.gross_value/g.kg
    g['dispatch_date'] = pd.to_datetime(g.dispatch_date).dt.strftime('%Y-%m-%d')
    g['variety_key'] = g.variety.str.casefold()
    q = public.copy()
    q['variety_key'] = q.variety.str.casefold()
    q = q.rename(columns={'date':'dispatch_date','grade':'public_grade'})
    keys = ['market','variety_key','dispatch_date']
    # Multiple grades or case collisions are ambiguous; no arbitrary selection.
    q = q.loc[~q.duplicated(keys,keep=False)].copy()
    for col in ('min','modal','max'):
        q[f'public_{col}_per_kg'] = q[f'{col}_rs_qtl']/100
    cols = ['public_grade','public_min_per_kg','public_modal_per_kg','public_max_per_kg']
    g = g.merge(q[keys+cols],on=keys,how='left',validate='many_to_one')
    g['gross_gap_per_kg'] = g.gross_per_kg-g.public_modal_per_kg
    g['match_status'] = g.public_modal_per_kg.notna().map({
        True:'Day/market/variety match; grade vs size unverified',
        False:'No unique matching public quote'})
    return g.drop(columns=['gross_value','variety_key'])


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
