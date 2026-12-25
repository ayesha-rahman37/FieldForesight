"""Read-only government feeds. Source dates never come from the fetch timestamp."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from html import unescape
import re
from threading import Lock
from time import monotonic
from unicodedata import normalize
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, urlopen

from fastapi import APIRouter

router = APIRouter(prefix="/api/public-updates", tags=["Public updates"])
BD = timezone(timedelta(hours=6))
BAMIS = "https://www.bamis.gov.bd"
NATIONAL = BAMIS + "/bulletin/nation/current/"
SPECIAL = BAMIS + "/bulletin/special/archive/"
DISTRICT = BAMIS + "/bulletin/district"
DAE_NEWS = "https://dae.gov.bd/site/view/news"
FOOD = "https://mofood.gov.bd/pages/static-pages/%E0%A6%AC%E0%A6%BE%E0%A6%9C%E0%A6%BE%E0%A6%B0%E0%A6%A6%E0%A6%B0-694a53144b6f274a1ca54653"
DAM = "https://market.dam.gov.bd/market_daily_price_report/damweb/PublicPortal/index.php"
DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
MONTHS = {m: i for i, names in enumerate(("জানুয়ারি জানুয়ারি জানুয়ারী", "ফেব্রুয়ারি ফেব্রুয়ারি ফেব্রুয়ারী", "মার্চ", "এপ্রিল", "মে", "জুন", "জুলাই", "আগস্ট অগাস্ট", "সেপ্টেম্বর", "অক্টোবর", "নভেম্বর", "ডিসেম্বর"), 1) for m in names.split()}
BENGALI_DATE = r"([0-9]{1,2})\s+(" + "|".join(MONTHS) + r")\s+(20[0-9]{2})"
MAX_BYTES = 2_500_000


def clean(html):
    return " ".join(unescape(re.sub(r"<[^>]+>", " ", html)).split())


def read_date(text):
    match = re.search(BENGALI_DATE, text.translate(DIGITS))
    if match:
        try:
            day, month, year = match.groups()
            published = date(int(year), MONTHS[month], int(day))
            if published <= datetime.now(BD).date():
                return published
        except ValueError:
            pass
    return None


ALLOWED_HOSTS = {"www.bamis.gov.bd", "dae.gov.bd", "mofood.gov.bd", "market.dam.gov.bd"}


def assert_public_host(url):
    """SSRF guard (#9): fixed gov-host allowlist + block private/reserved IPs.

    The URLs fetched here are module constants, but defense-in-depth:
    reject non-allowlisted hosts and any hostname resolving to a
    non-public address before connecting. (DNS-rebinding TOCTOU between
    this check and urlopen remains a documented residual.)
    """
    import ipaddress
    import socket

    parsed = urlsplit(url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or host not in ALLOWED_HOSTS:
        raise ValueError(f"Blocked non-allowlisted host: {host or url}")
    for info in socket.getaddrinfo(host, None):
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            raise ValueError(f"Blocked non-public resolved IP for {host}")


def fetch(url):
    assert_public_host(url)
    request = Request(url, headers={"User-Agent": "FieldForesight/1.0 (public government data reader)", "Cache-Control": "no-cache"})
    with urlopen(request, timeout=6) as res:
        if urlsplit(res.url).hostname != urlsplit(url).hostname:
            raise ValueError("Unexpected source redirect")
        body = res.read(MAX_BYTES + 1)
        if len(body) > MAX_BYTES:
            raise ValueError("Source response exceeds the size limit")
        return body.decode("utf-8-sig")


def parse_prices(html):
    page = clean(html).translate(DIGITS)
    published_line = re.search(r"কৃষি বিপণন অধিদপ্তরের তথ্যমতে\s+(.{0,60}?)\s+ঢাকার বাজারদর", page)
    published = read_date(published_line[1]) if published_line else None
    if not published:
        raise ValueError("No verified Dhaka observation date")
    products = {"মোটা চাল (গুটি স্বর্ণা)": ("Rice", "Milled coarse rice (Guti Swarna)"), "আটা (খোলা)": ("Wheat", "Loose wheat flour (atta)")}
    def product_key(value):
        return re.sub(r"\s+", "", normalize("NFC", value))

    products = {product_key(key): value for key, value in products.items()}
    result = []
    for table in re.findall(r"<table\b[^>]*>(.*?)</table>", html, re.I | re.S):
        header = clean(table)
        if not all(s in header for s in ("খাদ্যশস্যের নাম", "পাইকারি মূল্য", "খুচরা মূল্য", "প্রতি কেজি")):
            continue
        for row in re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.I | re.S):
            cells = [clean(c) for c in re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.I | re.S)]
            if len(cells) == 4 and re.fullmatch(r"[0-9]+", cells[0].translate(DIGITS)):
                cells = cells[1:]
            if len(cells) != 3 or product_key(cells[0]) not in products:
                continue
            crop, product = products[product_key(cells[0])]
            for tier, value in zip(("wholesale", "retail"), cells[1:]):
                match = re.fullmatch(r"(\d+(?:\.\d+)?)(?:\s*[-–—−]\s*(\d+(?:\.\d+)?))?", value.translate(DIGITS))
                if match:
                    low, high = float(match[1]), float(match[2] or match[1])
                    if 0 < low <= high < 10000:
                        result.append({"crop": crop, "product": product, "product_bn": cells[0], "tier": tier,
                            "district": "Dhaka", "date": published.isoformat(), "min": low, "max": high,
                            "unit": "BDT/kg", "url": FOOD})
    if not result:
        raise ValueError("No allowlisted dated price rows")
    return result


def item(title, published, url, kind, days):
    return {"title": title, "date": published.isoformat(), "url": url, "kind": kind, "recent_days": days}


def parse_national(html):
    text = clean(html)
    heading = re.search(r"জাতীয় কৃষি আবহাওয়া পরামর্শ সেবা বুলেটিন\s+(.{0,120})", text)
    if not heading:
        heading = re.search(r"জাতীয় কৃষি আবহাওয়া পরামর্শ সেবা বুলেটিন\s+(.{0,120})", text)
    published = read_date(heading[1][:50]) if heading else None
    if not published:
        raise ValueError("No publication date after the national heading")
    notice = item("জাতীয় কৃষি আবহাওয়া পরামর্শ বুলেটিন", published, NATIONAL, "national", 8)
    # The validity window is distinct from the publication or fetch date.
    # Include it only when BAMIS provides an explicit, well-formed period.
    date_part = r"(\d{1,2})[./-](\d{1,2})[./-](20\d{2})"
    period = re.search(
        r"(?:সময়কাল|সময়কাল)\s*[:ঃ]?\s*" + date_part + r"\s*[-–—]\s*" + date_part,
        text.translate(DIGITS),
    )
    if period:
        try:
            d1, m1, y1, d2, m2, y2 = map(int, period.groups())
            start, end = date(y1, m1, d1), date(y2, m2, d2)
            if start == published and start <= end and (end - start).days <= 31:
                notice.update(valid_from=start.isoformat(), valid_until=end.isoformat())
        except ValueError:
            pass
    return [notice]


def parse_special(html):
    result = {}
    for row in re.findall(r"<tr\b[^>]*>(.*?)</tr>", html, re.I | re.S):
        cells = re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.I | re.S)
        if len(cells) != 3:
            continue
        published = read_date(clean(cells[0]))
        title = clean(cells[1])
        target = re.search(r'''href\s*=\s*["']([^"']+)["']''', cells[2], re.I)
        if not (published and target and title):
            continue
        url = urljoin(SPECIAL, unescape(target[1]))
        link = urlsplit(url)
        if link.scheme == "https" and link.hostname == "www.bamis.gov.bd" and re.fullmatch(r"/(?:page|bulletin/view)/[0-9]+/?", link.path):
            result[url] = item(title[:240], published, url, "special", 7)
    if not result:
        raise ValueError("No dated special bulletin rows")
    return sorted(result.values(), key=lambda row: row["date"], reverse=True)[:8]


def parse_dae_news(html):
    result = {}
    for row in re.findall(r"<tr\b[^>]*>(.*?)</tr>", html, re.I | re.S):
        cells = re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.I | re.S)
        if len(cells) not in (6, 8):
            continue
        title = clean(cells[3] if len(cells) == 8 else cells[1])
        date_match = re.fullmatch(r"(\d{1,2})-(\d{1,2})-(20\d{2})", clean(cells[-2]).translate(DIGITS))
        target = re.search(r'''href\s*=\s*["']([^"']+)["']''', cells[-1], re.I)
        if not (title and date_match and target):
            continue
        day, month, year = map(int, date_match.groups())
        try:
            published = date(year, month, day)
        except ValueError:
            continue
        url = urljoin(DAE_NEWS, unescape(target[1]))
        link = urlsplit(url)
        if published <= datetime.now(BD).date() and link.scheme == "https" and link.netloc == "dae.gov.bd" and link.path.startswith("/pages/news/"):
            result[url] = item(title[:240], published, url, "news", 14)
    if not result:
        raise ValueError("No dated DAE news rows")
    return sorted(result.values(), key=lambda row: row["date"], reverse=True)[:6]


_cache = {}
_locks = {key: Lock() for key in ("national", "special", "dae_news", "prices")}


def cached(key, url, parse):
    with _locks[key]:
        until, rows, last_success, healthy = _cache.get(key, (0, [], None, False))
        if monotonic() >= until:
            try:
                candidate = parse(fetch(url))
                if rows and max(row["date"] for row in candidate) < max(row["date"] for row in rows):
                    raise ValueError("Source returned an older publication")
                rows, last_success, healthy = candidate, datetime.now(BD).isoformat(), True
            except (OSError, ValueError):
                healthy = False
            _cache[key] = (monotonic() + (1800 if healthy else 300), rows, last_success, healthy)
        return {"items": rows, "checked_ok": healthy, "last_success": last_success, "source": url}


@router.get("/news")
def news():
    sources = (("national", NATIONAL, parse_national), ("special", SPECIAL, parse_special), ("dae_news", DAE_NEWS, parse_dae_news))
    with ThreadPoolExecutor(max_workers=3) as pool:
        feeds = dict(zip((key for key, _, _ in sources), pool.map(lambda args: cached(*args), sources)))
    return {**feeds, "district_url": DISTRICT}


@router.get("/prices")
def prices():
    return {**cached("prices", FOOD, parse_prices), "market_directory": DAM}
