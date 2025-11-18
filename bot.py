#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Telegram бот для услуг цифровой обработки фото
Версия для Railway / Cloud хостинга
"""

import os
import json
import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    filters,
    ContextTypes,
    ConversationHandler
)

# Настройка логирования
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# Получение токена из переменной окружения (для Railway)
BOT_TOKEN = os.environ.get("BOT_TOKEN", "8201002086:AAHyldP6GcU4xKIvLAofcq8uuwlF7KUcZoE")

# ID администратора из переменной окружения или автоматически
ADMIN_ID = os.environ.get("ADMIN_ID")
if ADMIN_ID:
    ADMIN_ID = int(ADMIN_ID)
else:
    ADMIN_ID = None

# Файлы для хранения данных
DATA_DIR = "bot_data"
SETTINGS_FILE = os.path.join(DATA_DIR, "settings.json")
ORDERS_FILE = os.path.join(DATA_DIR, "orders.json")
GALLERY_FILE = os.path.join(DATA_DIR, "gallery.json")

# Состояния для ConversationHandler
WAITING_PHOTO = 1
WAITING_CARD_NUMBER = 2
WAITING_RESULT_PHOTO = 3
WAITING_GALLERY_PHOTOS = 4

# Создание директории для данных
os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs(os.path.join(DATA_DIR, "client_photos"), exist_ok=True)
os.makedirs(os.path.join(DATA_DIR, "result_photos"), exist_ok=True)


def load_settings():
    """Загрузка настроек"""
    if os.path.exists(SETTINGS_FILE):
        with open(SETTINGS_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {
        "card_number": "Не указан. Администратор должен установить реквизиты через /admin",
        "welcome_message": "👋 Добро пожаловать!\n\n📸 Я помогу вам с профессиональной обработкой фотографий.\n\nВыберите 'ГАЛЕРЕЯ' чтобы посмотреть примеры работ.",
        "welcome_photo": None
    }


def save_settings(settings):
    """Сохранение настроек"""
    with open(SETTINGS_FILE, 'w', encoding='utf-8') as f:
        json.dump(settings, f, ensure_ascii=False, indent=2)


def load_gallery():
    """Загрузка галереи"""
    if os.path.exists(GALLERY_FILE):
        with open(GALLERY_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {
        "restoration": [],
        "animation": [],
        "cards": []
    }


def save_gallery(gallery):
    """Сохранение галереи"""
    with open(GALLERY_FILE, 'w', encoding='utf-8') as f:
        json.dump(gallery, f, ensure_ascii=False, indent=2)


def load_orders():
    """Загрузка заказов"""
    if os.path.exists(ORDERS_FILE):
        with open(ORDERS_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {}


def save_orders(orders):
    """Сохранение заказов"""
    with open(ORDERS_FILE, 'w', encoding='utf-8') as f:
        json.dump(orders, f, ensure_ascii=False, indent=2)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик команды /start"""
    global ADMIN_ID
    
    user = update.effective_user
    
    # Установка первого пользователя как администратора
    if ADMIN_ID is None:
        ADMIN_ID = user.id
        logger.info(f"Администратор установлен: {user.id} ({user.username})")
        await update.message.reply_text(
            f"🎉 Поздравляю!\n\n"
            f"Вы стали администратором бота!\n"
            f"Ваш ID: {user.id}\n\n"
            f"Используйте /admin для управления ботом."
        )
    
    settings = load_settings()
    
    keyboard = [[InlineKeyboardButton("📁 ГАЛЕРЕЯ", callback_data="gallery_main")]]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    if settings.get("welcome_photo"):
        try:
            await update.message.reply_photo(
                photo=settings["welcome_photo"],
                caption=settings["welcome_message"],
                reply_markup=reply_markup
            )
        except:
            await update.message.reply_text(
                settings["welcome_message"],
                reply_markup=reply_markup
            )
    else:
        await update.message.reply_text(
            settings["welcome_message"],
            reply_markup=reply_markup
        )


async def gallery_main(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Главное меню галереи"""
    query = update.callback_query
    await query.answer()
    
    keyboard = [
        [InlineKeyboardButton("1️⃣ РЕСТАВРАЦИЯ / КОЛОРИЗАЦИЯ", callback_data="gallery_restoration")],
        [InlineKeyboardButton("2️⃣ АНИМАЦИЯ / ШАРЖИ", callback_data="gallery_animation")],
        [InlineKeyboardButton("3️⃣ ОТКРЫТКИ / ВИЗИТКИ / ПРИГЛАШЕНИЯ", callback_data="gallery_cards")],
        [InlineKeyboardButton("🏠 Главная", callback_data="main")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await query.edit_message_text(
        "📁 ГАЛЕРЕЯ РАБОТ\n\nВыберите категорию:",
        reply_markup=reply_markup
    )


async def show_gallery_category(update: Update, context: ContextTypes.DEFAULT_TYPE, category: str, title: str):
    """Показ фотографий из категории"""
    query = update.callback_query
    await query.answer()
    
    gallery = load_gallery()
    photos = gallery.get(category, [])
    
    if not photos:
        keyboard = [
            [InlineKeyboardButton("🔙 Назад к галерее", callback_data="gallery_main")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(
            f"{title}\n\n❌ Пока нет примеров работ в этой категории.",
            reply_markup=reply_markup
        )
        return
    
    # Сохраняем текущую категорию и индекс
    context.user_data['current_category'] = category
    context.user_data['current_index'] = 0
    context.user_data['category_title'] = title
    
    # Показываем первое фото
    await show_photo_from_gallery(update, context, query.message)


async def show_photo_from_gallery(update: Update, context: ContextTypes.DEFAULT_TYPE, message):
    """Показ фото из галереи с навигацией"""
    category = context.user_data.get('current_category')
    index = context.user_data.get('current_index', 0)
    title = context.user_data.get('category_title', '')
    
    gallery = load_gallery()
    photos = gallery.get(category, [])
    
    if not photos or index >= len(photos):
        return
    
    photo_id = photos[index]
    
    # Создаем кнопки навигации
    keyboard = []
    
    # Кнопки навигации
    nav_buttons = []
    if index > 0:
        nav_buttons.append(InlineKeyboardButton("⬅️ Назад", callback_data=f"gallery_prev_{category}"))
    if index < len(photos) - 1:
        nav_buttons.append(InlineKeyboardButton("➡️ Вперед", callback_data=f"gallery_next_{category}"))
    
    if nav_buttons:
        keyboard.append(nav_buttons)
    
    # Если это последнее фото, добавляем кнопку "ЗАКАЗАТЬ"
    if index == len(photos) - 1:
        keyboard.append([InlineKeyboardButton("✅ ЗАКАЗАТЬ", callback_data=f"order_{category}")])
    
    keyboard.append([InlineKeyboardButton("🔙 Назад к галерее", callback_data="gallery_main")])
    
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    caption = f"{title}\n\nФото {index + 1} из {len(photos)}"
    
    try:
        if message.photo:
            await message.edit_media(
                media={"type": "photo", "media": photo_id, "caption": caption},
                reply_markup=reply_markup
            )
        else:
            await message.delete()
            await message.reply_photo(
                photo=photo_id,
                caption=caption,
                reply_markup=reply_markup
            )
    except:
        try:
            await message.delete()
            await message.reply_photo(
                photo=photo_id,
                caption=caption,
                reply_markup=reply_markup
            )
        except Exception as e:
            logger.error(f"Ошибка показа фото: {e}")


async def gallery_navigation(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Навигация по галерее"""
    query = update.callback_query
    await query.answer()
    
    data = query.data
    
    if data.startswith("gallery_prev_"):
        context.user_data['current_index'] = max(0, context.user_data.get('current_index', 0) - 1)
    elif data.startswith("gallery_next_"):
        context.user_data['current_index'] = context.user_data.get('current_index', 0) + 1
    
    await show_photo_from_gallery(update, context, query.message)


async def order_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Начало оформления заказа"""
    query = update.callback_query
    await query.answer()
    
    category = query.data.replace("order_", "")
    context.user_data['order_category'] = category
    
    category_names = {
        "restoration": "Реставрация / Колоризация",
        "animation": "Анимация / Шаржи",
        "cards": "Открытки / Визитки / Приглашения"
    }
    
    settings = load_settings()
    
    keyboard = [[InlineKeyboardButton("❌ Отменить", callback_data="gallery_main")]]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await query.edit_message_text(
        f"📝 ОФОРМЛЕНИЕ ЗАКАЗА\n\n"
        f"Категория: {category_names.get(category, 'Неизвестно')}\n\n"
        f"📤 Пожалуйста, загрузите ваши фотографии для обработки.\n"
        f"Вы можете отправить одно или несколько фото.\n\n"
        f"После загрузки фото отправьте команду /done\n\n"
        f"💳 Реквизиты для оплаты:\n{settings['card_number']}",
        reply_markup=reply_markup
    )
    
    return WAITING_PHOTO


async def receive_client_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Получение фото от клиента"""
    user = update.effective_user
    
    if 'order_photos' not in context.user_data:
        context.user_data['order_photos'] = []
    
    if update.message.photo:
        photo = update.message.photo[-1]
        context.user_data['order_photos'].append(photo.file_id)
        
        await update.message.reply_text(
            f"✅ Фото {len(context.user_data['order_photos'])} получено!\n\n"
            f"Можете отправить еще фото или напишите /done когда закончите."
        )
    
    return WAITING_PHOTO


async def order_complete(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Завершение оформления заказа"""
    user = update.effective_user
    
    if 'order_photos' not in context.user_data or not context.user_data['order_photos']:
        await update.message.reply_text("❌ Вы не загрузили ни одного фото. Попробуйте снова через /start")
        return ConversationHandler.END
    
    # Сохраняем заказ
    orders = load_orders()
    order_id = f"{user.id}_{len(orders) + 1}"
    
    orders[order_id] = {
        "user_id": user.id,
        "username": user.username or "Не указан",
        "first_name": user.first_name or "Не указано",
        "category": context.user_data.get('order_category', 'unknown'),
        "photos": context.user_data['order_photos'],
        "status": "waiting_payment"
    }
    
    save_orders(orders)
    
    # Уведомляем администратора
    if ADMIN_ID:
        try:
            category_names = {
                "restoration": "Реставрация / Колоризация",
                "animation": "Анимация / Шаржи",
                "cards": "Открытки / Визитки / Приглашения"
            }
            
            await context.bot.send_message(
                ADMIN_ID,
                f"🔔 НОВЫЙ ЗАКАЗ!\n\n"
                f"ID заказа: {order_id}\n"
                f"От: {user.first_name} (@{user.username})\n"
                f"Категория: {category_names.get(orders[order_id]['category'], 'Неизвестно')}\n"
                f"Фотографий: {len(context.user_data['order_photos'])}\n\n"
                f"Используйте /admin для управления заказами"
            )
            
            # Отправляем фото администратору
            for photo_id in context.user_data['order_photos']:
                await context.bot.send_photo(ADMIN_ID, photo=photo_id)
                
        except Exception as e:
            logger.error(f"Ошибка отправки уведомления администратору: {e}")
    
    await update.message.reply_text(
        f"✅ Ваш заказ принят!\n\n"
        f"📋 ID заказа: {order_id}\n"
        f"📸 Фотографий загружено: {len(context.user_data['order_photos'])}\n\n"
        f"После оплаты я начну работу над вашими фото.\n"
        f"Готовые фото будут отправлены вам в этот чат.\n\n"
        f"Спасибо за заказ! 😊"
    )
    
    # Очищаем данные
    context.user_data.clear()
    
    return ConversationHandler.END


async def cancel_order(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Отмена заказа"""
    context.user_data.clear()
    await update.message.reply_text(
        "❌ Заказ отменен. Напишите /start чтобы начать снова."
    )
    return ConversationHandler.END


async def admin_panel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Админ-панель"""
    user = update.effective_user
    
    if user.id != ADMIN_ID:
        await update.message.reply_text("❌ У вас нет доступа к админ-панели.")
        return
    
    keyboard = [
        [InlineKeyboardButton("💳 Изменить реквизиты", callback_data="admin_change_card")],
        [InlineKeyboardButton("📋 Список заказов", callback_data="admin_orders")],
        [InlineKeyboardButton("📸 Управление галереей", callback_data="admin_gallery")],
        [InlineKeyboardButton("🏠 Главная", callback_data="main")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await update.message.reply_text(
        "👨‍💼 АДМИН-ПАНЕЛЬ\n\nВыберите действие:",
        reply_markup=reply_markup
    )


async def admin_orders_list(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Список заказов"""
    query = update.callback_query
    await query.answer()
    
    orders = load_orders()
    
    if not orders:
        keyboard = [[InlineKeyboardButton("🔙 Назад", callback_data="admin_back")]]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(
            "📋 Заказов пока нет.",
            reply_markup=reply_markup
        )
        return
    
    text = "📋 СПИСОК ЗАКАЗОВ:\n\n"
    keyboard = []
    
    for order_id, order in orders.items():
        status_emoji = "⏳" if order['status'] == "waiting_payment" else "✅"
        text += f"{status_emoji} {order_id} - {order['first_name']}\n"
        keyboard.append([InlineKeyboardButton(
            f"{order_id}", 
            callback_data=f"admin_order_{order_id}"
        )])
    
    keyboard.append([InlineKeyboardButton("🔙 Назад", callback_data="admin_back")])
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await query.edit_message_text(text, reply_markup=reply_markup)


async def admin_order_detail(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Детали заказа"""
    query = update.callback_query
    await query.answer()
    
    order_id = query.data.replace("admin_order_", "")
    orders = load_orders()
    
    if order_id not in orders:
        await query.edit_message_text("❌ Заказ не найден.")
        return
    
    order = orders[order_id]
    
    category_names = {
        "restoration": "Реставрация / Колоризация",
        "animation": "Анимация / Шаржи",
        "cards": "Открытки / Визитки / Приглашения"
    }
    
    status_text = "Ожидает оплаты" if order['status'] == "waiting_payment" else "Завершен"
    
    keyboard = [
        [InlineKeyboardButton("📤 Отправить результат", callback_data=f"admin_send_result_{order_id}")],
        [InlineKeyboardButton("🔙 К списку заказов", callback_data="admin_orders")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    text = (
        f"📋 ЗАКАЗ {order_id}\n\n"
        f"👤 Клиент: {order['first_name']} (@{order['username']})\n"
        f"📂 Категория: {category_names.get(order['category'], 'Неизвестно')}\n"
        f"📸 Фотографий: {len(order['photos'])}\n"
        f"📊 Статус: {status_text}\n\n"
        f"Сейчас отправлю фото клиента..."
    )
    
    await query.edit_message_text(text, reply_markup=reply_markup)
    
    # Отправляем фото клиента
    for photo_id in order['photos']:
        try:
            await context.bot.send_photo(ADMIN_ID, photo=photo_id)
        except Exception as e:
            logger.error(f"Ошибка отправки фото: {e}")


async def admin_send_result(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Запрос на отправку результата"""
    query = update.callback_query
    await query.answer()
    
    order_id = query.data.replace("admin_send_result_", "")
    context.user_data['result_order_id'] = order_id
    
    await query.edit_message_text(
        f"📤 Отправка результата для заказа {order_id}\n\n"
        f"Пожалуйста, отправьте готовые фото.\n"
        f"Когда закончите, напишите /done"
    )
    
    return WAITING_RESULT_PHOTO


async def receive_result_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Получение готовых фото от администратора"""
    if 'result_photos' not in context.user_data:
        context.user_data['result_photos'] = []
    
    if update.message.photo:
        photo = update.message.photo[-1]
        context.user_data['result_photos'].append(photo.file_id)
        
        await update.message.reply_text(
            f"✅ Фото {len(context.user_data['result_photos'])} получено!\n\n"
            f"Можете отправить еще или напишите /done"
        )
    
    return WAITING_RESULT_PHOTO


async def send_result_to_client(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Отправка результата клиенту"""
    order_id = context.user_data.get('result_order_id')
    
    if not order_id or 'result_photos' not in context.user_data:
        await update.message.reply_text("❌ Ошибка. Попробуйте снова через /admin")
        return ConversationHandler.END
    
    orders = load_orders()
    
    if order_id not in orders:
        await update.message.reply_text("❌ Заказ не найден.")
        return ConversationHandler.END
    
    order = orders[order_id]
    client_id = order['user_id']
    
    # Отправляем фото клиенту
    try:
        await context.bot.send_message(
            client_id,
            f"✅ Ваш заказ готов!\n\n"
            f"📋 ID заказа: {order_id}\n"
            f"Спасибо за заказ! Буду рад видеть вас снова! 😊"
        )
        
        for photo_id in context.user_data['result_photos']:
            await context.bot.send_photo(client_id, photo=photo_id)
        
        # Обновляем статус заказа
        orders[order_id]['status'] = "completed"
        save_orders(orders)
        
        await update.message.reply_text(
            f"✅ Результат отправлен клиенту!\n\n"
            f"Фотографий отправлено: {len(context.user_data['result_photos'])}"
        )
        
    except Exception as e:
        logger.error(f"Ошибка отправки результата: {e}")
        await update.message.reply_text(f"❌ Ошибка отправки: {e}")
    
    context.user_data.clear()
    return ConversationHandler.END


async def admin_change_card(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Изменение реквизитов карты"""
    query = update.callback_query
    await query.answer()
    
    await query.edit_message_text(
        "💳 ИЗМЕНЕНИЕ РЕКВИЗИТОВ\n\n"
        "Отправьте новые реквизиты карты для оплаты.\n"
        "Например: 1234 5678 9012 3456\n\n"
        "Или напишите /cancel для отмены."
    )
    
    return WAITING_CARD_NUMBER


async def save_card_number(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Сохранение номера карты"""
    card_number = update.message.text
    
    settings = load_settings()
    settings['card_number'] = card_number
    save_settings(settings)
    
    await update.message.reply_text(
        f"✅ Реквизиты обновлены!\n\n"
        f"Новые реквизиты:\n{card_number}"
    )
    
    return ConversationHandler.END


async def admin_gallery_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Меню управления галереей"""
    query = update.callback_query
    await query.answer()
    
    keyboard = [
        [InlineKeyboardButton("➕ Добавить фото в Реставрация/Колоризация", callback_data="admin_add_restoration")],
        [InlineKeyboardButton("➕ Добавить фото в Анимация/Шаржи", callback_data="admin_add_animation")],
        [InlineKeyboardButton("➕ Добавить фото в Открытки/Визитки", callback_data="admin_add_cards")],
        [InlineKeyboardButton("🔙 Назад", callback_data="admin_back")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    gallery = load_gallery()
    
    text = (
        "📸 УПРАВЛЕНИЕ ГАЛЕРЕЕЙ\n\n"
        f"Реставрация/Колоризация: {len(gallery.get('restoration', []))} фото\n"
        f"Анимация/Шаржи: {len(gallery.get('animation', []))} фото\n"
        f"Открытки/Визитки: {len(gallery.get('cards', []))} фото\n\n"
        "Выберите категорию для добавления фото:"
    )
    
    await query.edit_message_text(text, reply_markup=reply_markup)


async def admin_add_gallery_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Добавление фото в галерею"""
    query = update.callback_query
    await query.answer()
    
    category_map = {
        "admin_add_restoration": "restoration",
        "admin_add_animation": "animation",
        "admin_add_cards": "cards"
    }
    
    category = category_map.get(query.data)
    context.user_data['gallery_category'] = category
    
    category_names = {
        "restoration": "Реставрация / Колоризация",
        "animation": "Анимация / Шаржи",
        "cards": "Открытки / Визитки / Приглашения"
    }
    
    await query.edit_message_text(
        f"📸 Добавление фото в категорию:\n{category_names[category]}\n\n"
        f"Отправьте фотографии для галереи.\n"
        f"Когда закончите, напишите /done"
    )
    
    return WAITING_GALLERY_PHOTOS


async def receive_gallery_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Получение фото для галереи"""
    if 'gallery_photos' not in context.user_data:
        context.user_data['gallery_photos'] = []
    
    if update.message.photo:
        photo = update.message.photo[-1]
        context.user_data['gallery_photos'].append(photo.file_id)
        
        await update.message.reply_text(
            f"✅ Фото {len(context.user_data['gallery_photos'])} добавлено!\n\n"
            f"Отправьте еще или напишите /done"
        )
    
    return WAITING_GALLERY_PHOTOS


async def save_gallery_photos(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Сохранение фото в галерею"""
    category = context.user_data.get('gallery_category')
    
    if not category or 'gallery_photos' not in context.user_data:
        await update.message.reply_text("❌ Ошибка. Попробуйте снова через /admin")
        return ConversationHandler.END
    
    gallery = load_gallery()
    
    if category not in gallery:
        gallery[category] = []
    
    gallery[category].extend(context.user_data['gallery_photos'])
    save_gallery(gallery)
    
    category_names = {
        "restoration": "Реставрация / Колоризация",
        "animation": "Анимация / Шаржи",
        "cards": "Открытки / Визитки / Приглашения"
    }
    
    await update.message.reply_text(
        f"✅ Фотографии добавлены в галерею!\n\n"
        f"Категория: {category_names[category]}\n"
        f"Добавлено: {len(context.user_data['gallery_photos'])} фото"
    )
    
    context.user_data.clear()
    return ConversationHandler.END


async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик кнопок"""
    query = update.callback_query
    await query.answer()
    
    data = query.data
    
    if data == "main":
        settings = load_settings()
        keyboard = [[InlineKeyboardButton("📁 ГАЛЕРЕЯ", callback_data="gallery_main")]]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(
            settings["welcome_message"],
            reply_markup=reply_markup
        )
    
    elif data == "gallery_main":
        await gallery_main(update, context)
    
    elif data == "gallery_restoration":
        await show_gallery_category(update, context, "restoration", "1️⃣ РЕСТАВРАЦИЯ / КОЛОРИЗАЦИЯ")
    
    elif data == "gallery_animation":
        await show_gallery_category(update, context, "animation", "2️⃣ АНИМАЦИЯ / ШАРЖИ")
    
    elif data == "gallery_cards":
        await show_gallery_category(update, context, "cards", "3️⃣ ОТКРЫТКИ / ВИЗИТКИ / ПРИГЛАШЕНИЯ")
    
    elif data.startswith("gallery_prev_") or data.startswith("gallery_next_"):
        await gallery_navigation(update, context)
    
    elif data.startswith("order_"):
        return await order_start(update, context)
    
    elif data == "admin_back":
        keyboard = [
            [InlineKeyboardButton("💳 Изменить реквизиты", callback_data="admin_change_card")],
            [InlineKeyboardButton("📋 Список заказов", callback_data="admin_orders")],
            [InlineKeyboardButton("📸 Управление галереей", callback_data="admin_gallery")],
            [InlineKeyboardButton("🏠 Главная", callback_data="main")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text("👨‍💼 АДМИН-ПАНЕЛЬ\n\nВыберите действие:", reply_markup=reply_markup)
    
    elif data == "admin_orders":
        await admin_orders_list(update, context)
    
    elif data.startswith("admin_order_"):
        await admin_order_detail(update, context)
    
    elif data.startswith("admin_send_result_"):
        return await admin_send_result(update, context)
    
    elif data == "admin_gallery":
        await admin_gallery_menu(update, context)
    
    elif data.startswith("admin_add_"):
        return await admin_add_gallery_photo(update, context)
    
    elif data == "admin_change_card":
        return await admin_change_card(update, context)


def main():
    """Запуск бота"""
    # Создание приложения
    application = Application.builder().token(BOT_TOKEN).build()
    
    # Обработчик оформления заказа
    order_handler = ConversationHandler(
        entry_points=[CallbackQueryHandler(order_start, pattern="^order_")],
        states={
            WAITING_PHOTO: [
                MessageHandler(filters.PHOTO, receive_client_photo),
                CommandHandler("done", order_complete),
            ],
        },
        fallbacks=[CommandHandler("cancel", cancel_order)],
        per_message=False
    )
    
    # Обработчик отправки результата
    result_handler = ConversationHandler(
        entry_points=[CallbackQueryHandler(admin_send_result, pattern="^admin_send_result_")],
        states={
            WAITING_RESULT_PHOTO: [
                MessageHandler(filters.PHOTO, receive_result_photo),
                CommandHandler("done", send_result_to_client),
            ],
        },
        fallbacks=[CommandHandler("cancel", cancel_order)],
        per_message=False
    )
    
    # Обработчик изменения карты
    card_handler = ConversationHandler(
        entry_points=[CallbackQueryHandler(admin_change_card, pattern="^admin_change_card$")],
        states={
            WAITING_CARD_NUMBER: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, save_card_number),
            ],
        },
        fallbacks=[CommandHandler("cancel", cancel_order)],
        per_message=False
    )
    
    # Обработчик добавления фото в галерею
    gallery_handler = ConversationHandler(
        entry_points=[CallbackQueryHandler(admin_add_gallery_photo, pattern="^admin_add_")],
        states={
            WAITING_GALLERY_PHOTOS: [
                MessageHandler(filters.PHOTO, receive_gallery_photo),
                CommandHandler("done", save_gallery_photos),
            ],
        },
        fallbacks=[CommandHandler("cancel", cancel_order)],
        per_message=False
    )
    
    # Добавление обработчиков
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("admin", admin_panel))
    application.add_handler(order_handler)
    application.add_handler(result_handler)
    application.add_handler(card_handler)
    application.add_handler(gallery_handler)
    application.add_handler(CallbackQueryHandler(button_handler))
    
    # Запуск бота
    logger.info("🤖 Бот запущен и готов к работе на Railway!")
    logger.info(f"👨‍💼 Admin ID: {ADMIN_ID if ADMIN_ID else 'Не установлен - первый пользователь станет администратором'}")
    
    application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == '__main__':
    main()
