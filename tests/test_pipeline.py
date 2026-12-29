import csv
import io
import zipfile
from pathlib import Path
import pandas as pd
import pytest
from harvestiq.audit import COLUMNS,MONTHS
from harvestiq.clean import normalize
from harvestiq.build import build,market_data
from harvestiq.schema import validate

def synthetic():
    return dict(zip(COLUMNS,['T1','05-08-2026','Patti','A1','Synthetic agent','','','Royal','M','1','Boxes','100','2400','Azadpur','10-08-2026','','120/box','6%']))

def test_normalize():
    v,errors,corrections=normalize(synthetic(),'LOT00001','AG001')
    assert not errors and corrections
    assert v['quantity_kg']==24 and v['net_value']==2111 and v['payment_days']==5
    assert 'PARTY_NAME' not in v
@pytest.mark.parametrize('field,value,expected',[('FREIGHT','120','unresolved_freight_unit'),('RATE','6000','quantity_or_rate_outside_rules'),('AMOUNT','9999','recorded_amount_mismatch_over_1pct'),('COMMISSION','101%','invalid_commission')])
def test_hold_ambiguous(field,value,expected):
    r=synthetic();r[field]=value
    result,errors,_=normalize(r,'LOT00001','AG001')
    assert result is None and expected in errors

@pytest.mark.parametrize('column,remarks,expected,reason',[
    ('120/box','freight 110/box',120,'freight_column_overrides_remark'),
    ('','freight 40/box',40,'freight_from_remarks_column_blank'),
    ('0/kg','freight 5/kg',0,'freight_column_overrides_remark'),
])
def test_freight_precedence(column,remarks,expected,reason):
    r=synthetic();r.update(FREIGHT=column,REMARKS=remarks)
    result,errors,corrections=normalize(r,'LOT00001','AG001')
    assert not errors and result['freight']==expected and reason in corrections

@pytest.mark.parametrize('column,remarks,reason',[
    ('','','missing_explicit_freight'),
    ('120','freight 120/box','unresolved_freight_unit'),
    ('bad','freight 40/box','unresolved_freight_unit'),
    ('','freight 40/box; freight 50/box','conflicting_freight_remarks'),
])
def test_unresolved_freight(column,remarks,reason):
    r=synthetic();r.update(FREIGHT=column,REMARKS=remarks)
    result,errors,_=normalize(r,'LOT00001','AG001')
    assert result is None and reason in errors

def test_el_xl_equivalence():
    for grade in ['EL','XL','Extra Large']:
        r=synthetic();r['GRADE']=grade
        result,errors,_=normalize(r,'LOT00001','AG001')
        assert not errors and result['size']=='XL'

def fixture_zip(path):
    row=synthetic()
    with zipfile.ZipFile(path,'w') as z:
        for month in MONTHS:
            f=io.StringIO();w=csv.DictWriter(f,fieldnames=COLUMNS);w.writeheader()
            if month=='2026_08':
                w.writerow(row);w.writerow(row)
                r=row.copy();r.update(TXN_NO='T2',MARKET='Parala',FREIGHT='40/box',COMMISSION='5%');w.writerow(r)
            z.writestr(f'KHAGS_pattis_{month}.csv',f.getvalue())

def test_build(tmp_path):
    p=tmp_path/'input.zip';fixture_zip(p)
    out=tmp_path/'out';r=build(p,out)
    assert r['source_rows']==3 and r['measures']['lots']==2
    assert r['status_counts']['set_aside']==1
    ledger=pd.read_csv(out/'row_ledger.csv')
    assert len(ledger)==3 and not ledger.duplicated(['file','csv_line']).any()
    assert ledger.loc[ledger.status=='set_aside','reason_codes'].notna().all()
    assert len(pd.read_csv(out/'monthly_reconciliation.csv'))==12
    assert r['matched_weekly_pairs']==1 and r['public_quote_matches']==0
    assert pd.read_parquet(out/'gross_vs_public.parquet').public_modal_per_kg.isna().all()
    data=pd.read_parquet(out/'pattis.parquet')
    assert not {'PARTY_NAME','MOBILE','PARTY_CODE','TXN_NO'}.intersection(data.columns)
    copy=tmp_path/'out2';build(p,copy)
    assert (out/'row_ledger.csv').read_bytes()==(copy/'row_ledger.csv').read_bytes()
    assert pd.read_parquet(out/'weekly_metrics.parquet').equals(pd.read_parquet(copy/'weekly_metrics.parquet'))
    data.loc[0,'net_value']=99999
    with pytest.raises(ValueError): validate(data)
def test_market_provenance_missing(tmp_path):
    with pytest.raises(ValueError): market_data(tmp_path/'fake.csv')

def test_mapped_market_join(tmp_path):
    from harvestiq.map_market import map_source
    import json
    p=tmp_path/'input.zip';fixture_zip(p)
    raw=tmp_path/'public.csv'
    raw.write_text('D,M,C,V,L,P,H,A\n05-08-2026,Delhi Azadpur,Apple,Royal Delicious,7000,8000,9000,10\n',encoding='utf-8')
    cfg=tmp_path/'config.json'
    cfg.write_text(json.dumps({'source_url':'https://example.invalid/test-fixture','download_date':'2026-12-29','source_price_unit':'Rs/quintal','date_format':'%d-%m-%Y','columns':dict(zip(['date','market','commodity','variety','min_rs_qtl','modal_rs_qtl','max_rs_qtl','arrivals'],['D','M','C','V','L','P','H','A'])),'constants':{'arrivals_unit':'tonnes'},'market_map':{'Delhi Azadpur':'Azadpur'}}))
    mapped=tmp_path/'mapped.csv';meta=tmp_path/'provenance.json'
    map_source(raw,cfg,mapped,meta)
    out=tmp_path/'out';r=build(p,out,mapped,meta)
    assert r['public_quote_matches']==1
    g=pd.read_parquet(out/'gross_vs_public.parquet')
    a=g[g.market=='Azadpur'].iloc[0]
    assert a.public_modal_per_kg==80 and a.gross_gap_per_kg==20
    raw.write_text('changed',encoding='utf-8')
    with pytest.raises(ValueError): market_data(mapped,meta)
