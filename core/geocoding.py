"""
تبدیل آدرس متنی به مختصات (فقط برای کمک به ادمین هنگام ذخیره‌ی وبینار).

از Nominatim (جست‌وجوی رایگان OpenStreetMap) و بدون کلید API استفاده می‌کند. محدودیت‌ها:
  * دقتش برای آدرس‌های فارسی در حد «خیابان/محله» است، نه همیشه پلاک؛ ادمین باید نتیجه را روی نقشه ببیند
    و اگر لازم بود مختصات را دستی اصلاح کند.
  * سیاست استفاده: حداکثر ۱ درخواست در ثانیه + User-Agent مشخص (رعایت شده).
  * اگر شبکه‌ی سرور به Nominatim دسترسی نداشته باشد، None برمی‌گردد و ادمین مختصات را دستی وارد می‌کند.
"""
import json
import re
import time
from decimal import Decimal
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

NOMINATIM_URL = 'https://nominatim.openstreetmap.org/search'
USER_AGENT = 'ParseX-Webinars/1.0 (admin geocoding)'
TIMEOUT = 5
MAX_QUERIES = 5
PAUSE = 1.1          # فاصله‌ی بین درخواست‌ها (سیاست Nominatim)
_SPLIT = re.compile(r'[،,\n]+')


def candidate_queries(address, venue_name=''):
    """
    از دقیق‌ترین به کلی‌ترین: آدرس کامل ← حذف تدریجی بخش‌های آخر (پلاک، طبقه، ...) ← نام محل + شهر.
    """
    parts = [p.strip() for p in _SPLIT.split(address or '') if p.strip()]
    queries = []
    for n in range(len(parts), 0, -1):
        if n < 2 and len(parts) > 1:
            break
        q = '، '.join(parts[:n])
        if q not in queries:
            queries.append(q)
    name = (venue_name or '').strip()
    if name and parts:
        queries.insert(1 if queries else 0, f'{name}، {parts[0]}')
    return queries[:MAX_QUERIES]


def _fetch(query):
    params = urlencode({'q': query, 'format': 'jsonv2', 'limit': 1,
                        'countrycodes': 'ir', 'accept-language': 'fa'})
    req = Request(f'{NOMINATIM_URL}?{params}', headers={'User-Agent': USER_AGENT})
    with urlopen(req, timeout=TIMEOUT) as resp:
        data = json.loads(resp.read().decode('utf-8'))
    return data[0] if data else None


def geocode_address(address, venue_name='', fetch=_fetch, sleep=time.sleep):
    """
    مختصات آدرس را پیدا می‌کند.
    خروجی: dict(lat, lng, label, query, exact) یا None.  exact=True یعنی با «آدرس کامل» پیدا شد.
    """
    queries = candidate_queries(address, venue_name)
    for i, q in enumerate(queries):
        if i:
            sleep(PAUSE)
        try:
            hit = fetch(q)
        except (URLError, OSError, ValueError):
            return None            # شبکه/پاسخ نامعتبر: ادامه‌دادن فایده ندارد
        if hit:
            return {
                'lat': Decimal(str(hit['lat'])).quantize(Decimal('0.000001')),
                'lng': Decimal(str(hit['lon'])).quantize(Decimal('0.000001')),
                'label': hit.get('display_name', ''),
                'query': q,
                'exact': i == 0,
            }
    return None
