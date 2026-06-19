import os
import logging
import asyncio
from io import BytesIO
from PIL import Image
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, CallbackQueryHandler, filters, ContextTypes
import time

# Настройка логирования
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# Токен бота
BOT_TOKEN = "8997407897:AAHBvSU2AwUGp0LqXW9z1ijDkzMziAVBLWs"

# Словарь для хранения временных данных пользователей
user_data = {}


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Отправка приветственного сообщения"""
    await update.message.reply_text(
        "Пр, я бот от @jetcodr. \n\n"
        "Отправь мне фото, а я нарежу его под телеграмм истории\n"
    )


async def handle_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка полученного фото"""
    user_id = update.effective_user.id

    # Отправляем уведомление о начале загрузки
    await update.message.reply_text("Загружаю фото...")

    try:
        # Получаем фото самого высокого качества
        photo_file = await update.message.photo[-1].get_file()

        # Скачиваем фото в память (с таймаутом)
        photo_bytes = await photo_file.download_as_bytearray()

        # Проверяем размер изображения
        image = Image.open(BytesIO(photo_bytes))
        width, height = image.size

        # Если изображение слишком большое, уменьшаем его
        max_size = 3000
        if width > max_size or height > max_size:
            ratio = min(max_size / width, max_size / height)
            new_size = (int(width * ratio), int(height * ratio))
            image = image.resize(new_size, Image.Resampling.LANCZOS)

            # Сохраняем обратно в байты
            buffer = BytesIO()
            image.save(buffer, format='JPEG', quality=90)
            photo_bytes = buffer.getvalue()

        # Сохраняем фото в словарь пользователя
        user_data[user_id] = {
            'photo': photo_bytes,
            'filename': 'jetcode.jpg'
        }

        # Создаем клавиатуру с вариантами нарезки
        keyboard = [
            [
                InlineKeyboardButton("3 части", callback_data="3"),
                InlineKeyboardButton("4 части", callback_data="4"),
            ],
            [
                InlineKeyboardButton("6 частей", callback_data="6"),
                InlineKeyboardButton("9 частей", callback_data="9"),
            ],
            [
                InlineKeyboardButton("12 частей", callback_data="12"),
                InlineKeyboardButton("15 частей", callback_data="15"),
            ]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)

        await update.message.reply_text(
            f"Фото получено Размер: {width}×{height} px\n"
            f"Выбери количество нарезок",
            reply_markup=reply_markup
        )

    except Exception as e:
        logger.error(f"Ошибка при загрузке фото: {e}")
        await update.message.reply_text("Ошибка при загрузке фото. Попробуй еще раз.")


async def split_image(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Нарезка изображения и отправка частей"""
    query = update.callback_query
    await query.answer()

    user_id = query.from_user.id
    parts = int(query.data)

    # Проверяем, есть ли фото пользователя
    if user_id not in user_data:
        await query.edit_message_text("Ошибка! Отправьте фото сначала.")
        return

    # Получаем фото из памяти
    photo_bytes = user_data[user_id]['photo']
    original_filename = user_data[user_id]['filename']

    try:
        # Открываем изображение
        image = Image.open(BytesIO(photo_bytes))
        img_width, img_height = image.size

        # Определяем количество строк и столбцов
        if parts == 3:
            cols, rows = 3, 1
        elif parts == 4:
            cols, rows = 2, 2
        elif parts == 6:
            cols, rows = 3, 2
        elif parts == 9:
            cols, rows = 3, 3
        elif parts == 12:
            cols, rows = 4, 3
        elif parts == 15:
            cols, rows = 5, 3
        else:
            await query.edit_message_text("Неподдерживаемое количество частей.")
            return

        # Вычисляем размер одной части
        part_width = img_width // cols
        part_height = img_height // rows

        # Уведомляем пользователя о начале нарезки
        await query.edit_message_text(
            f"Начинаю нарезку на {parts} частей ({cols}×{rows})...\n"
            f"Размер одной части: {part_width}×{part_height} px"
        )

        # Нарезаем изображение с оптимизацией
        parts_list = []

        # Используем меньший размер для быстрой обработки
        for row in range(rows):
            for col in range(cols):
                left = col * part_width
                top = row * part_height
                right = left + part_width
                bottom = top + part_height

                # Обрезаем часть
                part = image.crop((left, top, right, bottom))

                # Сохраняем с оптимизацией
                img_bytes = BytesIO()
                if image.mode == 'RGBA':
                    part.save(img_bytes, format='PNG', optimize=True)
                else:
                    part.save(img_bytes, format='JPEG', quality=90, optimize=True)
                img_bytes.seek(0)
                parts_list.append(img_bytes)

        # Отправляем части с задержкой между отправками
        await query.edit_message_text(f"Отправляю {len(parts_list)} частей...")

        # Отправляем части по одной с небольшой задержкой
        for i, img_bytes in enumerate(parts_list, 1):
            try:
                filename = f"part_{i:02d}_of_{len(parts_list)}.jpg"

                # Отправляем как документ
                await query.message.reply_document(
                    document=img_bytes,
                    filename=filename,
                    caption=f"Часть {i} из {len(parts_list)}"
                )

                # Небольшая задержка между отправками для избежания ограничений
                await asyncio.sleep(0.3)

            except Exception as e:
                logger.error(f"Ошибка при отправке части {i}: {e}")

        await query.message.reply_text(
            f"Изображение нарезано на {len(parts_list)} частей.\n"
        )

        # Очищаем данные пользователя
        if user_id in user_data:
            del user_data[user_id]

    except Exception as e:
        logger.error(f"Ошибка при нарезке: {e}")
        await query.edit_message_text(
            f"Произошла ошибка при нарезке изображения.\n"
            f"Попробуйте отправить изображение поменьше."
        )



async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Отмена операции"""
    user_id = update.effective_user.id
    if user_id in user_data:
        del user_data[user_id]
        await update.message.reply_text("Операция отменена. Данные удалены.")
    else:
        await update.message.reply_text("Нет активных операций для отмены.")


async def error_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик ошибок"""
    logger.error(f"Update {update} caused error {context.error}")

    try:
        if update and update.effective_message:
            await update.effective_message.reply_text(
                "Произошла ошибка. Попробуйте еще раз или отправьте изображение поменьше."
            )
    except:
        pass


def main():
    """Запуск бота"""
    # Создаем приложение
    application = Application.builder().token(BOT_TOKEN).build()

    # Регистрируем обработчики команд
    application.add_handler(CommandHandler("start", start))

    application.add_handler(CommandHandler("cancel", cancel))

    # Регистрируем обработчик фото
    application.add_handler(MessageHandler(filters.PHOTO, handle_photo))

    # Регистрируем обработчик callback-запросов
    application.add_handler(CallbackQueryHandler(split_image))

    # Регистрируем обработчик ошибок
    application.add_error_handler(error_handler)

    # Запускаем бота
    print("Бот запущен...")
    application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()