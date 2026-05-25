"""
Run this ONCE interactively to authorize Telethon.
After success, file saas_hunter.session is created and main.py works without prompts.

Usage:
    python auth_telethon.py
"""
import asyncio
from telethon import TelegramClient
from config import settings


async def main():
    print("=== Telethon first-time authorization ===")
    print(f"API ID: {settings.telegram_api_id}")
    print(f"Session file: {settings.telegram_session_name}.session")
    print()

    client = TelegramClient(
        settings.telegram_session_name,
        settings.telegram_api_id,
        settings.telegram_api_hash,
    )

    await client.start()  # will prompt for phone + OTP interactively
    me = await client.get_me()
    print(f"\nAuthorized as: {me.first_name} (@{me.username})")
    print(f"Session saved to: {settings.telegram_session_name}.session")
    print("\nNow run: python main.py")
    await client.disconnect()


asyncio.run(main())
