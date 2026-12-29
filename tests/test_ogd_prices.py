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
                  'dispatch_date':day,'quantity_kg':100,'gross_value':9000}
                  for day in ['2026-08-05','2026-08-06','2026-08-07']])
            g=compare_lots(lots,public)
            self.assertEqual(len(g),3)
            self.assertEqual(g.public_modal_per_kg.notna().sum(),1)
            self.assertEqual(g.loc[0,'gross_gap_per_kg'],10)
            self.assertEqual(g.loc[0,'public_grade'],'Grade A')
            self.assertTrue(g.loc[1:,'public_modal_per_kg'].isna().all())
            (root/'ogd_price_quotes.csv').write_text('corrupt')
            with self.assertRaises(ValueError):
                load_quotes(root)

if __name__=='__main__':
    unittest.main()
