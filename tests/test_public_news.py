"""Publication dates and explicitly stated bulletin validity stay separate."""
from unittest import TestCase

from app.routes.public_updates import parse_national


class NationalBulletinTests(TestCase):
    def test_verified_period_is_retained(self):
        html = "<h1>জাতীয় কৃষি আবহাওয়া পরামর্শ সেবা বুলেটিন ২৩ ডিসেম্বর ২০২৫</h1><p>সময়কালঃ ২৩.১২.২০২৫ - ২৭.১২.২০২৫</p>"
        notice, = parse_national(html)
        self.assertEqual(notice['date'], '2025-12-23')
        self.assertEqual(notice['valid_from'], '2025-12-23')
        self.assertEqual(notice['valid_until'], '2025-12-27')

    def test_cannot_infer_an_active_period(self):
        heading = "<h1>জাতীয় কৃষি আবহাওয়া পরামর্শ সেবা বুলেটিন ২৩ ডিসেম্বর ২০২৫</h1>"
        for extra in ("", "<p>সময়কালঃ ৩১.০২.২০২৫ - ২৭.১২.২০২৫</p>", "<p>সময়কালঃ ২৩.১২.২০২৫ - ২১.১২.২০২৫</p>", "<p>সময়কালঃ ২২.১২.২০২৫ - ২৭.১২.২০২৫</p>"):
            with self.subTest(extra=extra):
                notice, = parse_national(heading + extra)
                self.assertEqual(notice['date'], '2025-12-23')
                self.assertNotIn('valid_from', notice)
                self.assertNotIn('valid_until', notice)
