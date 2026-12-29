import csv
import tempfile
import unittest
from pathlib import Path
from decimal import Decimal as D
from harvestiq.audit import parse_date,positive
from harvestiq.metrics import kilograms,gross_per_kg,net_realisation,weighted_net,modal_per_kg
from harvestiq.market_quality import check_market

class Tests(unittest.TestCase):
    def test_dates(self):
        expected='2026-08-03'
        for s in ('03-08-2026','2026-08-03','03/08/26','3-Aug-26'):
            self.assertEqual(parse_date(s).isoformat(),expected)
        self.assertIsNone(parse_date('31-02-2026'))
    def test_number(self):
        for v in ('nan','inf','-1','0','x'): self.assertFalse(positive(v))
    def test_quantity(self):
        self.assertEqual(kilograms(2,'Boxes'),48)
        self.assertEqual(kilograms(2,'Crates'),40)
        self.assertEqual(kilograms(2,'Kg'),2)
        with self.assertRaises(ValueError): kilograms(0,'Kg')
    def test_rate(self):
        self.assertEqual(gross_per_kg(299),299)
        self.assertEqual(gross_per_kg(300),D('12.5'))
        self.assertEqual(gross_per_kg(2400),100)
        with self.assertRaises(ValueError): gross_per_kg(5001)
    def test_net(self):
        r=net_realisation(24,100,6,5,D(25)/24)
        self.assertEqual(r['gross'],D(2400))
        self.assertEqual(r['commission'],D(144))
        self.assertEqual(r['freight'],D(120))
        self.assertEqual(r['labour'],D(25))
        self.assertEqual(r['net'],D(2111))
    def test_weighted(self):
        self.assertEqual(weighted_net([{'kg':D(1),'net':D(100)},{'kg':D(9),'net':D(450)}]),55)
        self.assertIsNone(weighted_net([]))
    def test_modal(self):
        self.assertEqual(modal_per_kg(7600),76)
    def test_market_gate(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'market.csv'
            p.write_text('commodity,price\nWheat,2000\n')
            self.assertFalse(check_market(p)['schema_valid'])
            cols=['date','market','commodity','variety','min_rs_qtl','modal_rs_qtl','max_rs_qtl','arrivals','arrivals_unit']
            with p.open('w',newline='') as f:
                w=csv.writer(f);w.writerow(cols)
                w.writerow(['2026-08-03','Azadpur','Apple','Royal Delicious',7000,8000,9000,1,'tonnes'])
                w.writerow(['2026-08-03','Azadpur','Apple','Royal Delicious',7000,8000,9000,1,'tonnes'])
                w.writerow(['2026-08-04','Parala','Apple','Royal Delicious',9000,8000,7000,1,'tonnes'])
            r=check_market(p)
            self.assertEqual(r['valid_rows'],1)
            self.assertEqual(len(r['errors']),2)
            self.assertEqual(r['coverage']['Azadpur']['days_missing'],364)
            self.assertEqual(r['coverage']['Parala']['days_present'],0)

if __name__=='__main__': unittest.main()
