"""
Telegram-бот рассказчик историй на aiogram 3.
"""

import asyncio
import logging
import os
import sys
from dotenv import load_dotenv
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command, CommandStart
from aiogram.enums import ParseMode
from aiogram.utils.chat_action import ChatActionSender

from gemini_service import generate_story

# Настройка логирования
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger(__name__)

# Загрузка переменных окружения из .env
load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
GEMINI_KEY = os.getenv("GEMINI_KEY")

TELEGRAM_MAX_MESSAGE_LENGTH = 4000


def split_message(text: str, max_length: int = TELEGRAM_MAX_MESSAGE_LENGTH) -> list[str]:
    """
    Разбивает длинное сообщение на аккуратные части, сохраняя целостность абзацев.
    """
    if len(text) <= max_length:
        return [text]

    chunks = []
    current_chunk = []
    current_length = 0

    paragraphs = text.split("\n\n")
    for para in paragraphs:
        # Если отдельный абзац уже превышает лимит, режем его принудительно
        if len(para) > max_length:
            if current_chunk:
                chunks.append("\n\n".join(current_chunk))
                current_chunk = []
                current_length = 0
            for i in range(0, len(para), max_length):
                chunks.append(para[i : i + max_length])
            continue

        if current_length + len(para) + 2 > max_length:
            if current_chunk:
                chunks.append("\n\n".join(current_chunk))
                current_chunk = []
                current_length = 0

        current_chunk.append(para)
        current_length += len(para) + 2

    if current_chunk:
        chunks.append("\n\n".join(current_chunk))

    return chunks


# Инициализация диспетчера
dp = Dispatcher()


@dp.message(CommandStart())
async def handle_start(message: types.Message):
    """Обработчик команды /start."""
    user_name = message.from_user.first_name if message.from_user else "друг"
    greeting = (
        f"Привет, {user_name}! Рад нашему знакомству! 😊✨\n\n"
        "Я — твой дружелюбный бот-сказитель. Я обожаю рассказывать интересные, добрые, "
        "весёлые или захватывающие истории из жизни, сказки, притчи и фантастические приключения.\n\n"
        "📖 **Что ты можешь сделать:**\n"
        "• Напиши мне любую тему (например: *«Расскажи историю про кота-детектива»* или *«Расскажи о звёздном путешествии»*)\n"
        "• Отправь команду /story, чтобы послушать случайную интересную историю\n"
        "• Или просто напиши мне что угодно, и мы поболтаем!\n\n"
        "О чём тебе хочется послушать прямо сейчас?"
    )
    await message.answer(greeting)


@dp.message(Command("help"))
async def handle_help(message: types.Message):
    """Обработчик команды /help."""
    help_text = (
        "💡 **Как со мной общаться:**\n\n"
        "1. **Запросить конкретную историю:** просто напиши тему, жанр или персонажей. "
        "Например: *«Расскажи смешную историю про робота, который учился готовить борщ»*.\n"
        "2. **Случайная история:** нажми /story.\n"
        "3. **Свободный диалог:** напиши мне свои мысли или впечатления от услышанного — я с радостью поддержу разговор!\n\n"
        "Всегда рад поделиться хорошим настроением и новой историей! ☕📖"
    )
    await message.answer(help_text)


@dp.message(Command("story"))
async def handle_story_command(message: types.Message, bot: Bot):
    """Обработчик команды /story для генерации случайной истории."""
    prompt = "Расскажи мне одну из своих самых увлекательных, тёплых и запоминающихся историй!"
    await process_and_send_story(message, bot, prompt)


@dp.message(F.text)
async def handle_text_message(message: types.Message, bot: Bot):
    """Обработчик любых текстовых сообщений пользователя."""
    prompt = message.text
    await process_and_send_story(message, bot, prompt)


async def process_and_send_story(message: types.Message, bot: Bot, prompt: str):
    """
    Отображает статус 'печатает' во время запроса к Gemini и отправляет сгенерированный ответ.
    """
    try:
        # Показываем статус «печатает» во время ожидания генерации от нейросети
        async with ChatActionSender.typing(bot=bot, chat_id=message.chat.id):
            story = await generate_story(prompt)

        # Разбиваем ответ на части, если он длиннее лимита Telegram
        chunks = split_message(story)
        for chunk in chunks:
            await message.answer(chunk)

    except Exception as e:
        logger.exception("Ошибка при обработке сообщения от пользователя %s: %s", message.chat.id, e)
        await message.answer(
            "Ой, что-то пошло не так при составлении истории... 😔\n"
            "Пожалуйста, попробуй задать вопрос ещё разок!"
        )


async def main():
    """Точка входа: валидация окружения и запуск Long Polling."""
    if not BOT_TOKEN or not BOT_TOKEN.strip():
        logger.error(
            "КРИТИЧЕСКАЯ ОШИБКА: Переменная BOT_TOKEN не найдена в переменных окружения или .env файле!"
        )
        print(
            "\n"
            "===============================================================\n"
            "❌ ОШИБКА: BOT_TOKEN не указан!\n"
            "1. Откройте файл .env в папке проекта\n"
            "2. Укажите ваш токен бота: BOT_TOKEN=ваш_токен_от_BotFather\n"
            "3. Укажите ваш ключ Gemini: GEMINI_KEY=ваш_ключ_от_Google_AI\n"
            "===============================================================\n"
        )
        return

    if not GEMINI_KEY or not GEMINI_KEY.strip():
        logger.warning(
            "ПРЕДУПРЕЖДЕНИЕ: Переменная GEMINI_KEY не найдена в .env файле. "
            "Бот запустится, но ответы Gemini будут недоступны до указания ключа."
        )

    bot = Bot(token=BOT_TOKEN)
    logger.info("Бот успешно инициализирован. Запуск long polling...")

    try:
        # Удаляем вебхуки и старые апдейты перед запуском поллинга
        await bot.delete_webhook(drop_pending_updates=True)
        await dp.start_polling(bot)
    finally:
        await bot.session.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        logger.info("Бот остановлен.")
