import csv
import tempfile
import unittest
from pathlib import Path
from harvestiq.ogd_arrivals import import_arrivals,load_arrivals

class ArrivalTests(unittest.TestCase):
    def test_market_date_units_duplicates_and_conflicts(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); raw=root/'report.csv'
            header=['State/UT','District','Market','Commodity Group','Commodity','Date',
                    'Arrival Quantity 01-12-2025 to 30-11-2026','Arrival Unit',
                    'Modal Price 01-12-2025 to 30-11-2026','Price Unit']
            def row(day,qty,market='APMC Azadpur',unit='Metric Tonnes'):
                return ['NCT of Delhi','Delhi',market,'Fruits','Apple',day,qty,unit,'8000','Rs./Quintal']
            with raw.open('w',newline='') as f:
                w=csv.writer(f)
                w.writerow(['All Type of Report (All Grades)'])
                w.writerow(header)
                w.writerows([row('01-08-2026','5'),row('01-08-2026','5','Azadpur APMC'),
                             row('02-08-2026','6'),row('02-08-2026','7'),
                             row('03-08-2026','10',unit='kg'),row('04-08-2026','-1'),
                             row('05-08-2026','0')])
                w.writerow([]);w.writerow(['Note:'])
                w.writerow(['Weighted Average Price = test'])
            result=import_arrivals([raw],root,'2026-12-30')
            self.assertEqual(result['valid_rows'],2)
            self.assertEqual(result['coverage']['Azadpur']['duplicates_removed'],1)
            self.assertEqual(len(result['conflicting_keys']),1)
            self.assertEqual(len(result['invalid']),2)
            self.assertEqual(result['coverage']['Azadpur']['days_missing'],363)
            a,_=load_arrivals(root)
            self.assertEqual(a.arrival_tonnes.sum(),5)
            self.assertEqual(len(a),2)
            (root/'ogd_arrivals.csv').write_text('tampered')
            with self.assertRaises(ValueError): load_arrivals(root)

if __name__=='__main__':
    unittest.main()
