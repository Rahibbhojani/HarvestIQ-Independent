"""Import official Agmarknet all-grades market-day arrival exports."""
import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path

from .market_quality import START, END, MARKETS
from .ogd_prices import ALIASES

SOURCE_URL = 'https://agmarknet.gov.in/alltypeofreports'
FIELDS = ['date','market','arrival_tonnes','weighted_modal_rs_qtl']
REQUIRED = {'State/UT','District','Market','Commodity Group','Commodity','Date',
            'Arrival Unit','Price Unit'}


def import_arrivals(paths, out, download_date):
    """Preserve market-day totals; never duplicate these across variety or grade."""
    date.fromisoformat(download_date)
    groups = defaultdict(list)
    sources, invalid, excluded = [], [], Counter()
    for path in map(Path, paths):
        with path.open(encoding='utf-8-sig', newline='') as f:
            reader = csv.reader(f)
            title = next(reader, [])
            header = next(reader, [])
            arrivals = [c for c in header if c.startswith('Arrival Quantity ')]
            modal = [c for c in header if c.startswith('Modal Price ')]
            if not REQUIRED.issubset(header) or len(arrivals)!=1 or len(modal)!=1:
                raise ValueError(f'Unexpected Agmarknet all-grades export schema: {path.name}')
            n=0
            for line, values in enumerate(reader, 3):
                if not values or not any(v.strip() for v in values):
                    continue
                if len(values)==1 and (values[0].startswith('Note:') or values[0].startswith('Weighted Average Price =')):
                    continue
                n+=1
                if len(values)!=len(header):
                    invalid.append({'file':path.name,'line':line,'reason':'malformed row'})
                    continue
                r=dict(zip(header,values))
                market=ALIASES.get(tuple(r[k].strip() for k in ('State/UT','District','Market')))
                if not market or r['Commodity'].strip().casefold()!='apple':
                    excluded['other_market_or_commodity']+=1
                    continue
                try:
                    day=datetime.strptime(r['Date'],'%d-%m-%Y').date()
                    if not START<=day<=END:
                        excluded['outside_period']+=1
                        continue
                    if r['Arrival Unit'].strip()!='Metric Tonnes' or r['Price Unit'].strip()!='Rs./Quintal':
                        raise ValueError('Unrecognized units')
                    qty, price=Decimal(r[arrivals[0]]),Decimal(r[modal[0]])
                    if not qty.is_finite() or not price.is_finite() or qty<0 or price<=0:
                        raise ValueError('Invalid quantity/price')
                    groups[(day.isoformat(),market)].append((qty,price))
                except (ValueError,InvalidOperation,TypeError) as exc:
                    invalid.append({'file':path.name,'line':line,'reason':str(exc)})
            sources.append({'file':path.name,'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
                            'rows':n,'report_title':' '.join(x for x in title if x.strip())})
    rows, conflicts, duplicates=[],[],Counter()
    for (day,market), vals in sorted(groups.items()):
        if len(set(vals))!=1:
            conflicts.append({'date':day,'market':market})
            continue
        duplicates[market]+=len(vals)-1
        rows.append(dict(zip(FIELDS,(day,market,*[format(v,'f') for v in vals[0]]))))
    if not rows:
        raise ValueError('No valid market-day arrivals')
    days={(START+timedelta(days=i)).isoformat() for i in range((END-START).days+1)}
    coverage={}
    for m in MARKETS:
        rr=[r for r in rows if r['market']==m]
        present={r['date'] for r in rr}
        coverage[m]={'days_reported':len(present),'days_missing':len(days-present),
                     'missing_dates':sorted(days-present),'duplicates_removed':duplicates[m],
                     'reported_arrival_tonnes':str(sum((Decimal(r['arrival_tonnes']) for r in rr),Decimal(0)))}
    out=Path(out);out.mkdir(exist_ok=True,parents=True)
    path=out/'ogd_arrivals.csv'
    with path.open('w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=FIELDS);w.writeheader();w.writerows(rows)
    report={'source_url':SOURCE_URL,'download_date':download_date,'sources':sources,
            'status':'market_day_all_grades_provisional','valid_rows':len(rows),
            'coverage':coverage,'invalid':invalid,'conflicting_keys':conflicts,'excluded':dict(excluded),
            'unit':'Metric Tonnes; Rs./Quintal','granularity':'market/date/commodity, all grades',
            'mapped_sha256':hashlib.sha256(path.read_bytes()).hexdigest()}
    (out/'ogd_arrivals_quality.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    return report


def load_arrivals(out):
    import pandas as pd
    out=Path(out);path=out/'ogd_arrivals.csv'
    meta=json.loads((out/'ogd_arrivals_quality.json').read_text(encoding='utf-8'))
    if hashlib.sha256(path.read_bytes()).hexdigest()!=meta['mapped_sha256']:
        raise ValueError('Arrival CSV hash mismatch; rerun import')
    return pd.read_csv(path),meta


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source',nargs='+',required=True,type=Path)
    p.add_argument('--download-date',required=True)
    p.add_argument('--out',type=Path,default=Path('outputs'))
    a=p.parse_args()
    r=import_arrivals(a.source,a.out,a.download_date)
    print(json.dumps({'status':r['status'],'valid_rows':r['valid_rows'],
                      'coverage':{m:{k:v for k,v in s.items() if k!='missing_dates'} for m,s in r['coverage'].items()},
                      'invalid_count':len(r['invalid']),'conflict_count':len(r['conflicting_keys'])},indent=2))


if __name__=='__main__':
    main()
