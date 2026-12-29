"""Quality gate on a documented *derived* CSV (never alter downloaded raw files).
Mapping from the actual source and source metadata are separate tasks.
"""
import argparse
import csv
import json
from datetime import date, timedelta
from pathlib import Path
from decimal import Decimal, InvalidOperation

MARKETS=('Azadpur','Parala','Bhattakufar')
START=date(2025,12,1); END=date(2026,11,30)
REQUIRED={'date','market','commodity','variety','min_rs_qtl','modal_rs_qtl','max_rs_qtl','arrivals','arrivals_unit'}

def check_market(path):
    dates={m:set() for m in MARKETS}; seen=set(); errors=[]; accepted=0
    with open(path,encoding='utf-8-sig',newline='') as f:
        reader=csv.DictReader(f)
        if not REQUIRED.issubset(reader.fieldnames or []):
            return {'schema_valid':False,'valid_rows':0,'errors':['Missing required source-mapping columns'],'coverage':{}}
        for line,r in enumerate(reader,2):
            try:
                day=date.fromisoformat(r['date'])
                m=r['market'].strip(); variety=r['variety'].strip().lower()
                if m not in MARKETS or r['commodity'].strip().lower()!='apple' or not variety or not START<=day<=END:
                    raise ValueError('Outside required market, commodity, variety or period')
                lo,mid,hi,arr=(Decimal(r[k]) for k in ('min_rs_qtl','modal_rs_qtl','max_rs_qtl','arrivals'))
                if not all(v.is_finite() for v in (lo,mid,hi,arr)) or not 0<lo<=mid<=hi or arr<0:
                    raise ValueError('Invalid prices or arrivals')
                if r['arrivals_unit'].strip().lower() not in {'tonnes','quintals'}: raise ValueError('Unknown arrivals unit')
                key=(day,m,variety)
                if key in seen: raise ValueError('Duplicate market, variety and date')
                seen.add(key); dates[m].add(day); accepted+=1
            except (ValueError,InvalidOperation,TypeError):
                errors.append(f'Invalid or duplicate market record at CSV line {line}')
    all_days={START+timedelta(days=i) for i in range((END-START).days+1)}
    coverage={m:{'days_present':len(ds),'days_missing':len(all_days-ds),'missing_dates':[d.isoformat() for d in sorted(all_days-ds)]} for m,ds in dates.items()}
    return {'schema_valid':True,'valid_rows':accepted,'errors':errors,'coverage':coverage,
            'note':'Missing days may be market closures or missing data; never imputed. Source provenance and coverage must be reviewed separately.'}

def main():
    parser=argparse.ArgumentParser(); parser.add_argument('mapped_csv',type=Path); parser.add_argument('--out',type=Path,default=Path('outputs/market_quality.json')); a=parser.parse_args()
    report=check_market(a.mapped_csv); a.out.parent.mkdir(exist_ok=True,parents=True); a.out.write_text(json.dumps(report,indent=2)+'\n')
    print('Valid market rows:',report['valid_rows']); print('Errors:',len(report['errors']))
    if not report['schema_valid'] or report['errors'] or not report['valid_rows']: raise SystemExit(1)

if __name__=='__main__': main()
