
import asyncio

from datetime import datetime, timezone, timedelta

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from config import PRICE_INTERVAL

from price_service import get_average_price

from history_manager import (
    save_history,
    get_daily_stats
)

from alerts import create_alert

from morning_messages import get_morning_message

from telegram_service import telegram_service

from logger import logger

import jdatetime


# -------------------------
# Tehran Time
# -------------------------

TEHRAN = timezone(
    timedelta(
        hours=3,
        minutes=30
    )
)


# -------------------------
# Last Price
# -------------------------

last_price = None


# -------------------------
# Date & Time
# -------------------------

def datetime_now():

    now = datetime.now(TEHRAN)

    jalali = jdatetime.datetime.fromgregorian(
        datetime=now
    )

    return (
        f"{jalali.strftime('%Y/%m/%d')}"
        f" - "
        f"{now.strftime('%H:%M')}"
    )


# -------------------------
# Send Price Report
# -------------------------

async def send_price_report():

    global last_price

    try:

        result = await get_average_price()

        if not result:

            logger.warning(
                "No price received"
            )

            return

        current_price = result["price"]

        sources = result["sources"]

        change_amount = 0

        change_percent = 0

        if last_price:

            change_amount = (
                current_price
                -
                last_price
            )

            change_percent = (
                change_amount
                /
                last_price
                *
                100
            )

        # -------------------------
        # Market Change
        # 4 Decimal Places
        # -------------------------

        change_text = (
    f"{change_amount:+,.2f}".rstrip("0").rstrip(".")
    + "\n"
    f"({change_percent:+.2f}%)"
        )

        # -------------------------
        # Buy & Sell Price
        # -------------------------

        sell_price = round(
            current_price + 150
        )

        buy_price = round(
            current_price
        )

        # -------------------------
        # Save History
        # -------------------------

        save_history(

            current_price,

            sell_price,

            sources,

            change_amount,

            change_percent

        )

        # -------------------------
        # Date & Time
        # -------------------------

        now = datetime_now()

        # -------------------------
        # Message
        # -------------------------

        message = f"""
💠 TETHERTRUST | مرجع تتر

┏━━━━━━━━━━┓
💵 خرید:
{buy_price:,} تومان
🔵 فروش:
{sell_price:,} تومان

📈 روند بازار:
{change_text}

🕒 {now.split(" - ")[1]}
📅 {now.split(" - ")[0]}

┗━━━━━━━━━━┛
"""

        await telegram_service.send_message(
            message
        )

        # -------------------------
        # Price Alert
        # -------------------------

        if last_price:

            alert = create_alert(

                current_price,

                last_price

            )

            if alert:

                await telegram_service.send_message(
                    alert
                )

        # -------------------------
        # Update Last Price
        # -------------------------

        last_price = current_price

        logger.info(
            "Price sent successfully"
        )

    except Exception as error:

        logger.exception(
            error
        )


# -------------------------
# Morning Report
# -------------------------

async def send_morning_report():

    try:

        message = f"""
💠 TETHERTRUST | مرجع تتر

┏━━━━━━━━━━┓

{get_morning_message()}

🕒 شروع روز معاملاتی
📅 TetherTrust

⚜️ اعتبار، ارزِ ماندگارِ ماست.

📢 کانال رسمی: @TetherTrust_Official
🎧 پشتیبانی: @TetherTrust_Support

┗━━━━━━━━━━┛
"""

        await telegram_service.send_message(
            message
        )

        logger.info(
            "Morning report sent"
        )

    except Exception as error:

        logger.exception(
            error
        )


# -------------------------
# Night Report
# -------------------------

async def send_night_report():

    try:

        stats = get_daily_stats()

        if not stats:

            logger.warning(
                "No daily stats available"
            )

            return

        message = f"""
💠 TETHERTRUST | گزارش روزانه

┏━━━━━━━━━━┓

📊 آمار امروز بازار تتر

💵 شروع:

💵 شروع:
{stats["first"]:,.0f} تومان

🔵 پایان:
{stats["last"]:,.0f} تومان

⬆️ بالاترین:
{stats["high"]:,.0f} تومان

⬇️ پایین‌ترین:
{stats["low"]:,.0f} تومان

📈 تغییر روز:
{stats["change"]:+,.0f} تومان

({stats["percent"]:+.2f}%)

📌 میانگین:
{stats["average"]:,.0f} تومان


⚜️ اعتبار، ارزِ ماندگارِ ماست.

📢 کانال رسمی: @TetherTrust_Official
🎧 پشتیبانی: @TetherTrust_Support

┗━━━━━━━━━━┛
"""

        await telegram_service.send_message(
            message
        )

        logger.info(
            "Night report sent"
        )

    except Exception as error:

        logger.exception(
            error
        )


# -------------------------
# Main Runner
# -------------------------

async def main():

    logger.info(
        "Starting TetherTrust Bot..."
    )

    scheduler = AsyncIOScheduler(
        timezone=TEHRAN
    )

    scheduler.add_job(
        send_price_report,
        "interval",
        minutes=15
    )

    scheduler.add_job(
        send_morning_report,
        "cron",
        hour=7,
        minute=59
    )

    scheduler.add_job(
        send_night_report,
        "cron",
        hour=23,
        minute=59
    )

    scheduler.start()

    await send_price_report()

    logger.info(
        "TetherTrust Bot is running"
    )

    while True:

        await asyncio.sleep(
            60
        )


# -------------------------
# Start Program
# -------------------------

if __name__ == "__main__":

    asyncio.run(
        main()
        )
            
