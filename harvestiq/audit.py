"""Read-only initial assessment. No personal values are exported."""
import argparse
import csv
import hashlib
import io
import json
import math
import re
import zipfile
from collections import Counter
from datetime import datetime
from pathlib import Path

COLUMNS = 'TXN_NO TXN_DATE TYPE PARTY_CODE PARTY_NAME MOBILE VILLAGE VARIETY GRADE QTY UNIT RATE AMOUNT MARKET PAY_DATE REMARKS FREIGHT COMMISSION'.split()
MONTHS = ['2025_12'] + [f'2026_{m:02}' for m in range(1, 12)]
SALE_TYPES = {'patti', 'sale', 'agent patti'}
VARIETIES = {'royal', 'rd', 'delicious', 'royal delicious', 'red gold', 'rg', 'gala', 'galla', 'royal gala', 'granny', 'gs', 'granny smith', 'golden'}
GRADES = {'el','xl','extra large','l','large','m','medium','s','small','es','extra small','pittu','pitto'}
MARKETS = {'azadpur','delhi azadpur','parala','bhattakufar','shimla (bhattakufar)','chandigarh','ca store','society shed'}


def parse_date(value):
    for fmt in ('%d-%m-%Y', '%Y-%m-%d', '%d/%m/%y', '%d-%b-%y'):
        try:
            return datetime.strptime(value.strip(), fmt).date()
        except ValueError:
            continue
    return None


def positive(value):
    try:
        v = float(value)
        return math.isfinite(v) and v > 0
    except (TypeError, ValueError):
        return False


def audit(path):
    result = {'stage':'provisional read-only input audit; not an approved clean dataset', 'months':[], 'totals':{}, 'issue_counts':{}}
    records = []
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        expected = [f'KHAGS_pattis_{m}.csv' for m in MONTHS]
        if sorted(names) != sorted(expected):
            raise ValueError('Expected exactly the twelve monthly CSV filenames; no extras')
        for name in expected:
            payload = z.read(name)
            reader = csv.DictReader(io.StringIO(payload.decode('utf-8-sig')))
            if reader.fieldnames != COLUMNS:
                raise ValueError(f'Unexpected schema in {name}')
            rows = list(reader)
            if any(None in r or any(v is None for v in r.values()) for r in rows):
                raise ValueError(f'Malformed CSV row in {name}')
            result['months'].append({'file':name,'sha256':hashlib.sha256(payload).hexdigest(),'source_rows':len(rows),'status_counts':{}})
            records.extend((name,i,r) for i,r in enumerate(rows,2))
    seen = set(); ids = Counter(); dedup = []
    for _,_,r in records:
        k = tuple(r[c] for c in COLUMNS)
        if k not in seen:
            ids[r['TXN_NO']] += 1; seen.add(k)
    seen.clear(); monthly = {m['file']:Counter() for m in result['months']}; issues=Counter()
    for name,i,r in records:
        k = tuple(r[c] for c in COLUMNS); flags=[]
        duplicate = k in seen; seen.add(k)
        if duplicate: flags.append('exact_duplicate')
        if re.search(r'\btest\b',r['PARTY_NAME'],re.I): flags.append('test_marker')
        if r['TYPE'].strip().lower() not in SALE_TYPES: flags.append('not_sale_patti')
        if not r['TXN_NO'].strip(): flags.append('missing_transaction_ref')
        if not duplicate and ids[r['TXN_NO']]>1: flags.append('conflicting_transaction_ref')
        for c in ('QTY','RATE','AMOUNT'):
            if not positive(r[c]): flags.append('invalid_'+c.lower())
        if positive(r['RATE']) and float(r['RATE'])>5000: flags.append('rate_outside_rule')
        if r['UNIT'].strip().lower() not in {'kg','boxes','crates'}: flags.append('unknown_unit')
        if r['MARKET'].strip().lower() not in MARKETS: flags.append('unknown_market')
        if r['VARIETY'].strip().lower() not in VARIETIES: flags.append('unknown_variety')
        if r['GRADE'].strip().lower() not in GRADES: flags.append('unknown_grade')
        date = parse_date(r['TXN_DATE']); pay = parse_date(r['PAY_DATE'])
        if date is None: flags.append('bad_dispatch_date')
        elif date.strftime('%Y_%m') not in name: flags.append('dispatch_month_mismatch')
        if not r['PAY_DATE'].strip(): flags.append('payment_date_missing')
        elif pay is None: flags.append('bad_payment_date')
        elif date and pay<date: flags.append('payment_before_dispatch')
        if not r['PARTY_CODE'].strip(): flags.append('party_code_missing')
        if r['FREIGHT'].strip() and not re.fullmatch(r'\d+(?:\.\d+)?(?:/box|/kg)?',r['FREIGHT'].strip()): flags.append('freight_unparsed')
        if r['FREIGHT'].strip() and re.fullmatch(r'\d+(?:\.\d+)?',r['FREIGHT'].strip()): flags.append('freight_unit_unspecified')
        if r['COMMISSION'].strip() and not re.fullmatch(r'\d+(?:\.\d+)?%?',r['COMMISSION'].strip()): flags.append('commission_unparsed')
        issues.update(flags)
        status = ('set_aside_candidate' if any(x in flags for x in ('exact_duplicate','test_marker','not_sale_patti')) else 'review_required' if flags else 'candidate_for_normalisation')
        monthly[name][status]+=1
        # No raw text, transaction reference, party code, names, or contact fields in the row ledger.
        dedup.append({'file':name,'csv_line':i,'status':status,'issue_codes':';'.join(flags)})
    totals=Counter()
    for m in result['months']:
        m['status_counts']=dict(monthly[m['file']]); assert sum(m['status_counts'].values())==m['source_rows']; totals.update(m['status_counts'])
    result['totals']={'source_rows':len(records),**dict(totals)}; result['issue_counts']=dict(sorted(issues.items()))
    assert sum(totals.values())==len(records)
    return result,dedup


def main():
    p=argparse.ArgumentParser(); p.add_argument('client_zip',type=Path); p.add_argument('--out',type=Path,default=Path('outputs')); args=p.parse_args()
    report,ledger=audit(args.client_zip); args.out.mkdir(parents=True,exist_ok=True)
    (args.out/'audit_summary.json').write_text(json.dumps(report,indent=2)+'\n')
    with (args.out/'row_ledger.csv').open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=['file','csv_line','status','issue_codes']); writer.writeheader(); writer.writerows(ledger)
    print(json.dumps(report['totals'],indent=2)); print('All monthly counts reconciled. Provisional audit only.')

if __name__=='__main__': main()
