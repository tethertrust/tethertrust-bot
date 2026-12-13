
from telegram import Bot

from config import (
    BOT_TOKEN,
    CHANNEL_ID
)


class TelegramService:

    def __init__(self):

        token = str(BOT_TOKEN).strip()

        if not token or token == "YOUR_BOT_TOKEN":
            raise ValueError("BOT_TOKEN is missing!")

        self.bot = Bot(token=token)

    async def send_message(self, text):

        try:

            await self.bot.send_message(
                chat_id=CHANNEL_ID,
                text=text
            )

            return True

        except Exception as error:

            print("Telegram Error:", error)

            return False


telegram_service = TelegramService()