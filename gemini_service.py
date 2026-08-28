"""
Сервис взаимодействия с Google Gemini API.
"""

import logging
import os
from typing import Optional, Tuple
import aiohttp
from prompts import SYSTEM_PROMPT

logger = logging.getLogger(__name__)

PRIMARY_MODEL = "gemini-flash-latest"
FALLBACK_MODEL = "gemini-3.5-flash"
API_URL_TEMPLATE = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


async def _send_gemini_request(
    session: aiohttp.ClientSession,
    model: str,
    prompt: str,
    api_key: str,
) -> Tuple[int, dict]:
    """
    Отправляет POST-запрос к Gemini REST API.
    Возвращает (HTTP status code, JSON response data).
    """
    url = f"{API_URL_TEMPLATE.format(model=model)}?key={api_key}"
    payload = {
        "contents": [
            {
                "role": "user",
                "parts": [{"text": prompt}],
            }
        ],
        "system_instruction": {
            "parts": [{"text": SYSTEM_PROMPT}],
        },
        "generationConfig": {
            "temperature": 0.85,
        },
    }

    async with session.post(
        url,
        json=payload,
        timeout=aiohttp.ClientTimeout(total=90),
    ) as resp:
        status = resp.status
        try:
            data = await resp.json()
        except Exception:
            text = await resp.text()
            data = {"raw_text": text, "error": {"message": text, "code": status}}
        return status, data


async def generate_story(user_prompt: str) -> str:
    """
    Генерирует историю на основе запроса пользователя с помощью Gemini API.
    По умолчанию используется модель gemini-flash-latest.
    При ошибке 503 выполняется автоматический повторный запрос с моделью gemini-3.5-flash.
    """
    gemini_key = os.getenv("GEMINI_KEY")
    if not gemini_key or not gemini_key.strip():
        logger.error("GEMINI_KEY не задан в переменных окружения")
        return (
            "⚠️ Ключ Google Gemini не найден.\n"
            "Пожалуйста, добавьте переменную GEMINI_KEY в файл .env и перезапустите бота."
        )

    clean_prompt = user_prompt.strip() if user_prompt else "Расскажи интересную и тёплую историю!"

    async with aiohttp.ClientSession() as session:
        # Попытка 1: Основная модель (gemini-flash-latest)
        logger.info("Запрос к Gemini: модель %s", PRIMARY_MODEL)
        try:
            status, data = await _send_gemini_request(session, PRIMARY_MODEL, clean_prompt, gemini_key)
        except Exception as e:
            logger.error("Ошибка соединения при запросе к %s: %s", PRIMARY_MODEL, e)
            return f"❌ Ошибка соединения при обращении к нейросети: {e}"

        # Проверка на ошибку 503 (Service Unavailable / Overloaded)
        is_503_error = status == 503 or (
            isinstance(data, dict)
            and data.get("error", {}).get("code") == 503
        )

        if is_503_error:
            logger.warning(
                "Модель %s вернула ошибку 503. Повторяем запрос с резервной моделью %s...",
                PRIMARY_MODEL,
                FALLBACK_MODEL,
            )
            try:
                status, data = await _send_gemini_request(
                    session, FALLBACK_MODEL, clean_prompt, gemini_key
                )
            except Exception as e:
                logger.error("Ошибка соединения при запросе к %s: %s", FALLBACK_MODEL, e)
                return f"❌ Ошибка соединения при обращении к резервной модели: {e}"

        # Проверка успешного ответа
        if status != 200:
            error_msg = "Неизвестная ошибка"
            if isinstance(data, dict) and "error" in data:
                error_msg = data["error"].get("message", str(data["error"]))
            elif isinstance(data, dict) and "raw_text" in data:
                error_msg = data["raw_text"]
            logger.error("Gemini API вернул статус %d: %s", status, error_msg)
            return f"⚠️ Не удалось сгенерировать историю (Код {status}):\n{error_msg}"

        # Извлечение текста истории из ответа Gemini
        try:
            candidates = data.get("candidates", [])
            if candidates:
                candidate = candidates[0]
                content = candidate.get("content", {})
                parts = content.get("parts", [])
                if parts and "text" in parts[0]:
                    story_text = parts[0]["text"].strip()
                    if story_text:
                        return story_text

                finish_reason = candidate.get("finishReason")
                if finish_reason:
                    logger.warning("Генерация завершена с причиной: %s", finish_reason)
                    return f"История была прервана (причина: {finish_reason}). Попробуйте задать другую тему!"

            return "Хм, кажется, у меня сейчас нет слов для этой истории... Спроси меня о чём-нибудь ещё!"
        except Exception as e:
            logger.error("Ошибка парсинга ответа Gemini: %s", e)
            return "⚠️ Произошла ошибка при обработке ответа нейросети."
