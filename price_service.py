import aiohttp
import asyncio
import json
import logging
from datetime import datetime, timezone, timedelta
from statistics import mean

# =========================
# TETHERTRUST Price Service
# =========================

TEHRAN = timezone(timedelta(hours=3, minutes=30))

TABDEAL_URL = "https://api-web.tabdeal.org/markets"
NOBITEX_URL = (
    "https://apiv2.nobitex.ir/market/stats"
    "?srcCurrency=usdt&dstCurrency=rls"
)
OKEX_URL = "https://sapi.ok-ex.io/api/v1/spot/public/ticker/USDT-IRT"
FARHAD_URL = "https://farhad-exchange.com/farhad-exchange-rates.php"

# اختلاف مجاز هر منبع با میانگین سه منبع دیگر
OUTLIER_THRESHOLD = 0.02

# زمان انتظار برای هر API
REQUEST_TIMEOUT = 15

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

SOURCE_NAMES = {
    "tabdeal": "تبدیل",
    "nobitex": "نوبیتکس",
    "okex": "OK-EXCHANGE",
    "farhad": "فرهاد اکسچنج",
}


def tehran_now():
    """زمان فعلی تهران"""
    return datetime.now(TEHRAN)


def is_day_market():
    """
    بازار روز:
    11:30 تا 23:29 تهران

    بازار تعطیل:
    23:30 تا 11:29 تهران
    """
    now = tehran_now()
    current_minutes = now.hour * 60 + now.minute

    day_start = 11 * 60 + 30
    day_end = 23 * 60 + 30

    return day_start <= current_minutes < day_end


async def fetch_json(session, url, source_name):
    """دریافت JSON با مدیریت خطا و محتوای متنی"""
    try:
        async with session.get(
            url,
            timeout=aiohttp.ClientTimeout(total=REQUEST_TIMEOUT),
            headers={"User-Agent": "TetherTrustBot/1.0"}
        ) as response:

            text = await response.text()

            if response.status != 200:
                logging.error(
                    "%s | HTTP %s | %s",
                    source_name,
                    response.status,
                    text[:200]
                )
                return None

            text = text.strip().lstrip("\ufeff")

            try:
                return json.loads(text)
            except json.JSONDecodeError:
                logging.error(
                    "%s | پاسخ JSON نامعتبر بود: %s",
                    source_name,
                    text[:200]
                )
                return None

    except asyncio.TimeoutError:
        logging.error("%s | Timeout", source_name)
    except aiohttp.ClientError as exc:
        logging.error("%s | خطای ارتباط: %s", source_name, exc)
    except Exception as exc:
        logging.exception("%s | خطای غیرمنتظره: %s", source_name, exc)

    return None


def valid_price(value):
    """قیمت باید عدد مثبت و معتبر باشد"""
    try:
        price = float(value)
        if price > 0:
            return price
    except (TypeError, ValueError):
        pass
    return None


async def get_tabdeal_price(session):
    """دریافت قیمت USDT/IRT از تبدیل"""
    data = await fetch_json(session, TABDEAL_URL, "تبدیل")

    if not data:
        return None

    try:
        markets = data.get("markets", data)

        if isinstance(markets, dict):
            markets = markets.get("markets", [])

        if not isinstance(markets, list):
            return None

        for market in markets:
            symbol = str(
                market.get("symbol")
                or market.get("pair")
                or market.get("market")
                or ""
            ).upper().replace("/", "_").replace("-", "_")

            if symbol in ("USDT_IRT", "IRT_USDT"):
                # بازار USDT_IRT باید فعال باشد
                if market.get("enable") is False:
                    logging.warning("تبدیل | بازار USDT/IRT غیرفعال است")
                    return None

                price = valid_price(
                    market.get("margin_config", {}).get("pair", {}).get(
                        "last_trade_price"
                    )
                    or market.get("last_trade_price")
                    or market.get("last")
                )

                if price:
                    logging.info("تبدیل | قیمت: %.2f تومان", price)
                    return price

        logging.error("تبدیل | بازار USDT/IRT پیدا نشد")

    except Exception as exc:
        logging.exception("تبدیل | خطای پردازش پاسخ: %s", exc)

    return None


async def get_nobitex_price(session):
    """قیمت نوبیتکس از ریال به تومان تبدیل می‌شود"""
    data = await fetch_json(session, NOBITEX_URL, "نوبیتکس")

    if not data:
        return None

    try:
        latest = data.get("stats", {}).get("usdt-rls", {}).get("latest")
        price = valid_price(latest)

        if price:
            price = price / 10
            logging.info("نوبیتکس | قیمت: %.2f تومان", price)
            return price

        logging.error("نوبیتکس | قیمت latest نامعتبر است")

    except Exception as exc:
        logging.exception("نوبیتکس | خطای پردازش پاسخ: %s", exc)

    return None


async def get_okex_price(session):
    """قیمت آخرین معامله OK-EXCHANGE"""
    data = await fetch_json(session, OKEX_URL, "OK-EXCHANGE")

    if not data:
        return None

    try:
        price = valid_price(data.get("lastPrice"))

        if price:
            logging.info("OK-EXCHANGE | قیمت: %.2f تومان", price)
            return price

        logging.error("OK-EXCHANGE | lastPrice نامعتبر است")

    except Exception as exc:
        logging.exception("OK-EXCHANGE | خطای پردازش پاسخ: %s", exc)

    return None


async def get_farhad_price(session):
    """قیمت فرهاد از ریال به تومان تبدیل می‌شود"""
    data = await fetch_json(session, FARHAD_URL, "فرهاد اکسچنج")

    if not data:
        return None

    try:
        rial_price = valid_price(data.get("USDT_IRR"))

        if rial_price:
            toman_price = rial_price / 10
            logging.info("فرهاد اکسچنج | قیمت: %.2f تومان", toman_price)
            return toman_price

        logging.error("فرهاد اکسچنج | USDT_IRR نامعتبر است")

    except Exception as exc:
        logging.exception("فرهاد اکسچنج | خطای پردازش پاسخ: %s", exc)

    return None


async def collect_day_prices(session):
    """دریافت قیمت چهار منبع در بازار روز"""
    tasks = [
        get_tabdeal_price(session),
        get_nobitex_price(session),
        get_okex_price(session),
        get_farhad_price(session),
    ]

    results = await asyncio.gather(*tasks, return_exceptions=True)

    prices = {}

    source_keys = ["tabdeal", "nobitex", "okex", "farhad"]

    for source, result in zip(source_keys, results):
        if isinstance(result, Exception):
            logging.error(
                "%s | خطای دریافت: %s",
                SOURCE_NAMES[source],
                result
            )
            continue

        if result and result > 0:
            prices[source] = result

    return prices


def filter_outliers(prices):
    """
    اگر یک منبع بیش از 2 درصد با میانگین سه منبع دیگر اختلاف داشته باشد،
    همان منبع حذف می‌شود.

    در صورت وجود چند منبع پرت، هر منبع نسبت به میانگین سایر منابع
    بررسی می‌شود. فقط منابعی که از این بررسی عبور کنند باقی می‌مانند.
    """
    if len(prices) < 4:
        logging.warning(
            "فیلتر اختلاف ۲ درصد | کمتر از ۴ منبع معتبر است؛ "
            "منبعی بر اساس این قانون حذف نمی‌شود."
        )
        return prices

    rejected = set()

    for source, price in prices.items():
        other_prices = [
            other_price
            for other_source, other_price in prices.items()
            if other_source != source
        ]

        if len(other_prices) != 3:
            continue

        other_average = mean(other_prices)
        deviation = abs(price - other_average) / other_average

        if deviation > OUTLIER_THRESHOLD:
            rejected.add(source)
            logging.warning(
                "%s حذف شد | قیمت %.2f | میانگین سه منبع دیگر %.2f | "
                "اختلاف %.2f%%",
                SOURCE_NAMES[source],
                price,
                other_average,
                deviation * 100
            )

    filtered = {
        source: price
        for source, price in prices.items()
        if source not in rejected
    }

    for source, price in filtered.items():
        logging.info(
            "%s | پذیرفته شد | %.2f تومان",
            SOURCE_NAMES[source],
            price
        )

    return filtered


async def get_average_price():
    """
    خروجی:
    {
        "price": قیمت نهایی به تومان,
        "sources": نام منابع استفاده‌شده,
        "mode": "day" یا "night"
    }

    بازار شب فقط از فرهاد قیمت می‌گیرد.
    در بازار روز، قیمت پرت حذف و میانگین منابع باقی‌مانده محاسبه می‌شود.
    """
    connector = aiohttp.TCPConnector(ssl=False)

    async with aiohttp.ClientSession(connector=connector) as session:

        # بازار تعطیل: فقط فرهاد
        if not is_day_market():
            farhad_price = await get_farhad_price(session)

            if not farhad_price:
                logging.error(
                    "بازار شب | قیمت فرهاد نامعتبر یا در دسترس نیست؛ "
                    "قیمت ارسال نمی‌شود."
                )
                return None

            return {
                "price": farhad_price,
                "sources": ["فرهاد اکسچنج"],
                "mode": "night"
            }

        # بازار روز: چهار منبع
        prices = await collect_day_prices(session)

        if not prices:
            logging.error("بازار روز | هیچ منبع معتبری قیمت نداد")
            return None

        filtered_prices = filter_outliers(prices)

        if not filtered_prices:
            logging.error("بازار روز | پس از فیلتر هیچ قیمت معتبری باقی نماند")
            return None

        # حداقل دو منبع برای میانگین‌گیری لازم است
        if len(filtered_prices) < 2:
            logging.error(
                "بازار روز | کمتر از دو منبع معتبر باقی مانده؛ "
                "قیمت نهایی ارسال نمی‌شود."
            )
            return None

        final_price = mean(filtered_prices.values())

        source_names = [
            SOURCE_NAMES[source]
            for source in filtered_prices
        ]

        logging.info(
            "قیمت نهایی روز: %.2f تومان | منابع: %s",
            final_price,
            ", ".join(source_names)
        )

        return {
            "price": final_price,
            "sources": source_names,
            "mode": "day"
        }


# برای تست مستقیم فایل
if __name__ == "__main__":
    async def main():
        result = await get_average_price()
        print("\nنتیجه نهایی:")
        print(result)

    asyncio.run(main())
