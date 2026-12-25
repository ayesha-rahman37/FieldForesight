from datetime import date
import pytest
from app.routes.public_updates import latest_dam_pdf, parse_dam_text, dam_pdf_url

URL = "https://objectstorage.ap-dcc-gazipur-1.oraclecloud15.com/n/axvjbnqprylg/b/V2Ministry/o/office-dam/2026/11/edb55c8c-c0f5-4960-b614-1949f8e38ca5.pdf"
BODY = """
ঢোেো মহোিগরীর র্োিোরসমূরহর নিিয প্ররয়োিিীয় কৃনষপরের খুিরো র্োিোরদররর তুলিোমূলে নর্র্রণী:
আিরের র্োিোরদর                      ০১ সপ্তোহ পূরর্ বর
24.12.২০২6                             17.12.20২6
মসুর (কমোটো)                      প্রনি কেনি     85       - 100   90 - 100
আলু (পুরোিি)                      প্রনি কেনি     22        - 30    25 - 30
আলু (িতুি)                        প্রনি কেনি     30        - 50    40 - 60
"""

def test_dam_report_current_column_and_provenance():
    rows = parse_dam_text(BODY, date(2026,12,24), URL)
    assert {row["product"]: (row["min"], row["max"]) for row in rows} == {
        "Potato (old crop)": (22,30), "Potato (new crop)": (30,50),
        "Coarse lentils (market retail product)": (85,100)}
    assert all(row["date"] == "2026-12-24" and row["district"] == "Dhaka" and row["tier"] == "retail" for row in rows)

def test_dam_pdf_listing_selects_only_verified_current_url():
    def row(day, url):
        return f'<tr><td>{day}</td><td><a href="{url}">PDF</a></td></tr>'
    body = row("২৩/১২/২০২৬", URL) + row("২৪/১২/২০২৬", URL) + row("২৫/১২/২০২৬", "https://evil.example/a.pdf") + row("২৬/১২/২০২৬", URL)
    assert latest_dam_pdf(body, date(2026,12,25)) == (date(2026,12,24),URL)
    assert not dam_pdf_url(URL + "?bad=1")

def test_dam_rejects_wrong_observation_date_and_market():
    with pytest.raises(ValueError):
        parse_dam_text(BODY, date(2026,12,17), URL)
    with pytest.raises(ValueError):
        parse_dam_text(BODY.replace("খুিরো", "পাইকারি"), date(2026,12,24), URL)
