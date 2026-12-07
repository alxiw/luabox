import asyncio
import logging
import sys

from aiogram import Bot, Dispatcher, F, types
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ChatAction, ParseMode
from aiogram.filters import Command, CommandStart

from config import config
from container_manager import LuaContainerManager
from formatter import format_lua_output

# Настройка логирования
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger("luabox")

bot = Bot(
    token=config.bot_token,
    default=DefaultBotProperties(parse_mode=ParseMode.HTML),
)
dp = Dispatcher()
manager = LuaContainerManager()


@dp.message(CommandStart())
async def handle_start(message: types.Message):
    welcome_text = (
        "🌑 <b>Welcome to LuaBox!</b>\n\n"
        "Stateful interactive REPL sandbox for <b>Lua 5.4</b>\n\n"
        "<b>Usage:</b>\n"
        "• Send any Lua code directly to this chat\n"
        "• /reset — clear session environment (reset variables & functions)\n"
        "• /stop — terminate and completely destroy session container\n\n"
        "<b>Security & Quotas:</b>\n"
        "— RAM: 24 MB\n"
        "— Network: Disabled\n"
        "— Instructions per execution: 500 000"
    )
    await message.answer(welcome_text)


@dp.message(Command("reset"))
async def handle_reset(message: types.Message):
    """Сброс сессии без удаления самого контейнера."""
    chat_id = message.chat.id
    await message.bot.send_chat_action(chat_id=chat_id, action=ChatAction.TYPING)

    # Вызов os.exit() внутри изолированного окружения перехватывается сигналом сброса
    exit_code, out = await manager.execute_lua(chat_id, "os.exit()")
    if exit_code == 0:
        await message.answer("🔄 <b>Session environment reset.</b> All variables and tables cleared.")
    else:
        await message.answer("🛑 <b>Sandbox container stopped and removed.</b>")


@dp.message(Command("stop"))
async def handle_stop(message: types.Message):
    """Полная остановка и удаление контейнера пользователя."""
    chat_id = message.chat.id
    lock = manager.get_lock(chat_id)
    async with lock:
        await asyncio.to_thread(manager.stop_container, chat_id)
    await message.answer("🛑 <b>Sandbox container stopped and removed.</b>")


@dp.message(F.text & ~F.text.startswith("/"))
async def handle_lua_code(message: types.Message):
    """Выполнение кода пользователя."""
    chat_id = message.chat.id
    code = message.text

    if not code or not code.strip():
        return

    await message.bot.send_chat_action(chat_id=chat_id, action=ChatAction.TYPING)

    exit_code, raw_output = await manager.execute_lua(chat_id, code)

    # Обработка аварийного завершения OOM
    if exit_code == 137:
        await message.answer("💥 <b>Memory Limit Exceeded (OOM)</b>: Container reset due to out-of-memory error.")
        return

    # Разбивка и отправка ответа
    messages = format_lua_output(raw_output)
    for part in messages:
        await message.answer(part)


async def on_startup():
    logger.info("Starting LuaBox bot...")
    await asyncio.to_thread(manager.ensure_image)
    await manager.start_background_pruner()


async def on_shutdown():
    logger.info("Shutting down LuaBox bot...")
    await manager.stop_background_pruner()
    await bot.session.close()


async def main():
    dp.startup.register(on_startup)
    dp.shutdown.register(on_shutdown)
    await dp.start_polling(bot)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        logger.info("LuaBox bot process terminated.")

