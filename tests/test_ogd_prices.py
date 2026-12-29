import csv
import tempfile
import unittest
from pathlib import Path
import pandas as pd
from harvestiq.ogd_prices import import_prices,load_quotes,compare_lots

class OGDTests(unittest.TestCase):
    def test_import_aliases_grades_and_conflicts(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            path=root/'raw.csv'
            def row(m,day,grade,modal):
                return {'Arrival_Date':day,'Commodity':'Apple','District':'Delhi',
                        'Grade':grade,'Market':m,'Max_Price':'10000','Min_Price':'5000',
                        'Modal_Price':modal,'State':'NCT of Delhi','Variety':'Royal Delicious'}
            rows=[row('Azadpur APMC','05/08/2026','Grade A','8000'),
                  row('APMC Azadpur','05/08/2026','Grade A','8000'),
                  row('APMC Azadpur','06/08/2026','Grade A','7500'),
                  row('Azadpur APMC','06/08/2026','Grade A','8000'),
                  row('APMC Azadpur','07/08/2026','Grade A','8000'),
                  row('APMC Azadpur','07/08/2026','Grade B','7000'),
                  row('APMC Azadpur','08/08/2026','Grade A','11000')]
            with path.open('w',newline='') as f:
                writer=csv.DictWriter(f,fieldnames=list(rows[0]))
                writer.writeheader();writer.writerows(rows)
            report=import_prices([path],root,'2026-12-30')
            self.assertEqual(report['valid_unique_rows'],3)
            self.assertEqual(report['coverage']['Azadpur']['identical_duplicates_removed'],1)
            self.assertEqual(len(report['conflicting_keys']),1)
            self.assertEqual(len(report['invalid']),1)
            self.assertEqual(report['coverage']['Azadpur']['days_missing'],363)
            public,_=load_quotes(root)
            lots=pd.DataFrame([{'market':'Azadpur','variety':'Royal Delicious','size':'M',
                  'dispatch_date':day,'quantity_kg':100,'net_value':8500,'commission':300,'freight':100,'labour':100,'lot_code':f'LOT{i:05}'}
                  for i,day in enumerate(['2026-08-05','2026-08-06','2026-08-07'])])
            g=compare_lots(lots,public)
            self.assertEqual(len(g),3)
            self.assertEqual(g.public_modal_per_kg.notna().sum(),1)
            self.assertEqual(g.loc[0,'net_gap_per_kg'],5)
            self.assertEqual(g.loc[0,'public_grade'],'Grade A')
            self.assertTrue(g.loc[1:,'public_modal_per_kg'].isna().all())
            (root/'ogd_price_quotes.csv').write_text('corrupt')
            with self.assertRaises(ValueError):
                load_quotes(root)

    def test_ca_month_and_chandigarh_unmatched(self):
        public=pd.DataFrame([
            dict(date='2026-08-01',market='Azadpur',variety='Royal Delicious',grade='A',modal_rs_qtl=8000),
            dict(date='2026-08-20',market='Azadpur',variety='Royal Delicious',grade='A',modal_rs_qtl=10000),
            dict(date='2026-09-01',market='Azadpur',variety='Royal Delicious',grade='A',modal_rs_qtl=12000),
            dict(date='2026-08-05',market='Chandigarh',variety='Royal Delicious',grade='A',modal_rs_qtl=7000),
        ])
        base=dict(variety='Royal Delicious',size='XL',quantity_kg=100,net_value=6000,commission=400,freight=200,labour=100)
        lots=pd.DataFrame([dict(base,lot_code='LOT00001',market='CA store',dispatch_date='2026-08-05'),
            dict(base,lot_code='LOT00002',market='Chandigarh',dispatch_date='2026-08-06'),
            dict(base,lot_code='LOT00003',market='Chandigarh',dispatch_date='2026-08-05')])
        r=compare_lots(lots,public)
        self.assertEqual(len(r),3)
        self.assertEqual(r.loc[0,'public_modal_per_kg'],90)
        self.assertEqual(r.loc[0,'net_gap_per_kg'],-30)
        self.assertEqual(r.loc[0,'benchmark_days'],2)
        self.assertTrue(pd.isna(r.loc[1,'public_modal_per_kg']))
        self.assertEqual(r.loc[2,'public_modal_per_kg'],70)
        self.assertEqual(r.loc[2,'benchmark_market'],'Chandigarh')
        empty=compare_lots(lots,public.iloc[:0])
        self.assertEqual(len(empty),3)
        self.assertTrue(empty.public_modal_per_kg.isna().all())

if __name__=='__main__':
    unittest.main()
