"""Independent rule-engine. All unapproved assumptions are visible in the decision log."""
import csv
import io
import re
import zipfile
from collections import Counter
from datetime import timedelta
from decimal import Decimal as D, ROUND_HALF_UP
import pandas as pd
from .audit import audit,parse_date,positive,COLUMNS
from .metrics import kilograms,gross_per_kg,net_realisation

MAP_MARKET={'azadpur':'Azadpur','delhi azadpur':'Azadpur','parala':'Parala','bhattakufar':'Bhattakufar','shimla (bhattakufar)':'Bhattakufar','chandigarh':'Chandigarh','ca store':'CA store'}
MAP_VARIETY={k:v for v,ks in {'Royal Delicious':['royal','rd','delicious','royal delicious'],'Red Gold':['red gold','rg'],'Gala':['gala','galla'],'Royal Gala':['royal gala'],'Granny Smith':['granny','gs','granny smith'],'Golden':['golden']}.items() for k in ks}
MAP_GRADE={'el':'XL','extra large':'XL','xl':'XL','l':'L','large':'L','m':'M','medium':'M','s':'S','small':'S','es':'ES','extra small':'ES','pittu':'Pittu','pitto':'Pittu'}
OUT=['lot_code','source_month','dispatch_date','week_start','market','variety','size','agent_code','quantity_kg','gross_value','commission','freight','labour','net_value','payment_days','payment_status','amount_relative_error']
LEDGER=['file','csv_line','status','reason_codes']

def parse_freight(s):
    m=re.fullmatch(r'(\d+(?:\.\d+)?)/(kg|box)',s.strip().lower())
    if not m: return None
    return D(m[1])/(24 if m[2]=='box' else 1)

def parse_percent(s):
    m=re.fullmatch(r'(\d+(?:\.\d+)?)%?',s.strip())
    return D(m[1]) if m and D(m[1])<=100 else None

def normalize(r,lot,agent):
    reasons=[]; corrections=[]
    market=MAP_MARKET.get(r['MARKET'].lower().strip())
    variety=MAP_VARIETY.get(r['VARIETY'].lower().strip())
    size=MAP_GRADE.get(r['GRADE'].lower().strip())
    dt=parse_date(r['TXN_DATE'])
    if not all((market,variety,size,dt)): return None,['invalid_or_unknown_category_or_dispatch_date'],[]
    if r['GRADE'].strip().lower() in {'el','extra large'}: corrections.append('EL_XL_combined_client_rule')
    if not all(positive(r[c]) for c in ('QTY','RATE','AMOUNT')): return None,['invalid_numeric_value'],[]
    try:
        kg=kilograms(r['QTY'],r['UNIT'].lower().strip())
        rate=gross_per_kg(r['RATE'])
    except ValueError: return None,['quantity_or_rate_outside_rules'],[]
    if r['UNIT'].lower()=='crates' and D(r['RATE'])>=300:
        return None,['crate_rate_basis_pending'],[]
    if r['UNIT'].lower()!='kg': corrections.append('quantity_converted_to_kg')
    if D(r['RATE'])>=300: corrections.append('rate_converted_per_box_to_kg')
    # Amount is a cross-check only, not automatically replaced with a guessed net or gross amount.
    implied=kg*rate
    delta=abs(D(r['AMOUNT'])-implied)/implied
    if delta>D('0.01'): return None,['recorded_amount_mismatch_over_1pct'],[]
    if delta>0: corrections.append('recorded_amount_rounding_difference')
    # Client clarification: column is authoritative; remarks only when blank.
    # Never infer missing units or market defaults.
    fc=r['FREIGHT'].strip(); rawremarks=r['REMARKS'].lower()
    remarks_values={parse_freight(m) for m in re.findall(r'freight\s+(\d+(?:\.\d+)?/(?:kg|box))',rawremarks)}
    if fc:
        freight=parse_freight(fc)
        if freight is None: return None,['unresolved_freight_unit'],[]
        if any(x != freight for x in remarks_values):
            corrections.append('freight_column_overrides_remark')
    else:
        if len(remarks_values)>1: return None,['conflicting_freight_remarks'],[]
        if not remarks_values: return None,['missing_explicit_freight'],[]
        freight=next(iter(remarks_values))
        corrections.append('freight_from_remarks_column_blank')
    cc=r['COMMISSION'].strip(); commission=parse_percent(cc) if cc else None
    if cc and commission is None: return None,['invalid_commission'],[]
    rm2=re.search(r'commission\s+(\d+(?:\.\d+)?%)',rawremarks)
    cr=parse_percent(rm2[1]) if rm2 else None
    if commission is not None and cr is not None and commission!=cr: return None,['conflicting_commission_remark'],[]
    if commission is None: commission=cr
    if commission is None:
        commission=D(6 if market=='Azadpur' else 5); corrections.append('BRD_default_commission')
    result=net_realisation(kg,rate,commission,freight,D(25)/24)
    if result['net']<0: return None,['negative_net_requires_review'],[]
    if (market!=r['MARKET'] or variety!=r['VARIETY'] or size!=r['GRADE']): corrections.append('category_normalised')
    pay=parse_date(r['PAY_DATE'])
    if not pay: payment_status='date_missing_or_invalid'; delay=None
    elif pay<dt: payment_status='date_before_dispatch'; delay=None
    else: payment_status='date_reported_full_payment_unverified'; delay=(pay-dt).days
    if delay is None: corrections.append('payment_delay_unavailable')
    if not agent: corrections.append('agent_code_unavailable')
    corrections.append('labour_BRD_default_25_per_box_equivalent')
    return dict(zip(OUT,[lot,dt.strftime('%Y-%m'),dt.isoformat(),(dt-timedelta(days=dt.weekday())).isoformat(),market,variety,size,agent,float(kg),float(result['gross']),float(result['commission']),float(result['freight']),float(result['labour']),float(result['net']),delay,payment_status,float(delta)])),reasons,corrections

def load_and_clean(path):
    summary,initial=audit(path)
    with zipfile.ZipFile(path) as z:
        records=[(name,i,r) for name in sorted(z.namelist()) for i,r in enumerate(csv.DictReader(io.StringIO(z.read(name).decode('utf-8-sig'))),2)]
    lookup={(r['file'],r['csv_line']):r for r in initial}
    # Source code may represent agents, not farmer IDs. Publish only synthetic agent aliases.
    codes=sorted({r['PARTY_CODE'] for _,_,r in records if r['PARTY_CODE'].strip()})
    aliases={c:f'AG{idx:03}' for idx,c in enumerate(codes,1)}
    clean=[]; ledger=[]
    for idx,(name,line,r) in enumerate(records,1):
        flags=lookup[(name,line)]['issue_codes'].split(';')
        reasons=[]; changes=[]
        if any(f in flags for f in ['exact_duplicate','test_marker','not_sale_patti','conflicting_transaction_ref','missing_transaction_ref','dispatch_month_mismatch']):
            result=None; reasons=[f for f in flags if f]
        else:
            result,reasons,changes=normalize(r,f'LOT{idx:05}',aliases.get(r['PARTY_CODE']))
        if result is None: status='set_aside'
        else:
            clean.append(result); status='loaded_with_correction' if changes else 'loaded'
        ledger.append(dict(zip(LEDGER,[name,line,status,';'.join(reasons+changes)])))
    p=pd.DataFrame(clean,columns=OUT)
    if not p.empty:
        p['payment_days']=pd.to_numeric(p['payment_days'],errors='coerce').astype('float64')
    l=pd.DataFrame(ledger,columns=LEDGER)
    assert len(l)==summary['totals']['source_rows']
    assert not l.duplicated(['file','csv_line']).any()
    assert set(zip(l.file,l.csv_line))==set(lookup)
    assert l.loc[l.status=='set_aside','reason_codes'].str.len().gt(0).all()
    assert len(p)==l.status.isin(['loaded','loaded_with_correction']).sum()
    return p,l,summary
