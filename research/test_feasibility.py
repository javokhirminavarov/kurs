"""Synthetic arithmetic cases are separate from offline captured-source regression tests."""
import json
import unittest
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from normalize import normalize, number, rank
from probe import parse, SOURCES

NOW=datetime(2026,12,1,14,0,tzinfo=timezone.utc)

def synthetic(**changes):
    args=dict(bank_id='synthetic-a',source_id='synthetic',currency='USD',buy='12000',sell='12100',
        nominal='1',original_nominal='1',source_url='https://example.invalid/synthetic',
        retrieved_at='2026-12-01T13:59:00+00:00',definition='retail_exchange_office',
        applicability='bank_publication',snapshot_id='synthetic-snapshot')
    args.update(changes)
    q=normalize(**args)
    q.update(expires_at='2026-12-01T14:10:00+00:00',comparison_approved=True)
    return q

def compare(rows,direction='Sotaman',amount='100.25'):
    return rank(rows,snapshot_id='synthetic-snapshot',as_of=NOW,currency='USD',direction=direction,
                amount=amount,product='retail_exchange_office')

class SyntheticTests(unittest.TestCase):
    def test_nominal_ten(self):
        q=synthetic(buy='123.45',sell='124.50',nominal='10',original_nominal='10')
        self.assertEqual(q['buy_uzs_per_unit'],'12.345')
        self.assertEqual(q['original']['buy'],'123.45')
    def test_exact_fractional_total(self):
        self.assertEqual(compare([synthetic()])[0]['total_uzs'],'1203000.00')
    def test_user_sells_highest_bid(self):
        b=synthetic(bank_id='synthetic-b',buy='12050')
        self.assertEqual(compare([synthetic(),b])[0]['bank_id'],'synthetic-b')
    def test_user_buys_lowest_ask(self):
        b=synthetic(bank_id='synthetic-b',sell='12060')
        self.assertEqual(compare([synthetic(),b],'Sotib olaman')[0]['bank_id'],'synthetic-b')
    def test_missing_sides_independent(self):
        q=synthetic(buy=None)
        self.assertIsNone(q['buy_uzs_per_unit'])
        self.assertEqual(compare([q]),[])
        self.assertEqual(len(compare([q],'Sotib olaman')),1)
    def test_both_missing(self):
        self.assertEqual(synthetic(buy=None,sell=None)['validation']['status'],'quarantine')
    def test_invalid_values_quarantined(self):
        for v in ['oops','0','-1','NaN','Infinity','1,234.56','12 34','1e3',True,1.1,{},[]]:
            with self.subTest(v=v):
                q=synthetic(buy=v)
                self.assertIn('invalid_buy',q['validation']['issues'])
                self.assertEqual(compare([q]),[])
    def test_nominal_invalid(self):
        for v in ['0','-1',None,'oops']:
            self.assertIn('invalid_nominal',synthetic(nominal=v)['validation']['issues'])
    def test_nonterminating_decimal_flagged(self):
        self.assertIn('invalid_buy',synthetic(buy='1',nominal='3')['validation']['issues'])
    def test_spread_inverted(self):
        q=synthetic(buy='12200')
        self.assertIn('buy_exceeds_sell',q['validation']['issues'])
        self.assertEqual(q['buy_uzs_per_unit'],'12200')
    def test_wide_spread(self):
        self.assertIn('spread_over_25_percent_review',synthetic(buy='90',sell='150')['validation']['issues'])
    def test_equal_bid_ask_valid(self):
        self.assertEqual(synthetic(sell='12000')['validation']['status'],'valid')
    def test_expired_boundary(self):
        q=synthetic(); q['expires_at']=NOW.isoformat()
        self.assertEqual(compare([q]),[])
    def test_unknown_expiry(self):
        q=synthetic(); q['expires_at']=None
        self.assertEqual(compare([q]),[])
    def test_cbu_not_ranked(self):
        self.assertEqual(compare([synthetic(kind='reference',reference='12000')]),[])
    def test_product_mismatch(self):
        self.assertEqual(compare([synthetic(definition='mobile_conversion')]),[])
    def test_geo_mismatch(self):
        self.assertEqual(compare([synthetic(applicability='branch-123')]),[])
    def test_snapshot_mismatch(self):
        with self.assertRaises(ValueError): compare([synthetic(snapshot_id='other')])
    def test_future_retrieval(self):
        self.assertEqual(compare([synthetic(retrieved_at='2026-12-02T00:00:00+00:00')]),[])
    def test_future_effective(self):
        q=synthetic(); q['effective_at']='2026-12-02T04:00:00+00:00'
        self.assertEqual(compare([q]),[])
    def test_not_approved(self):
        q=synthetic(); q['comparison_approved']=False
        self.assertEqual(compare([q]),[])
    def test_amount_and_direction_invalid(self):
        for amount in ['0','-1',None,'NaN']:
            with self.assertRaises(ValueError): compare([synthetic()],amount=amount)
        with self.assertRaises(ValueError): compare([synthetic()],direction='other')
    def test_locale(self):
        self.assertEqual(number('12\u00a0345,67',comma=True),Decimal('12345.67'))
    def test_deterministic_ties(self):
        self.assertEqual(compare([synthetic(bank_id='z'),synthetic(bank_id='a')])[0]['bank_id'],'a')

class CapturedTests(unittest.TestCase):
    def test_inventory_matches_authoritative_capture(self):
        root=Path(__file__).parent
        inventory=json.loads((root/'source-inventory.json').read_text(encoding='utf-8'))
        registry=json.loads((root/'registry.json').read_text(encoding='utf-8'))
        self.assertEqual({r['bank_id'] for r in inventory},{r['bank_id'] for r in registry})
        self.assertEqual(len(inventory),35)
        for row in inventory:
            self.assertTrue((root/row['evidence_metadata']).exists())
    def test_wrong_page_rejected(self):
        for source in ['infinbank','ofb','kapitalbank']:
            with self.subTest(source=source), self.assertRaises(Exception):
                parse(source,b'<html>Temporarily unavailable</html>',{'retrieved_at':NOW.isoformat()},'synthetic-snapshot')
    def test_all_captured_cycles_parse(self):
        root=Path(__file__).parent/'evidence/cycles'
        for cycle in root.iterdir():
            for source in SOURCES:
                with self.subTest(cycle=cycle.name,source=source):
                    meta=json.loads((cycle/f'{source}.meta.json').read_text())
                    qs=parse(source,(cycle/f'{source}.body').read_bytes(),meta,cycle.name)
                    self.assertEqual(len(qs),{'infinbank':6,'ofb':6,'kapitalbank':8,'cbu':74}[source])
                    self.assertTrue(all(q['source_url']==SOURCES[source][1] for q in qs))
    def test_captured_cbu_nominal(self):
        root=Path(__file__).parent/'evidence/cycles/cycle-1'
        meta=json.loads((root/'cbu.meta.json').read_text())
        qs=parse('cbu',(root/'cbu.body').read_bytes(),meta,'capture')
        vnd=next(q for q in qs if q['currency']=='VND')
        self.assertEqual(vnd['original']['nominal'],'10')
        self.assertEqual(Decimal(vnd['reference_uzs_per_unit']),Decimal(vnd['original']['reference'])/10)
    def test_captured_branch_coordinates_and_unique_ids(self):
        rows=json.loads((Path(__file__).parent/'branch-samples.json').read_text(encoding='utf-8'))
        keys=[(q['bank_id'],q['branch_id']) for q in rows if q['branch_id']]
        self.assertEqual(len(keys),len(set(keys)))
        self.assertTrue(all(q['coordinates_plausible'] for q in rows if q['latitude'] is not None))

if __name__=='__main__': unittest.main(verbosity=2)
