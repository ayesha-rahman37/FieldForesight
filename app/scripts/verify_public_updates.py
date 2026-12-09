"""Offline regression checks for the official updates parsers and cache."""
from unittest import TestCase, main
from unittest.mock import patch

from app.routes import public_updates as updates


class OfficialUpdateTests(TestCase):
    def test_prices_require_report_date_and_keep_tiers_separate(self):
        dated = "<p>কৃষি বিপণন অধিদপ্তরের তথ্যমতে ০৯ ডিসেম্বর ২০২৫ খ্রি. তারিখে ঢাকার বাজারদর</p>"
        table = """<table><tr><th>খাদ্যশস্যের নাম</th><th>পাইকারি মূল্য (প্রতি কেজি)</th><th>খুচরা মূল্য (প্রতি কেজি)</th></tr>
        <tr><td>১</td><td>মোটা চাল (গুটি স্বর্ণা)</td><td>৩৯.০০-৪৫.০০</td><td>৪৫–৫২</td></tr>
        <tr><td>২</td><td>আটা (খোলা)</td><td>৫৮–৪১</td><td>৪৫–৫০</td></tr>
        <tr><td>৩</td><td>unknown</td><td>১২</td><td>১৫</td></tr></table>"""
        rows = updates.parse_prices(dated + table + "ফুটার: ১০ ডিসেম্বর ২০২৫")
        self.assertEqual([(r['crop'], r['tier'], r['min']) for r in rows],
                         [('Rice', 'wholesale', 39), ('Rice', 'retail', 45), ('Wheat', 'retail', 45)])
        self.assertTrue(all(r['date'] == '2025-12-09' and r['unit'] == 'BDT/kg' for r in rows))
        with self.assertRaises(ValueError):
            updates.parse_prices(table + "ফুটার: ১০ ডিসেম্বর ২০২৫")

    def test_special_only_keeps_dated_official_links(self):
        html = '''<tr><td>০৯ ডিসেম্বর ২০২৫</td><td>বিশেষ বুলেটিন</td><td><a href="/page/340">দেখুন</a></td></tr>
        <tr><td>১০ ডিসেম্বর ২০২৫</td><td>ভুয়া লিংক</td><td><a href="https://example.org/page/100">দেখুন</a></td></tr>'''
        self.assertEqual([row['url'] for row in updates.parse_special(html)], [updates.BAMIS + '/page/340'])

    def test_cache_keeps_newest_verified_data_after_outage_or_regression(self):
        fresh = [{'date': '2025-12-09'}]
        old = [{'date': '2025-12-08'}]
        with patch.dict(updates._cache, clear=True), patch.object(updates, 'monotonic', side_effect=[0, 1, 9999, 10000, 20000, 20001]), patch.object(updates, 'fetch', side_effect=[fresh, old, OSError('offline')]):
            first = updates.cached('prices', updates.FOOD, lambda rows: rows)
            older = updates.cached('prices', updates.FOOD, lambda rows: rows)
            down = updates.cached('prices', updates.FOOD, lambda rows: rows)
        self.assertTrue(first['checked_ok'])
        for result in (older, down):
            self.assertFalse(result['checked_ok'])
            self.assertEqual(result['last_success'], first['last_success'])
            self.assertEqual(result['items'], fresh)


if __name__ == '__main__':
    main()
