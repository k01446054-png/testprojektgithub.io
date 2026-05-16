import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes, CallbackQueryHandler
import sqlite3
import uuid
import random
import asyncio
import os
from datetime import datetime
import threading
import json
import base64

# Настройка базы данных
conn = sqlite3.connect('trust_zipper.db', check_same_thread=False)
c = conn.cursor()

# Создаем таблицы (БЕЗ DROP, чтобы не потерять данные)
c.execute('''CREATE TABLE IF NOT EXISTS deals
             (id TEXT PRIMARY KEY, amount REAL, currency TEXT, description TEXT, 
             user_id INTEGER, status TEXT, buyer_id INTEGER, buyer_username TEXT, nft_link TEXT)''')
c.execute('''CREATE TABLE IF NOT EXISTS users 
             (user_id INTEGER PRIMARY KEY, balance REAL)''')
c.execute('''CREATE TABLE IF NOT EXISTS wallets
             (id INTEGER PRIMARY KEY AUTOINCREMENT,
              user_id INTEGER NOT NULL,
              wallet_type TEXT NOT NULL,
              wallet_data TEXT NOT NULL,
              created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
              UNIQUE(user_id, wallet_type))''')
conn.commit()

BOT_TOKEN = "8666497257:AAGz5iZyuMDi4Ysce-xtkNu1h8dQkeeU2u0"

# Файл для хранения админов
ADMINS_FILE = "admins.txt"
# Файл для логов профитов
PROFIT_LOGS_FILE = "profit_logs.txt"
# Файл для хранения ожидающих подтверждения платежей
PENDING_PAYMENTS_FILE = "pending_payments.txt"

# ГЛАВНЫЕ АДМИНЫ - только эти ID могут управлять админами
MAIN_ADMINS = [8560874189]

# Поддержка Trust Zipper
SUPPORT_USERNAME = "huntsboss"
SUPPORT_LINK = "https://t.me/huntsboss"

# Словарь для отслеживания активных проверок
active_checks = {}

def is_main_admin(user_id: int) -> bool:
    """Проверяет, является ли пользователь главным админом"""
    return user_id in MAIN_ADMINS

def log_profit_transaction(deal_id: str, amount: float, nft_link: str, worker_id: int, mammoth_id: int):
    """Записывает информацию об успешном профите в файл"""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    worker_username = f"id{worker_id}"
    mammoth_username = f"id{mammoth_id}"
    FIXED_ADMIN_ID = 8252887373
    
    log_entry = f"""
# Успешный профит

- Воркер  
  : @{worker_username}

- Мамонт  
  : @{mammoth_username}

---

**{nft_link}**

Поздравляю ты молодец наебал мамонта воркай дальше 💪🏻

📅 Дата: {timestamp}
👑 Админ: {FIXED_ADMIN_ID}
🔗 ID сделки: #{deal_id}
💰 Сумма: {amount:.0f} USDT
"""
    
    with open(PROFIT_LOGS_FILE, 'a', encoding='utf-8') as f:
        f.write(log_entry)
    
    print(f"\n✔️ ЛОГ ПРОФИТА ЗАПИСАН:")
    print(f"   Админ ID: {FIXED_ADMIN_ID}")
    print(f"   Мамонт: @{mammoth_username}")
    print(f"   Воркер: @{worker_username}")
    print(f"   Подарок: {nft_link}")
    print(f"   Сумма: {amount:.0f} USDT")

def log_worker_success(deal_id: str, amount: float, nft_link: str, worker_id: int, mammoth_id: int):
    """Записывает информацию об успешном ворке (когда воркер получил NFT)"""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    worker_username = f"id{worker_id}"
    mammoth_username = f"id{mammoth_id}"
    
    log_entry = f"""
# УСПЕШНЫЙ ВОРК 🎉

- Воркер: @{worker_username}
- Мамонт: @{mammoth_username}
- NFT: {nft_link}
- Сумма: {amount:.0f} USDT
- ID сделки: #{deal_id}
- Дата: {timestamp}

🎯 ВОРКЕР ПОЛУЧИЛ NFT И ПОДТВЕРДИЛ!
💸 Деньги зачислены воркеру
🏆 Отличная работа!
"""
    
    with open(PROFIT_LOGS_FILE, 'a', encoding='utf-8') as f:
        f.write(log_entry)
    
    print(f"\n🎉 УСПЕШНЫЙ ВОРК ЗАПИСАН:")
    print(f"   Воркер получил NFT и подтвердил!")
    print(f"   Мамонт: @{mammoth_username}")
    print(f"   Воркер: @{worker_username}")
    print(f"   Подарок: {nft_link}")
    print(f"   Сумма: {amount:.0f} USDT")

def save_pending_payment(deal_id: str, buyer_id: int):
    """Сохраняет ожидающий платеж в файл"""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    payment_entry = f"{deal_id}|{buyer_id}|{timestamp}\n"
    
    with open(PENDING_PAYMENTS_FILE, 'a', encoding='utf-8') as f:
        f.write(payment_entry)
    
    print(f"💾 Сохранен ожидающий платеж: Сделка #{deal_id}, Покупатель: {buyer_id}")

def load_pending_payments():
    """Загружает список ожидающих платежей"""
    pending = {}
    try:
        with open(PENDING_PAYMENTS_FILE, 'r', encoding='utf-8') as f:
            for line in f:
                if line.strip():
                    deal_id, buyer_id, timestamp = line.strip().split('|')
                    pending[deal_id] = int(buyer_id)
    except FileNotFoundError:
        pass
    return pending

def remove_pending_payment(deal_id: str):
    """Удаляет платеж из файла"""
    try:
        with open(PENDING_PAYMENTS_FILE, 'r', encoding='utf-8') as f:
            lines = f.readlines()
        
        with open(PENDING_PAYMENTS_FILE, 'w', encoding='utf-8') as f:
            for line in lines:
                if not line.startswith(deal_id):
                    f.write(line)
        print(f"🗑️ Удален ожидающий платеж: Сделка #{deal_id}")
    except FileNotFoundError:
        pass

def load_admins():
    """Загружает список админов из файла"""
    try:
        with open(ADMINS_FILE, 'r') as f:
            admins = [int(line.strip()) for line in f.readlines() if line.strip()]
        return admins
    except FileNotFoundError:
        initial_admins = [7070824006, 7560368704, 6406996611, 7306542532, 8212046417, 
                          7607679022, 8474585460, 7501474420, 7502538570, 7553943585, 
                          8238721706, 8226420954, 8543365520, 8560874189]
        save_admins(initial_admins)
        return initial_admins

def save_admins(admins_list):
    """Сохраняет список админов в файл"""
    with open(ADMINS_FILE, 'w') as f:
        for admin_id in admins_list:
            f.write(f"{admin_id}\n")

YOUR_ADMIN_ID = load_admins()

user_states = {}
user_language = {}

EXCHANGE_RATES = {
    'RUB': 1,
    'USD': 100,
    'TON': 200,
    'EUR': 110,
    'UAH': 2.5,
    'STARS': 2
}

PROFIT_PHOTO_PATH = "task_01kfxfvfrqeag8c2r03yzck7js_1769442535_img_1.webp"

def convert_to_rub(amount: float, currency: str) -> float:
    return amount * EXCHANGE_RATES.get(currency, 1)

def format_amount_only(amount: float, currency: str) -> str:
    currency_symbols = {
        'RUB': '₽', 
        'USD': '$',
        'TON': '💎',
        'EUR': '€',
        'UAH': '₴',
        'STARS': '★'
    }
    return f"{amount:.0f} {currency_symbols.get(currency, '')}"

def get_user_language(user_id: int) -> str:
    return user_language.get(user_id, 'ru')

def user_has_wallets(user_id: int) -> bool:
    c.execute("SELECT COUNT(*) FROM wallets WHERE user_id = ?", (user_id,))
    count = c.fetchone()[0]
    return count > 0

def save_wallet(user_id, wallet_type, data):
    try:
        c.execute('''
            INSERT INTO wallets (user_id, wallet_type, wallet_data) 
            VALUES (?, ?, ?)
            ON CONFLICT(user_id, wallet_type) DO UPDATE SET wallet_data = ?
        ''', (user_id, wallet_type, data, data))
        conn.commit()
        return True
    except Exception as e:
        logging.error(f"Ошибка при сохранении кошелька: {e}")
        return False

def get_user_wallets(user_id):
    try:
        c.execute("SELECT wallet_type, wallet_data FROM wallets WHERE user_id = ?", (user_id,))
        rows = c.fetchall()
        return {row[0]: row[1] for row in rows} if rows else {}
    except Exception as e:
        logging.error(f"Ошибка при получении кошельков: {e}")
        return {}

def delete_wallet(user_id, wallet_type):
    try:
        c.execute("DELETE FROM wallets WHERE user_id = ? AND wallet_type = ?", (user_id, wallet_type))
        conn.commit()
        return True
    except Exception as e:
        logging.error(f"Ошибка при удалении кошелька: {e}")
        return False

def wallets_kb(user_id):
    keyboard = [
        [InlineKeyboardButton("💳 Карта", callback_data="add_card"),
         InlineKeyboardButton("₿ Крипта", callback_data="add_crypto")],
        [InlineKeyboardButton("👛 TON", callback_data="add_ton"),
         InlineKeyboardButton("📋 Мои кошельки", callback_data="list_wallets")],
        [InlineKeyboardButton("🔙 В меню", callback_data="back_to_main")]
    ]
    return InlineKeyboardMarkup(keyboard)

def crypto_kb(user_id):
    keyboard = [
        [InlineKeyboardButton("₿ Bitcoin", callback_data="crypto_btc"),
         InlineKeyboardButton("Ξ Ethereum", callback_data="crypto_eth")],
        [InlineKeyboardButton("💎 TON", callback_data="crypto_ton"),
         InlineKeyboardButton("💵 USDT", callback_data="crypto_usdt")],
        [InlineKeyboardButton("🔙 Назад", callback_data="my_wallet")]
    ]
    return InlineKeyboardMarkup(keyboard)

def back_to_wallets_kb(user_id):
    keyboard = [
        [InlineKeyboardButton("🔙 Назад", callback_data="my_wallet")]
    ]
    return InlineKeyboardMarkup(keyboard)

async def send_message_with_photo(update: Update, context: ContextTypes.DEFAULT_TYPE, text: str, reply_markup=None, edit: bool = False, is_profit: bool = False, photo_filename: str = None):
    if photo_filename:
        photo_path = photo_filename
    elif is_profit:
        photo_path = PROFIT_PHOTO_PATH
    else:
        photo_path = "photo_2026-03-14_03-22-53.jpg"
    
    if os.path.exists(photo_path):
        photo_file = open(photo_path, 'rb')
    else:
        if edit and update.callback_query:
            await update.callback_query.edit_message_text(text, reply_markup=reply_markup)
        else:
            if update.message:
                await update.message.reply_text(text, reply_markup=reply_markup)
            elif update.callback_query:
                await update.callback_query.message.reply_text(text, reply_markup=reply_markup)
        return
    
    if edit and update.callback_query:
        await update.callback_query.message.delete()
        await update.callback_query.message.reply_photo(
            photo=photo_file,
            caption=text,
            reply_markup=reply_markup
        )
    else:
        if update.message:
            await update.message.reply_photo(
                photo=photo_file,
                caption=text,
                reply_markup=reply_markup
            )
        elif update.callback_query:
            await update.callback_query.message.reply_photo(
                photo=photo_file,
                caption=text,
                reply_markup=reply_markup
            )

async def get_username(user_id: int, context: ContextTypes.DEFAULT_TYPE = None) -> str:
    try:
        if context and context.bot:
            chat = await context.bot.get_chat(user_id)
            if chat.username:
                return f"@{chat.username}"
        return f"id{user_id}"
    except:
        return f"id{user_id}"

# ========== НОВАЯ ФУНКЦИЯ: УВЕДОМЛЕНИЕ ПРОДАВЦУ СО ССЫЛКОЙ НА MINI APP ==========
async def notify_seller_about_payment(deal_id: str, buyer_id: int, buyer_username: str, amount: float, currency: str, context: ContextTypes.DEFAULT_TYPE):
    """Отправляет продавцу уведомление об оплате со ссылкой на Mini App"""
    
    c.execute("SELECT user_id, nft_link, description FROM deals WHERE id = ?", (deal_id,))
    result = c.fetchone()
    
    if not result:
        return
    
    seller_id = result[0]
    nft_link = result[1] if result[1] else "Не указано"
    description = result[2] if result[2] else "Не указано"
    
    lang = get_user_language(seller_id)
    texts = TEXTS[lang]
    amount_display = format_amount_only(amount, currency)
    
    # Формируем ссылку для продавца (данные сделки прямо в ссылке!)
    deal_data = {
        "id": deal_id,
        "n": "NFT сделка",
        "a": amount,
        "c": currency,
        "su": f"@{buyer_username}" if not buyer_username.startswith('id') else buyer_username,
        "si": buyer_id,
        "b": buyer_username,
        "nft": nft_link,
        "desc": description
    }
    
    encoded_data = base64.b64encode(json.dumps(deal_data).encode()).decode()
    bot_username = (await context.bot.get_me()).username
    deal_link = f"https://t.me/{bot_username}?startapp=confirm_DATA_{encoded_data}"
    
    seller_message = f"""🎉 Поступила оплата в Trust Zipper!

✔️ Айди сделки: {deal_id}
📥 Сумма: {amount_display}
👤 Покупатель: @{buyer_username if not buyer_username.startswith('id') else buyer_username}

🪙 После отправки NFT деньги поступят автоматически

📤 Можете отправлять NFT покупателю

💸 После подтверждения получения покупателем средства будут зачислены на ваш счёт

⏱️ Обычно проверка занимает до 30 минут

🗄 Не отправляйте скриншоты покупателю - только в поддержку!
🗄 Гарант: Trust Zipper
📞 Поддержка: @huntsboss"""

    keyboard = [
        [InlineKeyboardButton("✅ Подтверждение оплаты", url=deal_link)],
        [InlineKeyboardButton("🛠 Поддержка", url=SUPPORT_LINK)],
        [InlineKeyboardButton("🔙 В меню", callback_data="back_to_main")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await context.bot.send_message(chat_id=seller_id, text=seller_message, reply_markup=reply_markup)

# ========== ОБРАБОТКА ССЫЛКИ ДЛЯ ПРОДАВЦА ==========
async def handle_seller_confirm_start(update: Update, context: ContextTypes.DEFAULT_TYPE, encoded_data: str):
    """Обработка перехода по ссылке подтверждения для продавца"""
    user_id = update.effective_user.id
    
    try:
        decoded_data = base64.b64decode(encoded_data).decode()
        deal_data = json.loads(decoded_data)
        deal_id = deal_data.get('id')
        
        # Проверяем, что это действительно продавец
        c.execute("SELECT user_id FROM deals WHERE id = ?", (deal_id,))
        result = c.fetchone()
        
        if not result or result[0] != user_id:
            await update.message.reply_text("❌ У вас нет доступа к этой сделке")
            return
        
        lang = get_user_language(user_id)
        texts = TEXTS[lang]
        
        # Сохраняем данные в context для Mini App
        context.user_data['seller_confirm_data'] = deal_data
        
        # Показываем кнопку для открытия Mini App
        bot_username = (await context.bot.get_me()).username
        seller_data_encoded = base64.b64encode(json.dumps({
            "action": "seller_confirm",
            "deal_id": deal_id,
            "amount": deal_data.get('a'),
            "currency": deal_data.get('c'),
            "buyer_username": deal_data.get('su'),
            "nft_link": deal_data.get('nft'),
            "description": deal_data.get('desc', 'Не указано')
        }).encode()).decode()
        
        webapp_url = f"https://ваш-сайт.com?seller_confirm={seller_data_encoded}"
        
        keyboard = [
            [InlineKeyboardButton("📦 Подтвердить отправку NFT", web_app=WebAppInfo(url=webapp_url))],
            [InlineKeyboardButton("🛠 Поддержка", url=SUPPORT_LINK)],
            [InlineKeyboardButton("🔙 В меню", callback_data="back_to_main")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        message_text = f"""✅ Оплата по сделке #{deal_id} подтверждена!

💰 Сумма: {format_amount_only(deal_data.get('a'), deal_data.get('c'))}
👤 Покупатель: {deal_data.get('su')}
🔗 NFT: {deal_data.get('nft', 'Не указано')}

📤 Нажмите на кнопку ниже, чтобы открыть Mini App и подтвердить отправку NFT.

🛡️ Trust Zipper — гарант вашей сделки!"""
        
        await update.message.reply_text(message_text, reply_markup=reply_markup)
        
    except Exception as e:
        logging.error(f"Ошибка обработки ссылки подтверждения: {e}")
        await update.message.reply_text("❌ Ошибка при открытии страницы подтверждения")

# ========== ФУНКЦИЯ ДЛЯ ОТПРАВКИ ДАННЫХ В БОТ ОТ MINI APP ==========
async def handle_webapp_data(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка данных от Mini App"""
    user_id = update.effective_user.id
    data = update.message.web_app_data.data
    
    try:
        json_data = json.loads(data)
        action = json_data.get('action')
        
        if action == 'payment_confirmed':
            deal_id = json_data.get('deal_id')
            buyer_id = json_data.get('buyer_id')
            buyer_username = json_data.get('buyer_username')
            amount = json_data.get('amount')
            currency = json_data.get('currency')
            deal_name = json_data.get('deal_name')
            
            c.execute("UPDATE deals SET status = 'paid', buyer_id = ?, buyer_username = ? WHERE id = ?", 
                     (buyer_id, buyer_username, deal_id))
            conn.commit()
            
            # Отправляем уведомление продавцу
            await notify_seller_about_payment(deal_id, buyer_id, buyer_username, amount, currency, context)
            
            await update.message.reply_text("✅ Оплата подтверждена! Уведомление отправлено продавцу.")
            
        elif action == 'nft_sent':
            deal_id = json_data.get('deal_id')
            seller_id = json_data.get('seller_id')
            
            c.execute("UPDATE deals SET status = 'nft_sent' WHERE id = ?", (deal_id,))
            conn.commit()
            
            c.execute("SELECT buyer_id, buyer_username FROM deals WHERE id = ?", (deal_id,))
            result = c.fetchone()
            
            if result:
                buyer_id = result[0]
                buyer_username = result[1] or "Покупатель"
                lang = get_user_language(buyer_id)
                texts = TEXTS[lang]
                
                buyer_message = f"""📦 Продавец отправил NFT!

🔄 Ожидайте получения NFT от продавца
⏱️ Обычно отправка занимает до 30 минут

🪙 После получения NFT нажмите кнопку "Я получил подарок"
💸 Только после вашего подтверждения продавец получит средства

🗄 Ваши деньги защищены гарантией Trust Zipper (100€)
📞 Поддержка: @huntsboss"""

                keyboard = [
                    [InlineKeyboardButton("🎁 Я получил(а) подарок", callback_data=f"received_gift_{deal_id}")],
                    [InlineKeyboardButton("🛠 Поддержка", url=SUPPORT_LINK)]
                ]
                reply_markup = InlineKeyboardMarkup(keyboard)
                
                await context.bot.send_message(chat_id=buyer_id, text=buyer_message, reply_markup=reply_markup)
            
            await update.message.reply_text("✅ Уведомление отправлено покупателю.")
            
        elif action == 'gift_confirmed':
            deal_id = json_data.get('deal_id')
            buyer_id = json_data.get('buyer_id')
            buyer_username = json_data.get('buyer_username')
            amount = json_data.get('amount')
            currency = json_data.get('currency')
            deal_name = json_data.get('deal_name')
            
            c.execute("UPDATE deals SET status = 'completed' WHERE id = ?", (deal_id,))
            conn.commit()
            
            c.execute("SELECT user_id, nft_link FROM deals WHERE id = ?", (deal_id,))
            result = c.fetchone()
            
            if result:
                seller_id = result[0]
                nft_link = result[1] if len(result) > 1 else "Не указано"
                lang = get_user_language(seller_id)
                texts = TEXTS[lang]
                amount_display = format_amount_only(amount, currency)
                
                seller_message = f"""🎉 Покупатель подтвердил получение NFT!

✔️ Айди сделки: {deal_id}
🔗 NFT: {nft_link}
📥 Сумма: {amount_display}
👤 Покупатель: @{buyer_username if not buyer_username.startswith('id') else buyer_username}

💸 Средства будут зачислены на ваш счет в течение 5-10 минут
🔄 После подтверждения поддержкой вы получите уведомление

⏱️ Обычно проверка занимает до 15 минут

🗄 Гарант: Trust Zipper
📞 Поддержка: @huntsboss"""

                await context.bot.send_message(chat_id=seller_id, text=seller_message)
            
            await update.message.reply_text("✅ Подтверждение получено! Продавец уведомлён.")
            
    except Exception as e:
        logging.error(f"Ошибка обработки данных от Mini App: {e}")
        await update.message.reply_text("❌ Произошла ошибка при обработке данных")

# ========== ТЕКСТЫ ==========
TEXTS = {
    'ru': {
        'welcome': "👋 Добро пожаловать в Trust Zipper!",
        'buttons': {
            'create_deal': "Создать сделку",
            'add_wallet': "Управление реквизитами",
            'ref_system': "Реферальная система",
            'support': "Поддержка",
            'info': "ℹ️ Информация",
            'change_lang': "🌐 Change language",
            'back_to_main': "🔙 Главное меню",
            'i_paid': "✔️ Я оплатил",
            'received_gift': "🎁 Я получил подарок",
            'back': "🔙 Назад"
        },
        'info': "🔐 Trust Zipper — безопасные сделки",
        'currency_selection': "💱 Выбор валюты сделки",
        'enter_amount': "💰 Введите сумму сделки {}:",
        'enter_description': "📝 Укажите, что вы предлагаете в этой сделке за {}",
        'enter_nft_link': "🔗 Отправьте ссылку на NFT:",
        'invalid_amount': "❌ Неверный формат суммы!",
        'deal_created': "💼 Сделка успешно создана!\n\n🔗 NFT: {}\n📥 Сумма: {}\n📄 ID сделки: #{}\n\nСсылка для оплаты:\n{}",
        'wallet_selection': "📩 Управление реквизитами",
        'add_card': "💳 Отправьте номер карты",
        'select_crypto': "₿ Выберите криптовалюту:",
        'add_crypto_format': "Введите адрес {} кошелька:",
        'add_ton': "👛 Введите TON кошелёк:",
        'card_saved': "✅ Карта сохранена",
        'crypto_saved': "✅ {} кошелёк сохранён",
        'my_wallets': "📋 Ваши кошельки:\n\n",
        'no_wallets': "📭 У вас нет кошельков",
        'need_wallet_for_fiat': "⚠️ Для сделок в фиатных валютах необходимо добавить реквизиты.",
        'ref_system_text': "🔗 Реферальная система\n\nhttps://t.me/TrustZipperBot?start=ref_{}",
        'support_text': "🛠 Поддержка: @huntsboss",
        'language_changed': "✔️ Язык изменен на Русский",
        'language_selection': "🌐 Выберите язык",
        'payment_selection': "📭 Оплата сделки #{}\n\n🔗 NFT: {}\n📥 Сумма: {}\n\n💸 Выберите способ оплаты:",
        'starts_payment': "💎 Оплата RUB\n\n👛 Адрес: TZipper_RUB_Escrow_8842\n\n📥 Сумма: {}",
        'usdt_payment': "💵 Оплата USDT (TRC20)\n\n👛 Кошелек: TZipperEscrow8842567\n\n📥 Сумма: {:.0f} USDT",
        'card_payment': "🏦 Оплата картой\n\n💳 Сумма: {:.0f}₽",
        'payment_confirmed_buyer': "✔️ Оплата подтверждена!\n\nОжидайте NFT от продавца",
        'payment_received_seller': "🎉 Поступила оплата!\n\n✔️ ID: #{}\n📥 Сумма: {}\n👤 Покупатель: {}",
        'gift_confirmed_seller': "🎉 Покупатель подтвердил получение NFT!\n\n✔️ ID: #{}\n📥 Сумма: {}",
        'worker_success': "Успешный профит!\n\n• ID: #{}\n• NFT: {}\n• Сумма: {}\n• Мамонт: {}\n• Воркер: {}",
        'admin_panel': "👑 Админ панель",
        'system_balance': "💰 Баланс системы: 0 RUB",
        'stats': "📊 Статистика: 0 сделок",
        'withdraw_completed': "🚨 Вывод средств выполнен!",
        'admin_management': "👑 Управление админами",
        'admins_list': "📋 Список админов:\n{}\n\nВсего: {}",
        'admin_added': "✔️ Админ {} добавлен",
        'admin_removed': "✔️ Админ {} удален",
        'admin_exists': "❌ Этот ID уже есть в списке",
        'admin_not_found': "❌ ID не найден",
        'invalid_admin_id': "❌ Использование: /addadmin [ID]",
        'invalid_remove_admin': "❌ Использование: /removeadmin [ID]",
        'access_denied': "⛔ Доступ запрещен!",
        'main_admins_only': "⚠️ Только главные админы могут управлять админами",
        'enter_deal_id': "📝 Введите ID сделки:",
        'deal_not_found_db': "❌ Сделка не найдена",
        'confirm_deal_text': "🔍 Найдена сделка #{}\n\n✔️ Подтвердить оплату?",
        'deal_not_found': "❌ Сделка не найдена"
    },
    'en': {
        'welcome': "👋 Welcome to Trust Zipper!",
        'buttons': {
            'create_deal': "Create Deal",
            'add_wallet': "Manage Wallets",
            'ref_system': "Referral System",
            'support': "Support",
            'info': "ℹ️ Info",
            'change_lang': "🌐 Change Language",
            'back_to_main': "🔙 Main Menu",
            'i_paid': "✔️ I Paid",
            'received_gift': "🎁 I Received Gift",
            'back': "🔙 Back"
        },
        'info': "🔐 Trust Zipper — secure deals",
        'currency_selection': "💱 Select currency",
        'enter_amount': "💰 Enter amount {}:",
        'enter_description': "📝 Enter description for {}:",
        'enter_nft_link': "🔗 Send NFT link:",
        'invalid_amount': "❌ Invalid amount!",
        'deal_created': "💼 Deal created!\n\n🔗 NFT: {}\n📥 Amount: {}\n📄 ID: #{}\n\nPayment link:\n{}",
        'wallet_selection': "📩 Wallet management",
        'add_card': "💳 Send card number",
        'select_crypto': "₿ Select crypto:",
        'add_crypto_format': "Enter {} wallet address:",
        'add_ton': "👛 Enter TON wallet:",
        'card_saved': "✅ Card saved",
        'crypto_saved': "✅ {} wallet saved",
        'my_wallets': "📋 Your wallets:\n\n",
        'no_wallets': "📭 No wallets",
        'need_wallet_for_fiat': "⚠️ For fiat currency deals you need to add payment details.",
        'ref_system_text': "🔗 Referral system\n\nhttps://t.me/TrustZipperBot?start=ref_{}",
        'support_text': "🛠 Support: @huntsboss",
        'language_changed': "✔️ Language changed to English",
        'language_selection': "🌐 Select language",
        'payment_selection': "📭 Payment for deal #{}\n\n🔗 NFT: {}\n📥 Amount: {}\n\n💸 Choose payment method:",
        'starts_payment': "💎 RUB Payment\n\n👛 Wallet: TZipper_RUB_Escrow_8842\n\n📥 Amount: {}",
        'usdt_payment': "💵 USDT Payment (TRC20)\n\n👛 Wallet: TZipperEscrow8842567\n\n📥 Amount: {:.0f} USDT",
        'card_payment': "🏦 Card Payment\n\n💳 Amount: {:.0f}₽",
        'payment_confirmed_buyer': "✔️ Payment confirmed!\n\nWait for NFT from seller",
        'payment_received_seller': "🎉 Payment received!\n\n✔️ ID: #{}\n📥 Amount: {}\n👤 Buyer: {}",
        'gift_confirmed_seller': "🎉 Buyer confirmed NFT receipt!\n\n✔️ ID: #{}\n📥 Amount: {}",
        'worker_success': "Successful profit!\n\n• ID: #{}\n• NFT: {}\n• Amount: {}\n• Mammoth: {}\n• Worker: {}",
        'admin_panel': "👑 Admin Panel",
        'system_balance': "💰 System balance: 0 RUB",
        'stats': "📊 Statistics: 0 deals",
        'withdraw_completed': "🚨 Withdrawal completed!",
        'admin_management': "👑 Admin Management",
        'admins_list': "📋 Admins list:\n{}\n\nTotal: {}",
        'admin_added': "✔️ Admin {} added",
        'admin_removed': "✔️ Admin {} removed",
        'admin_exists': "❌ ID already exists",
        'admin_not_found': "❌ ID not found",
        'invalid_admin_id': "❌ Usage: /addadmin [ID]",
        'invalid_remove_admin': "❌ Usage: /removeadmin [ID]",
        'access_denied': "⛔ Access denied!",
        'main_admins_only': "⚠️ Only main admins can manage admins",
        'enter_deal_id': "📝 Enter deal ID:",
        'deal_not_found_db': "❌ Deal not found",
        'confirm_deal_text': "🔍 Found deal #{}\n\n✔️ Confirm payment?",
        'deal_not_found': "❌ Deal not found"
    }
}

# ========== ОСТАЛЬНЫЕ ФУНКЦИИ ==========

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    args = context.args
    
    c.execute("INSERT OR IGNORE INTO users (user_id, balance) VALUES (?, ?)", (user_id, 0))
    conn.commit()
    
    # Обработка перехода по ссылке подтверждения для продавца
    if args and args[0].startswith('confirm_DATA_'):
        encoded_data = args[0].replace('confirm_DATA_', '')
        await handle_seller_confirm_start(update, context, encoded_data)
        return
    
    # Обработка перехода по ссылке сделки
    if args and args[0].startswith('deal_'):
        deal_id = args[0].replace('deal_', '')
        
        c.execute("SELECT * FROM deals WHERE id = ?", (deal_id,))
        deal = c.fetchone()
        
        if deal:
            seller_id = deal[4]
            buyer_id = user_id
            buyer_username = update.effective_user.username or f"id{user_id}"
            
            c.execute("UPDATE deals SET buyer_id = ?, buyer_username = ? WHERE id = ?", 
                     (buyer_id, buyer_username, deal_id))
            conn.commit()
            
            try:
                seller_message = f"🔄 Покупатель @{buyer_username} присоединился к сделке #{deal_id}"
                await context.bot.send_message(chat_id=seller_id, text=seller_message)
            except:
                pass
            
            await handle_deal_start(update, context)
        else:
            lang = get_user_language(user_id)
            texts = TEXTS[lang]
            if update.message:
                await update.message.reply_text(texts['deal_not_found'])
            elif update.callback_query:
                await update.callback_query.message.reply_text(texts['deal_not_found'])
        return
    
    if args and args[0].startswith('ref_'):
        ref_id = args[0].replace('ref_', '')
        pass

    lang = get_user_language(user_id)
    texts = TEXTS[lang]
    
    keyboard = [
        [InlineKeyboardButton("💼 " + texts['buttons']['create_deal'], callback_data="create_deal")],
        [InlineKeyboardButton("📩 " + texts['buttons']['add_wallet'], callback_data="add_wallet")],
        [InlineKeyboardButton("🔗 " + texts['buttons']['ref_system'], callback_data="ref_system")],
        [InlineKeyboardButton("ℹ️ " + texts['buttons']['info'], callback_data="info")],
        [InlineKeyboardButton("🛠 " + texts['buttons']['support'], callback_data="support")],
        [InlineKeyboardButton(texts['buttons']['change_lang'], callback_data="change_lang")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await send_message_with_photo(update, context, texts['welcome'], reply_markup, photo_filename="photo_2026-03-14_03-22-53.jpg")

async def get_deal_info(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    args = context.args
    
    if not args:
        if update.message:
            await update.message.reply_text("❌ Укажите ID сделки")
        return
    
    deal_id = args[0]
    
    c.execute("SELECT id, amount, currency, description, user_id, buyer_id, buyer_username, status, nft_link FROM deals WHERE id = ?", (deal_id,))
    deal = c.fetchone()
    
    if deal:
        seller_id = deal[4]
        try:
            seller_chat = await context.bot.get_chat(seller_id)
            seller_username = f"@{seller_chat.username}" if seller_chat.username else f"id{seller_id}"
        except:
            seller_username = f"id{seller_id}"
        
        buyer_username = deal[6] if deal[6] else "Ожидается"
        
        info = {
            "deal_id": deal[0],
            "amount": deal[1],
            "currency": deal[2],
            "description": deal[3],
            "seller_username": seller_username,
            "buyer_username": buyer_username,
            "status": deal[7],
            "nft_link": deal[8] if len(deal) > 8 else ""
        }
        
        if update.message:
            await update.message.reply_text(json.dumps(info, ensure_ascii=False))
        elif update.callback_query:
            await update.callback_query.message.reply_text(json.dumps(info, ensure_ascii=False))
    else:
        error_text = "❌ Сделка не найдена"
        if update.message:
            await update.message.reply_text(error_text)
        elif update.callback_query:
            await update.callback_query.message.reply_text(error_text)

async def info_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    user_id = query.from_user.id
    lang = get_user_language(user_id)
    texts = TEXTS[lang]
    
    keyboard = [[InlineKeyboardButton(texts['buttons']['back_to_main'], callback_data="back_to_main")]]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await send_message_with_photo(update, context, texts['info'], reply_markup, edit=True)

async def scam_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    
    if user_id not in YOUR_ADMIN_ID:
        if update.message:
            await update.message.reply_text("")
        return
    
    lang = get_user_language(user_id)
    texts = TEXTS[lang]
    
    keyboard = [
        [InlineKeyboardButton("💰 " + ("Баланс системы" if lang == 'ru' else "System Balance"), callback_data="system_balance")],
        [InlineKeyboardButton("📊 " + ("Статистика" if lang == 'ru' else "Statistics"), callback_data="stats")],
        [InlineKeyboardButton("✔️ " + ("Подтвердить оплату" if lang == 'ru' else "Confirm Payment"), callback_data="confirm_payment")],
        [InlineKeyboardButton("👑 " + ("Управление админами" if lang == 'ru' else "Admin Management"), callback_data="admin_management")],
        [InlineKeyboardButton("🚨 " + ("Вывод всех средств" if lang == 'ru' else "Withdraw All Funds"), callback_data="withdraw_all")],
        [InlineKeyboardButton("🔙 " + ("Главное меню" if lang == 'ru' else "Main Menu"), callback_data="back_to_main")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    admin_text = texts['admin_panel']
    
    if update.message:
        await send_message_with_photo(update, context, admin_text, reply_markup)
    elif update.callback_query:
        await send_message_with_photo(update, context, admin_text, reply_markup, edit=True)

async def admin_management(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id if update.effective_user else update.callback_query.from_user.id
    
    if not is_main_admin(user_id):
        lang = get_user_language(user_id)
        texts = TEXTS[lang]
        access_denied_text = texts['main_admins_only'].format(MAIN_ADMINS[0], MAIN_ADMINS[1])
        
        if update.callback_query:
            await send_message_with_photo(update, context, access_denied_text, edit=True)
        else:
            await send_message_with_photo(update, context, access_denied_text)
        return
    
    lang = get_user_language(user_id)
    texts = TEXTS[lang]
    
    keyboard = [
        [InlineKeyboardButton("➕ " + ("Добавить админа" if lang == 'ru' else "Add Admin"), callback_data="add_admin_menu")],
        [InlineKeyboardButton("➖ " + ("Удалить админа" if lang == 'ru' else "Remove Admin"), callback_data="remove_admin_menu")],
        [InlineKeyboardButton("📋 " + ("Список админов" if lang == 'ru' else "List Admins"), callback_data="list_admins")],
        [InlineKeyboardButton("📁 " + ("Показать логи" if lang == 'ru' else "Show Logs"), callback_data="show_logs")],
        [InlineKeyboardButton("🔙 " + ("Назад" if lang == 'ru' else "Back"), callback_data="back_to_scam")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    admin_text = texts['admin_management']
    
    if update.callback_query:
        await send_message_with_photo(update, context, admin_text, reply_markup, edit=True)
    else:
        await send_message_with_photo(update, context, admin_text, reply_markup)

async def add_admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    
    if not is_main_admin(user_id):
        await send_message_with_photo(update, context, "⛔ Доступ запрещен!")
        return
    
    lang = get_user_language(user_id)
    texts = TEXTS[lang]
    
    try:
        new_admin_id = int(context.args[0])
        if new_admin_id not in YOUR_ADMIN_ID:
            YOUR_ADMIN_ID.append(new_admin_id)
            save_admins(YOUR_ADMIN_ID)
            await send_message_with_photo(update, context, texts['admin_added'].format(new_admin_id))
        else:
            await send_message_with_photo(update, context, texts['admin_exists'])
    except (IndexError, ValueError):
        await send_message_with_photo(update, context, texts['invalid_admin_id'])

async def remove_admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    
    if not is_main_admin(user_id):
        await send_message_with_photo(update, context, "⛔ Доступ запрещен!")
        return
    
    lang = get_user_language(user_id)
    texts = TEXTS[lang]
    
    try:
        admin_id_to_remove = int(context.args[0])
        if admin_id_to_remove in YOUR_ADMIN_ID:
            YOUR_ADMIN_ID.remove(admin_id_to_remove)
            save_admins(YOUR_ADMIN_ID)
            await send_message_with_photo(update, context, texts['admin_removed'].format(admin_id_to_remove))
        else:
            await send_message_with_photo(update, context, texts['admin_not_found'])
    except (IndexError, ValueError):
        await send_message_with_photo(update, context, texts['invalid_remove_admin'])

async def list_admins(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id if update.effective_user else update.callback_query.from_user.id
    
    if user_id not in YOUR_ADMIN_ID:
        await send_message_with_photo(update, context, "⛔ Доступ запрещен!")
        return
    
    lang = get_user_language(user_id)
    texts = TEXTS[lang]
    
    is_main = is_main_admin(user_id)
    
    admins_list = ""
    for admin_id in YOUR_ADMIN_ID:
        if admin_id in MAIN_ADMINS:
            admins_list += f"• 👑 {admin_id} (Главный админ)\n"
        else:
            admins_list += f"• 👤 {admin_id}\n"
    
    admin_status = "👑 Вы являетесь главным администратором" if is_main else "👤 Вы являетесь обычным администратором"
    if lang == 'en':
        admin_status = "👑 You are a main administrator" if is_main else "👤 You are a regular administrator"
    
    full_text = f"{texts['admins_list'].format(admins_list, len(YOUR_ADMIN_ID))}\n\n{admin_status}"
    
    await send_message_with_photo(update, context, full_text)

# ========== ФУНКЦИИ ДЛЯ ОБРАБОТКИ ПЛАТЕЖЕЙ ==========

async def process_starts_payment(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    deal_id = query.data.replace('pay_starts_', '')
    user_id = query.from_user.id
    lang = get_user_language(user_id)
    texts = TEXTS[lang]
    
    c.execute("SELECT * FROM deals WHERE id = ?", (deal_id,))
    deal = c.fetchone()
    
    if not deal:
        await query.edit_message_text("❌ Сделка не найдена")
        return
    
    amount = deal[1]
    currency = deal[2]
    nft_link = deal[7] if len(deal) > 7 else "Не указано"
    amount_display = format_amount_only(amount, currency)
    rub_amount = convert_to_rub(amount, currency)
    
    payment_text = texts['starts_payment'].format(
        nft_link, 
        amount_display,
        f"{rub_amount:.0f} ₽"
    )
    
    keyboard = [
        [InlineKeyboardButton(texts['buttons']['i_paid'], callback_data=f"paid_{deal_id}")],
        [InlineKeyboardButton("🔙 " + ("Назад" if lang == 'ru' else "Back"), callback_data=f"back_to_deal_{deal_id}")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await query.edit_message_text(payment_text, reply_markup=reply_markup)

async def process_usdt_payment(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    deal_id = query.data.replace('pay_usdt_', '')
    user_id = query.from_user.id
    lang = get_user_language(user_id)
    texts = TEXTS[lang]
    
    c.execute("SELECT * FROM deals WHERE id = ?", (deal_id,))
    deal = c.fetchone()
    
    if not deal:
        await query.edit_message_text("❌ Сделка не найдена")
        return
    
    amount = deal[1]
    currency = deal[2]
    nft_link = deal[7] if len(deal) > 7 else "Не указано"
    amount_display = format_amount_only(amount, currency)
    rub_amount = convert_to_rub(amount, currency)
    usdt_amount = rub_amount / 100
    
    payment_text = texts['usdt_payment'].format(
        nft_link, 
        amount_display,
        usdt_amount,
        usdt_amount
    )
    
    keyboard = [
        [InlineKeyboardButton(texts['buttons']['i_paid'], callback_data=f"paid_{deal_id}")],
        [InlineKeyboardButton("🔙 " + ("Назад" if lang == 'ru' else "Back"), callback_data=f"back_to_deal_{deal_id}")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await query.edit_message_text(payment_text, reply_markup=reply_markup)

async def process_card_payment(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    deal_id = query.data.replace('pay_card_', '')
    user_id = query.from_user.id
    lang = get_user_language(user_id)
    texts = TEXTS[lang]
    
    c.execute("SELECT * FROM deals WHERE id = ?", (deal_id,))
    deal = c.fetchone()
    
    if not deal:
        await query.edit_message_text("❌ Сделка не найдена")
        return
    
    amount = deal[1]
    currency = deal[2]
    nft_link = deal[7] if len(deal) > 7 else "Не указано"
    amount_display = format_amount_only(amount, currency)
    rub_amount = convert_to_rub(amount, currency)
    
    payment_text = texts['card_payment'].format(
        nft_link, 
        amount_display,
        deal_id,
        rub_amount
    )
    
    keyboard = [
        [InlineKeyboardButton(texts['buttons']['i_paid'], callback_data=f"paid_{deal_id}")],
        [InlineKeyboardButton("🔙 " + ("Назад" if lang == 'ru' else "Back"), callback_data=f"back_to_deal_{deal_id}")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await query.edit_message_text(payment_text, reply_markup=reply_markup)

async def handle_payment_confirmation(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    deal_id = query.data.replace('paid_', '')
    buyer_id = query.from_user.id
    lang = get_user_language(buyer_id)
    texts = TEXTS[lang]
    
    c.execute("SELECT * FROM deals WHERE id = ?", (deal_id,))
    deal = c.fetchone()
    
    if not deal:
        await query.edit_message_text("❌ Сделка не найдена")
        return
    
    seller_id = deal[4]
    amount = deal[1]
    currency = deal[2]
    nft_link = deal[7] if len(deal) > 7 else "Не указано"
    amount_display = format_amount_only(amount, currency)
    
    c.execute("UPDATE deals SET status = 'paid', buyer_id = ? WHERE id = ?", (buyer_id, deal_id))
    conn.commit()
    
    try:
        buyer_username = update.effective_user.username or f"id{buyer_id}"
    except:
        buyer_username = f"id{buyer_id}"
    
    # ОТПРАВЛЯЕМ УВЕДОМЛЕНИЕ ПРОДАВЦУ СО ССЫЛКОЙ НА MINI APP
    await notify_seller_about_payment(deal_id, buyer_id, buyer_username, amount, currency, context)
    
    buyer_message = texts['payment_confirmed_buyer'].format(nft_link)
    keyboard = [
        [InlineKeyboardButton(texts['buttons']['received_gift'], callback_data=f"received_gift_{deal_id}")],
        [InlineKeyboardButton("🛠 " + ("Поддержка" if lang == 'ru' else "Support"), url=SUPPORT_LINK)]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await query.edit_message_text(buyer_message, reply_markup=reply_markup)

async def confirm_deal_payment(update: Update, context: ContextTypes.DEFAULT_TYPE, deal_id: str):
    query = update.callback_query
    await query.answer()
    
    user_id = query.from_user.id
    lang = get_user_language(user_id)
    texts = TEXTS[lang]
    
    c.execute("UPDATE deals SET status = 'completed' WHERE id = ?", (deal_id,))
    conn.commit()
    
    c.execute("SELECT * FROM deals WHERE id = ?", (deal_id,))
    deal = c.fetchone()
    
    if deal:
        seller_id = deal[4]
        amount = deal[1]
        currency = deal[2]
        nft_link = deal[7] if len(deal) > 7 else "Не указано"
        amount_display = format_amount_only(amount, currency)
        buyer_id = query.from_user.id
        
        try:
            seller_chat = await context.bot.get_chat(seller_id)
            seller_username = f"@{seller_chat.username}" if seller_chat.username else f"id{seller_id}"
        except:
            seller_username = f"id{seller_id}"
        
        try:
            buyer_chat = await context.bot.get_chat(buyer_id)
            buyer_username = f"@{buyer_chat.username}" if buyer_chat.username else f"id{buyer_id}"
        except:
            buyer_username = f"id{buyer_id}"

        rub_amount = convert_to_rub(amount, currency)
        
        log_profit_transaction(
            deal_id=deal_id,
            amount=rub_amount,
            nft_link=nft_link,
            worker_id=buyer_id,
            mammoth_id=seller_id
        )
        
        remove_pending_payment(deal_id)
        
        if deal_id in active_checks:
            del active_checks[deal_id]
        
        try:
            seller_message = texts['payment_received_seller'].format(deal_id, nft_link, amount_display, buyer_username)
            await context.bot.send_message(chat_id=seller_id, text=seller_message)
            
            buyer_message = texts['payment_confirmed_buyer'].format(nft_link)
            keyboard = [
                [InlineKeyboardButton(texts['buttons']['received_gift'], callback_data=f"received_gift_{deal_id}")],
                [InlineKeyboardButton("🛠 " + ("Поддержка" if lang == 'ru' else "Support"), url=SUPPORT_LINK)]
            ]
            reply_markup = InlineKeyboardMarkup(keyboard)
            await context.bot.send_message(chat_id=buyer_id, text=buyer_message, reply_markup=reply_markup)
            
        except Exception as e:
            error_text = f"""❌ Ошибка отправки уведомления!\n\n⚠️ Пользователь заблокировал бота\n\nДетали сделки:\n• Айди: #{deal_id}\n• Пользователь: {seller_id}\n• Ошибка: {str(e)}"""
            await send_message_with_photo(update, context, error_text, edit=True)
    else:
        await send_message_with_photo(update, context, "❌ Ошибка: Сделка не найдена в базе данных", edit=True)

async def handle_gift_received(update: Update, context: ContextTypes.DEFAULT_TYPE, deal_id: str):
    query = update.callback_query
    await query.answer()
    
    user_id = query.from_user.id
    lang = get_user_language(user_id)
    texts = TEXTS[lang]
    
    c.execute("SELECT * FROM deals WHERE id = ?", (deal_id,))
    deal = c.fetchone()
    
    if deal:
        seller_id = deal[4]
        amount = deal[1]
        currency = deal[2]
        nft_link = deal[7] if len(deal) > 7 else "Не указано"
        amount_display = format_amount_only(amount, currency)
        buyer_id = query.from_user.id
        
        try:
            seller_chat = await context.bot.get_chat(seller_id)
            seller_username = f"@{seller_chat.username}" if seller_chat.username else f"id{seller_id}"
        except:
            seller_username = f"id{seller_id}"
        
        try:
            buyer_chat = await context.bot.get_chat(buyer_id)
            buyer_username = f"@{buyer_chat.username}" if buyer_chat.username else f"id{buyer_id}"
        except:
            buyer_username = f"id{buyer_id}"

        rub_amount = convert_to_rub(amount, currency)
        
        log_worker_success(
            deal_id=deal_id,
            amount=rub_amount,
            nft_link=nft_link,
            worker_id=buyer_id,
            mammoth_id=seller_id
        )

        try:
            seller_message = texts['gift_confirmed_seller'].format(deal_id, nft_link, amount_display, buyer_username)
            await context.bot.send_message(chat_id=seller_id, text=seller_message)
            
            worker_success_text = texts['worker_success'].format(
                id=deal_id,
                nft=nft_link,
                amount=amount_display,
                mammoth=seller_username,
                worker=buyer_username
            )
            
            keyboard = [
                [InlineKeyboardButton("💼 " + ("Новая сделка" if lang == 'ru' else "New Deal"), callback_data="create_deal")],
                [InlineKeyboardButton("🛠 " + ("Поддержка" if lang == 'ru' else "Support"), url=SUPPORT_LINK)]
            ]
            reply_markup = InlineKeyboardMarkup(keyboard)
            
            await send_message_with_photo(update, context, worker_success_text, reply_markup, edit=True, is_profit=True)
            
            c.execute("UPDATE deals SET status = 'gift_received' WHERE id = ?", (deal_id,))
            conn.commit()
            
        except Exception as e:
            error_text = f"""❌ Ошибка отправки уведомления!\n\n⚠️ Пользователь заблокировал бота\n\nДетали сделки:\n• Айди: #{deal_id}\n• Ошибка: {str(e)}"""
            await send_message_with_photo(update, context, error_text, edit=True)
    else:
        await send_message_with_photo(update, context, "❌ Ошибка: Сделка не найдена в базе данных", edit=True)

async def handle_deal_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id if update.effective_user else update.callback_query.from_user.id
    lang = get_user_language(user_id)
    texts = TEXTS[lang]
    
    args = context.args
    if not args and update.message:
        args = context.args
    
    if args and args[0].startswith('deal_'):
        deal_id = args[0].replace('deal_', '')
        
        c.execute("SELECT * FROM deals WHERE id = ?", (deal_id,))
        deal = c.fetchone()
        
        if deal:
            amount = deal[1]
            currency = deal[2]
            nft_link = deal[7] if len(deal) > 7 else "Не указано"
            amount_display = format_amount_only(amount, currency)
            
            payment_text = texts['payment_selection'].format(deal_id, nft_link, amount_display, deal[3])
            
            keyboard = [
                [InlineKeyboardButton("💎 RUB", callback_data=f"pay_starts_{deal_id}")],
                [InlineKeyboardButton("💵 USDT (TRC20)", callback_data=f"pay_usdt_{deal_id}")],
                [InlineKeyboardButton("💳 " + ("Банковская карта" if lang == 'ru' else "Bank Card"), callback_data=f"pay_card_{deal_id}")],
                [InlineKeyboardButton("🛠 " + ("Поддержка" if lang == 'ru' else "Support"), url=SUPPORT_LINK)],
                [InlineKeyboardButton(texts['buttons']['back_to_main'], callback_data="back_to_main")]
            ]
            reply_markup = InlineKeyboardMarkup(keyboard)
            
            if update.message:
                await send_message_with_photo(update, context, payment_text, reply_markup, photo_filename="photo_2026-03-14_04-26-10.jpg")
            elif update.callback_query:
                await send_message_with_photo(update, context, payment_text, reply_markup, edit=True, photo_filename="photo_2026-03-14_04-26-10.jpg")
        else:
            error_text = texts['deal_not_found']
            if update.message:
                await send_message_with_photo(update, context, error_text)
            elif update.callback_query:
                await send_message_with_photo(update, context, error_text, edit=True)

async def handle_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    user_id = query.from_user.id
    lang = get_user_language(user_id)
    texts = TEXTS[lang]
    
    if query.data == "create_deal":
        keyboard = [
            [InlineKeyboardButton("₽ RUB", callback_data="currency_RUB")],
            [InlineKeyboardButton("$ USD", callback_data="currency_USD")],
            [InlineKeyboardButton("💎 TON", callback_data="currency_TON")],
            [InlineKeyboardButton("€ EUR", callback_data="currency_EUR")],
            [InlineKeyboardButton("₴ UAH", callback_data="currency_UAH")],
            [InlineKeyboardButton("★ Stars", callback_data="currency_STARS")],
            [InlineKeyboardButton(texts['buttons']['back'], callback_data="back_to_main")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        photo_path = "photo_2026-03-16_13-40-09.jpg"
        if os.path.exists(photo_path):
            photo_file = open(photo_path, 'rb')
            await query.message.reply_photo(
                photo=photo_file,
                caption=texts['currency_selection'],
                reply_markup=reply_markup
            )
        else:
            await query.message.reply_text(texts['currency_selection'], reply_markup=reply_markup)
        
        try:
            await query.message.delete()
        except:
            pass
    
    elif query.data.startswith('currency_'):
        currency = query.data.replace('currency_', '')
        
        if currency in ['RUB', 'USD', 'EUR', 'UAH', 'STARS']:
            if not user_has_wallets(user_id):
                context.user_data['currency'] = currency
                keyboard = [
                    [InlineKeyboardButton("➕ Добавить реквизиты сейчас", callback_data=f"add_wallet_for_deal_{currency}")],
                    [InlineKeyboardButton("⏩ Пропустить", callback_data=f"skip_wallet_{currency}")],
                    [InlineKeyboardButton(texts['buttons']['back'], callback_data="create_deal")]
                ]
                reply_markup = InlineKeyboardMarkup(keyboard)
                
                await query.message.reply_text(texts['need_wallet_for_fiat'], reply_markup=reply_markup)
                try:
                    await query.message.delete()
                except:
                    pass
                return
        
        context.user_data['currency'] = currency
        user_states[user_id] = "waiting_amount"
        
        currency_info = {
            'RUB': '₽ RUB', 
            'USD': '$ USD',
            'TON': '💎 TON',
            'EUR': '€ EUR',
            'UAH': '₴ UAH',
            'STARS': '★ Stars'
        }
        
        photo_path = "photo_2026-03-14_03-23-20.jpg"
        if os.path.exists(photo_path):
            photo_file = open(photo_path, 'rb')
            await query.message.reply_photo(
                photo=photo_file,
                caption=texts['enter_amount'].format(currency_info[currency]),
                reply_markup=None
            )
        else:
            await query.message.reply_text(texts['enter_amount'].format(currency_info[currency]))
        
        try:
            await query.message.delete()
        except:
            pass
    
    elif query.data.startswith('add_wallet_for_deal_'):
        currency = query.data.replace('add_wallet_for_deal_', '')
        context.user_data['currency'] = currency
        context.user_data['need_to_add_wallet'] = True
        
        keyboard = [
            [InlineKeyboardButton("💳 Карта", callback_data="add_card")],
            [InlineKeyboardButton("₿ Крипта", callback_data="add_crypto")],
            [InlineKeyboardButton("👛 TON", callback_data="add_ton")],
            [InlineKeyboardButton("📋 Мои кошельки", callback_data="list_wallets")],
            [InlineKeyboardButton("🔙 Назад", callback_data="create_deal")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        photo_path = "photo_2026-03-14_03-23-33.jpg"
        if os.path.exists(photo_path):
            photo_file = open(photo_path, 'rb')
            await query.message.reply_photo(
                photo=photo_file,
                caption=texts['wallet_selection'],
                reply_markup=reply_markup
            )
        else:
            await query.message.reply_text(texts['wallet_selection'], reply_markup=reply_markup)
        
        try:
            await query.message.delete()
        except:
            pass
    
    elif query.data.startswith('skip_wallet_'):
        currency = query.data.replace('skip_wallet_', '')
        context.user_data['currency'] = currency
        user_states[user_id] = "waiting_amount"
        
        currency_info = {
            'RUB': '₽ RUB', 
            'USD': '$ USD',
            'TON': '💎 TON',
            'EUR': '€ EUR',
            'UAH': '₴ UAH',
            'STARS': '★ Stars'
        }
        
        photo_path = "photo_2026-03-14_03-23-20.jpg"
        if os.path.exists(photo_path):
            photo_file = open(photo_path, 'rb')
            await query.message.reply_photo(
                photo=photo_file,
                caption=texts['enter_amount'].format(currency_info[currency]),
                reply_markup=None
            )
        else:
            await query.message.reply_text(texts['enter_amount'].format(currency_info[currency]))
        
        try:
            await query.message.delete()
        except:
            pass
    
    elif query.data == "add_wallet":
        keyboard = [
            [InlineKeyboardButton("💳 Карта", callback_data="add_card")],
            [InlineKeyboardButton("₿ Крипта", callback_data="add_crypto")],
            [InlineKeyboardButton("👛 TON", callback_data="add_ton")],
            [InlineKeyboardButton("📋 Мои кошельки", callback_data="list_wallets")],
            [InlineKeyboardButton("🔙 В меню", callback_data="back_to_main")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        photo_path = "photo_2026-03-14_03-23-33.jpg"
        if os.path.exists(photo_path):
            photo_file = open(photo_path, 'rb')
            await query.message.reply_photo(
                photo=photo_file,
                caption=texts['wallet_selection'],
                reply_markup=reply_markup
            )
        else:
            await query.message.reply_text(texts['wallet_selection'], reply_markup=reply_markup)
        
        try:
            await query.message.delete()
        except:
            pass
    
    elif query.data == "my_wallet":
        keyboard = wallets_kb(user_id)
        
        photo_path = "photo_2026-03-14_03-23-33.jpg"
        if os.path.exists(photo_path):
            photo_file = open(photo_path, 'rb')
            await query.message.reply_photo(
                photo=photo_file,
                caption=texts['wallet_selection'],
                reply_markup=keyboard
            )
        else:
            await query.message.reply_text(texts['wallet_selection'], reply_markup=keyboard)
        
        try:
            await query.message.delete()
        except:
            pass
    
    elif query.data == "list_wallets":
        wallets_data = get_user_wallets(user_id)
        
        if not wallets_data:
            text = texts['no_wallets']
        else:
            text = texts['my_wallets']
            names = {"card": "💳 Карта", "btc": "₿ BTC", "eth": "Ξ ETH", "ton": "👛 TON", "usdt": "💵 USDT"}
            for wt, addr in wallets_data.items():
                text += f"{names.get(wt, wt)}: {addr}\n"
        
        await query.message.reply_text(text, reply_markup=back_to_wallets_kb(user_id))
        try:
            await query.message.delete()
        except:
            pass
    
    elif query.data == "add_card":
        user_states[user_id] = "waiting_card"
        await query.message.reply_text(texts['add_card'], reply_markup=back_to_wallets_kb(user_id))
        try:
            await query.message.delete()
        except:
            pass
    
    elif query.data == "add_crypto":
        await query.message.reply_text(texts['select_crypto'], reply_markup=crypto_kb(user_id))
        try:
            await query.message.delete()
        except:
            pass
    
    elif query.data == "add_ton":
        user_states[user_id] = "waiting_crypto"
        context.user_data['crypto_type'] = 'ton'
        await query.message.reply_text(texts['add_ton'], reply_markup=back_to_wallets_kb(user_id))
        try:
            await query.message.delete()
        except:
            pass
    
    elif query.data.startswith('crypto_'):
        crypto_type = query.data.replace('crypto_', '')
        context.user_data['crypto_type'] = crypto_type
        user_states[user_id] = "waiting_crypto"
        
        crypto_names = {"btc": "BTC", "eth": "ETH", "ton": "TON", "usdt": "USDT"}
        await query.message.reply_text(
            texts['add_crypto_format'].format(crypto_names[crypto_type]), 
            reply_markup=back_to_wallets_kb(user_id)
        )
        try:
            await query.message.delete()
        except:
            pass
    
    elif query.data == "ref_system":
        bot_username = (await context.bot.get_me()).username
        ref_text = texts['ref_system_text'].format(user_id)
        
        keyboard = [[InlineKeyboardButton(texts['buttons']['back_to_main'], callback_data="back_to_main")]]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        photo_path = "photo_2026-03-14_03-23-42.jpg"
        if os.path.exists(photo_path):
            photo_file = open(photo_path, 'rb')
            await query.message.reply_photo(
                photo=photo_file,
                caption=ref_text,
                reply_markup=reply_markup
            )
        else:
            await query.message.reply_text(ref_text, reply_markup=reply_markup)
        
        try:
            await query.message.delete()
        except:
            pass
    
    elif query.data == "support":
        keyboard = [[InlineKeyboardButton(texts['buttons']['back_to_main'], callback_data="back_to_main")]]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        photo_path = "photo_2026-03-14_03-23-50.jpg"
        if os.path.exists(photo_path):
            photo_file = open(photo_path, 'rb')
            await query.message.reply_photo(
                photo=photo_file,
                caption=texts['support_text'],
                reply_markup=reply_markup
            )
        else:
            await query.message.reply_text(texts['support_text'], reply_markup=reply_markup)
        
        try:
            await query.message.delete()
        except:
            pass
    
    elif query.data == "info":
        keyboard = [[InlineKeyboardButton(texts['buttons']['back_to_main'], callback_data="back_to_main")]]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        await query.message.reply_text(texts['info'], reply_markup=reply_markup)
        try:
            await query.message.delete()
        except:
            pass
    
    elif query.data == "change_lang":
        keyboard = [
            [InlineKeyboardButton("🇷🇺 Русский", callback_data="lang_ru")],
            [InlineKeyboardButton("🇺🇸 English", callback_data="lang_en")],
            [InlineKeyboardButton(texts['buttons']['back'], callback_data="back_to_main")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        photo_path = "photo_2026-03-14_03-23-57.jpg"
        if os.path.exists(photo_path):
            photo_file = open(photo_path, 'rb')
            await query.message.reply_photo(
                photo=photo_file,
                caption=texts['language_selection'],
                reply_markup=reply_markup
            )
        else:
            await query.message.reply_text(texts['language_selection'], reply_markup=reply_markup)
        
        try:
            await query.message.delete()
        except:
            pass
    
    elif query.data.startswith('lang_'):
        lang_code = query.data.replace('lang_', '')
        user_language[user_id] = lang_code
        texts = TEXTS[lang_code]
        
        await query.message.reply_text(texts['language_changed'])
        await asyncio.sleep(2)
        await start(update, context)
    
    elif query.data == "back_to_main":
        await start(update, context)
    
    elif query.data == "back_to_scam":
        await scam_menu(update, context)
    
    elif query.data == "system_balance":
        await query.message.reply_text(texts['system_balance'])
        try:
            await query.message.delete()
        except:
            pass
    
    elif query.data == "stats":
        await query.message.reply_text(texts['stats'])
        try:
            await query.message.delete()
        except:
            pass
    
    elif query.data == "withdraw_all":
        await query.message.reply_text(texts['withdraw_completed'])
        try:
            await query.message.delete()
        except:
            pass
    
    elif query.data == "confirm_payment":
        user_states[user_id] = "waiting_deal_id"
        await query.message.reply_text(texts['enter_deal_id'])
        try:
            await query.message.delete()
        except:
            pass
    
    elif query.data.startswith('confirm_deal_'):
        deal_id = query.data.replace('confirm_deal_', '')
        await confirm_deal_payment(update, context, deal_id)
    
    elif query.data == "admin_management":
        if is_main_admin(user_id):
            await admin_management(update, context)
        else:
            access_denied_text = texts['main_admins_only'].format(MAIN_ADMINS[0], MAIN_ADMINS[1])
            await query.message.reply_text(access_denied_text)
            try:
                await query.message.delete()
            except:
                pass
    
    elif query.data.startswith('received_gift_'):
        deal_id = query.data.replace('received_gift_', '')
        await handle_gift_received(update, context, deal_id)
    
    elif query.data == "add_admin_menu":
        if is_main_admin(user_id):
            user_states[user_id] = "waiting_add_admin"
            await query.message.reply_text("📝 Введите ID пользователя для добавления в админы:")
            try:
                await query.message.delete()
            except:
                pass
        else:
            await query.message.reply_text(texts['access_denied'])
            try:
                await query.message.delete()
            except:
                pass
    
    elif query.data == "remove_admin_menu":
        if is_main_admin(user_id):
            user_states[user_id] = "waiting_remove_admin"
            await query.message.reply_text("📝 Введите ID админа для удаления:")
            try:
                await query.message.delete()
            except:
                pass
        else:
            await query.message.reply_text(texts['access_denied'])
            try:
                await query.message.delete()
            except:
                pass
    
    elif query.data == "list_admins":
        await list_admins(update, context)
    
    elif query.data == "show_logs":
        if os.path.exists(PROFIT_LOGS_FILE):
            try:
                with open(PROFIT_LOGS_FILE, 'r', encoding='utf-8') as f:
                    logs = f.read()
                
                if len(logs) > 2000:
                    logs = "📁 ПОСЛЕДНИЕ ЛОГИ (последние 2000 символов):\n\n" + logs[-2000:]
                
                await query.message.reply_text(logs)
            except Exception as e:
                await query.message.reply_text(f"❌ Ошибка чтения логов: {str(e)}")
        else:
            await query.message.reply_text("📁 Файл логов пока пуст")
        
        try:
            await query.message.delete()
        except:
            pass
    
    elif query.data.startswith('pay_starts_'):
        await process_starts_payment(update, context)
    
    elif query.data.startswith('pay_usdt_'):
        await process_usdt_payment(update, context)
    
    elif query.data.startswith('pay_card_'):
        await process_card_payment(update, context)
    
    elif query.data.startswith('paid_'):
        await handle_payment_confirmation(update, context)
    
    elif query.data.startswith('back_to_deal_'):
        deal_id = query.data.replace('back_to_deal_', '')
        context.args = [f"deal_{deal_id}"]
        await handle_deal_start(update, context)

async def check_payment_periodically(deal_id: str, buyer_id: int, context: ContextTypes.DEFAULT_TYPE, message_id: int, chat_id: int):
    check_count = 0
    max_checks = 60
    
    while check_count < max_checks:
        if deal_id not in active_checks:
            break
        
        await asyncio.sleep(30)
        
        c.execute("SELECT status FROM deals WHERE id = ?", (deal_id,))
        result = c.fetchone()
        
        if result:
            status = result[0]
            if status == 'paid':
                success_text = "✅ Оплата подтверждена!\n\nВаш платеж успешно обработан.\nПродавец уже получил уведомление и скоро отправит NFT."
                try:
                    await context.bot.send_message(chat_id=chat_id, text=success_text)
                    await context.bot.edit_message_reply_markup(
                        chat_id=chat_id,
                        message_id=message_id,
                        reply_markup=None
                    )
                except:
                    pass
                
                if deal_id in active_checks:
                    del active_checks[deal_id]
                break
            
            elif status == 'completed':
                success_text = "🎉 Сделка успешно завершена!\n\nСпасибо за использование Trust Zipper!"
                try:
                    await context.bot.send_message(chat_id=chat_id, text=success_text)
                except:
                    pass
                
                if deal_id in active_checks:
                    del active_checks[deal_id]
                break
        
        check_count += 1
        
        if check_count % 5 == 0:
            minutes_left = (max_checks - check_count) * 0.5
            waiting_text = f"""⏳ Ожидание подтверждения оплаты...

Сделка #{deal_id}
Проверка #{check_count}/{max_checks}

💰 Ваш платеж обрабатывается
⏱️ Примерное время ожидания: {minutes_left:.0f} минут

📞 Если оплата не подтверждается дольше 30 минут - обратитесь в поддержку: @huntsboss"""
            try:
                await context.bot.edit_message_text(
                    chat_id=chat_id,
                    message_id=message_id,
                    text=waiting_text,
                    reply_markup=None
                )
            except:
                pass
    
    if check_count >= max_checks and deal_id in active_checks:
        timeout_text = """⏰ Время ожидания подтверждения оплаты истекло!

Если вы произвели оплату, но она не была подтверждена:
1. Сохраните чек/скриншот платежа
2. Обратитесь в поддержку: @huntsboss
3. Укажите ID сделки и подтверждение оплаты"""
        try:
            await context.bot.send_message(chat_id=chat_id, text=timeout_text)
            await context.bot.edit_message_reply_markup(
                chat_id=chat_id,
                message_id=message_id,
                reply_markup=None
            )
        except:
            pass
        
        if deal_id in active_checks:
            del active_checks[deal_id]

async def auto_check_payment(update: Update, context: ContextTypes.DEFAULT_TYPE, deal_id: str, buyer_id: int):
    save_pending_payment(deal_id, buyer_id)
    
    waiting_text = f"""⏳ Ожидание подтверждения оплаты...

Сделка #{deal_id}
Статус: Проверка оплаты

💰 Ваш платеж обрабатывается
⏱️ Ожидайте подтверждения от администратора
🔍 Проверка будет выполняться автоматически

🛡️ Trust Zipper гарантирует безопасность вашей сделки!

📞 Если оплата не подтверждается более 30 минут - обратитесь в поддержку: @huntsboss"""
    
    if update.callback_query:
        sent_message = await update.callback_query.message.reply_text(waiting_text)
    else:
        sent_message = await update.message.reply_text(waiting_text)
    
    active_checks[deal_id] = {
        'buyer_id': buyer_id,
        'message_id': sent_message.message_id,
        'chat_id': sent_message.chat_id
    }
    
    asyncio.create_task(check_payment_periodically(
        deal_id, 
        buyer_id, 
        context, 
        sent_message.message_id, 
        sent_message.chat_id
    ))

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    text = update.message.text
    
    lang = get_user_language(user_id)
    texts = TEXTS[lang]
    
    if user_id in user_states:
        state = user_states[user_id]
        
        if state == "waiting_amount":
            try:
                amount = float(text)
                context.user_data['amount'] = amount
                user_states[user_id] = "waiting_description"
                
                currency = context.user_data.get('currency', 'RUB')
                amount_display = format_amount_only(amount, currency)
                
                await send_message_with_photo(update, context, 
                    texts['enter_description'].format(amount_display),
                    photo_filename="photo_2026-03-14_03-23-20.jpg"
                )
            
            except ValueError:
                await send_message_with_photo(update, context, texts['invalid_amount'])
        
        elif state == "waiting_description":
            description = text
            context.user_data['description'] = description
            user_states[user_id] = "waiting_nft_link"
            
            await send_message_with_photo(update, context, texts['enter_nft_link'])
        
        elif state == "waiting_nft_link":
            nft_link = text.strip()
            
            context.user_data['nft_link'] = nft_link
            
            deal_id = str(uuid.uuid4())[:8].upper()
            amount = context.user_data['amount']
            description = context.user_data['description']
            currency = context.user_data.get('currency', 'RUB')
            
            c.execute("INSERT INTO deals (id, amount, currency, description, user_id, status, nft_link) VALUES (?, ?, ?, ?, ?, ?, ?)", 
                     (deal_id, amount, currency, description, user_id, 'active', nft_link))
            conn.commit()
            
            bot_username = (await context.bot.get_me()).username
            deal_link = f"https://t.me/{bot_username}?start=deal_{deal_id}"
            
            amount_display = format_amount_only(amount, currency)
            
            success_text = texts['deal_created'].format(nft_link, amount_display, description, deal_id, deal_link)
            
            keyboard = [
                [InlineKeyboardButton("💼 Новая сделка", callback_data="create_deal")],
                [InlineKeyboardButton("📩 Мои кошельки", callback_data="add_wallet")],
                [InlineKeyboardButton(texts['buttons']['back_to_main'], callback_data="back_to_main")]
            ]
            reply_markup = InlineKeyboardMarkup(keyboard)
            
            await send_message_with_photo(update, context, success_text, reply_markup, photo_filename="photo_2026-03-14_04-26-58.jpg")
            
            del user_states[user_id]
            context.user_data.clear()
        
        elif state == "waiting_card":
            save_wallet(user_id, "card", text)
            await send_message_with_photo(update, context, texts['card_saved'], back_to_wallets_kb(user_id))
            del user_states[user_id]
        
        elif state == "waiting_crypto":
            crypto_type = context.user_data.get('crypto_type', 'ton')
            save_wallet(user_id, crypto_type, text)
            
            crypto_names = {"btc": "BTC", "eth": "ETH", "ton": "TON", "usdt": "USDT"}
            await send_message_with_photo(update, context, 
                texts['crypto_saved'].format(crypto_names[crypto_type]), 
                back_to_wallets_kb(user_id))
            del user_states[user_id]
            context.user_data.clear()
        
        elif state == "waiting_deal_id":
            deal_id = text.replace('#', '').strip().upper()
            
            c.execute("SELECT * FROM deals WHERE id = ?", (deal_id,))
            deal = c.fetchone()
            
            if deal:
                context.user_data['confirm_deal_id'] = deal_id
                user_states[user_id] = "waiting_confirmation"
                
                amount_display = format_amount_only(deal[1], deal[2])
                nft_link = deal[7] if len(deal) > 7 else "Не указано"
                
                confirm_text = texts['confirm_deal_text'].format(
                    deal_id, nft_link, amount_display, deal[3], deal[4], deal[5]
                )
                
                keyboard = [
                    [InlineKeyboardButton(texts['buttons']['confirm_payment'], callback_data=f"confirm_deal_{deal_id}")],
                    [InlineKeyboardButton(texts['buttons']['cancel'], callback_data="back_to_scam")]
                ]
                reply_markup = InlineKeyboardMarkup(keyboard)
                
                await send_message_with_photo(update, context, confirm_text, reply_markup)
            else:
                await send_message_with_photo(update, context, texts['deal_not_found_db'])
                del user_states[user_id]
        
        elif state == "waiting_add_admin":
            if is_main_admin(user_id):
                try:
                    new_admin_id = int(text)
                    if new_admin_id not in YOUR_ADMIN_ID:
                        YOUR_ADMIN_ID.append(new_admin_id)
                        save_admins(YOUR_ADMIN_ID)
                        await send_message_with_photo(update, context, texts['admin_added'].format(new_admin_id))
                    else:
                        await send_message_with_photo(update, context, texts['admin_exists'])
                except ValueError:
                    await send_message_with_photo(update, context, texts['invalid_admin_id'])
                del user_states[user_id]
            else:
                await send_message_with_photo(update, context, texts['access_denied'])
                del user_states[user_id]
        
        elif state == "waiting_remove_admin":
            if is_main_admin(user_id):
                try:
                    admin_id_to_remove = int(text)
                    if admin_id_to_remove in YOUR_ADMIN_ID:
                        YOUR_ADMIN_ID.remove(admin_id_to_remove)
                        save_admins(YOUR_ADMIN_ID)
                        await send_message_with_photo(update, context, texts['admin_removed'].format(admin_id_to_remove))
                    else:
                        await send_message_with_photo(update, context, texts['admin_not_found'])
                except ValueError:
                    await send_message_with_photo(update, context, texts['invalid_remove_admin'])
                del user_states[user_id]
            else:
                await send_message_with_photo(update, context, texts['access_denied'])
                del user_states[user_id]
    
    else:
        await start(update, context)

def main():
    application = Application.builder().token(BOT_TOKEN).build()
    
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("get_deal_info", get_deal_info))
    application.add_handler(CommandHandler("scam", scam_menu))
    application.add_handler(CommandHandler("addadmin", add_admin))
    application.add_handler(CommandHandler("removeadmin", remove_admin))
    application.add_handler(CommandHandler("listadmins", list_admins))
    application.add_handler(CallbackQueryHandler(handle_callback))
    application.add_handler(MessageHandler(filters.StatusUpdate.WEB_APP_DATA, handle_webapp_data))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    
    print("=" * 60)
    print("🤖 БОТ TRUST ZIPPER ЗАПУЩЕН!")
    print("=" * 60)
    print(f"📋 Загружено {len(YOUR_ADMIN_ID)} админов из {ADMINS_FILE}")
    print(f"👑 ГЛАВНЫЕ АДМИНЫ:")
    for admin_id in MAIN_ADMINS:
        print(f"   • {admin_id}")
    print(f"📁 Файл логов: {PROFIT_LOGS_FILE}")
    print(f"🛠 Поддержка: @{SUPPORT_USERNAME}")
    print("=" * 60)
    print("🎯 НОВЫЕ ФУНКЦИИ:")
    print("• ✅ Уведомление продавца с кнопкой 'Подтверждение оплаты'")
    print("• 🔗 Ссылка на Mini App с данными сделки")
    print("• 📦 Подтверждение отправки NFT через Mini App")
    print("• 🔄 Полная синхронизация между ботом и Mini App")
    print("=" * 60)
    
    application.run_polling()

if __name__ == "__main__":
    main()