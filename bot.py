import logging
import json
import re
import uuid
import os
import asyncio
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, InputMediaPhoto
from telegram.constants import ParseMode
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, MessageHandler, filters, ContextTypes
from telegram.error import TelegramError
from config import BOT_NAME, BOT_TOKEN, ADMIN_ID, BOT_USERNAME

# Configure logging
logging.basicConfig(format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO)
logger = logging.getLogger(__name__)

# Error handler
async def error_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    logger.error(f"Update {update} caused error {context.error}", exc_info=context.error)
    error_message = "Произошла ошибка. Попробуйте еще раз или обратитесь в поддержку."
    if update and update.message:
        await update.message.reply_text(error_message)

# Escape special characters for HTML
def escape_html(text, is_deal_id=False, is_username=False):
    if not isinstance(text, str):
        text = str(text)
    if is_deal_id:
        text = text.replace('#', '&#35;')
    elif is_username:
        if not text.startswith('@'):
            text = '@' + text
        text = text.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;').replace("'", '&#39;')
    else:
        text = text.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;').replace("'", '&#39;')
    return text

# Check image file validity
def check_image_file(file_path):
    try:
        if not os.path.exists(file_path):
            logger.error(f"Image file {file_path} not found")
            return False
        if os.path.getsize(file_path) == 0:
            logger.error(f"Image file {file_path} is empty")
            return False
        return True
    except Exception as e:
        logger.error(f"Error checking image file {file_path}: {e}")
        return False

# Load JSON file with error handling
def load_json_file(filename, default_data):
    try:
        if not os.path.exists(filename):
            with open(filename, "w") as f:
                json.dump(default_data, f)
            return default_data
        with open(filename, "r") as f:
            content = f.read().strip()
            return json.loads(content) if content else default_data
    except (FileNotFoundError, json.JSONDecodeError) as e:
        logger.error(f"Error loading {filename}: {e}")
        with open(filename, "w") as f:
            json.dump(default_data, f)
        return default_data

# Save JSON file with error handling
def save_json_file(filename, data):
    try:
        with open(filename, "w") as f:
            json.dump(data, f, indent=4)
    except Exception as e:
        logger.error(f"Error saving {filename}: {e}")

# Load specific data files
def load_wallets():
    return load_json_file("wallets.json", {})

def load_deals():
    deals = load_json_file("deals.json", {})
    for user_id, user_deals in deals.items():
        for deal in user_deals:
            deal["description"] = ''.join(c for c in deal.get("description", "Описание отсутствует") if c.isprintable() or c in '\n\t') or "Описание отсутствует"
            deal["seller_username"] = ''.join(c for c in deal.get("seller_username", "@Unknown") if c.isprintable()) or "@Unknown"
            deal["amount"] = ''.join(c for c in str(deal.get("amount", "0")) if c.isprintable()) or "0"
    return deals

def load_admins():
    return load_json_file("admins.json", {str(ADMIN_ID): {"username": "@Unknown"}})

def load_user_stats():
    return load_json_file("user_stats.json", {})

def load_user_languages():
    return load_json_file("user_languages.json", {})

# Save specific data files
def save_wallets(wallets):
    save_json_file("wallets.json", wallets)

def save_deals(deals):
    save_json_file("deals.json", deals)

def save_admins(admins):
    save_json_file("admins.json", admins)

def save_user_stats(stats):
    save_json_file("user_stats.json", stats)

def save_user_languages(languages):
    save_json_file("user_languages.json", languages)

# Texts for different languages
texts = {
    'ru': {
        'welcome': "<b>Добро пожаловать в ELF OTC – надежный P2P-гарант\n💼 Покупайте и продавайте всё, что угодно – безопасно!</b>\nОт Telegram-подарков и NFT до токенов и фиата – сделки проходят легко и без риска.\n🔹 Удобное управление кошельками\n🔹 Реферальная система\n📖 Как пользоваться?\nОзнакомьтесь с инструкцией — <a href='https://t.me/otc_instructions'>ссылка</a>\nВыберите нужный раздел ниже:",
        'wallet_button': "🪙 Добавить/изменить кошелек",
        'deal_button': "📄 Создать сделку",
        'referral_button': "🧷 Реферальная ссылка",
        'language_button': "🌐 Change Language",
        'support_button': "📞 Поддержка",
        'wallet_caption': "Выберите способ оплаты:",
        'ton_wallet_button': "💼 Добавить/изменить TON-кошелек",
        'card_button': "💳 Добавить/изменить карту",
        'back_to_menu_button': "🔙 Вернуться в меню",
        'ton_wallet_current': "💼 Ваш текущий TON-кошелек: {current}\n\nПожалуйста, отправьте новый адрес вашего кошелька.",
        'card_current': "💳 Ваш текущий номер карты: {current}\n\nПожалуйста, отправьте новый номер вашей карты.",
        'deal_caption': "💰 Выберите метод получения оплаты:",
        'deal_ton_button': "💎 TON",
        'deal_card_button': "💳 Карта(РФ)",
        'deal_stars_button': "⭐ Звезды",
        'no_wallet': "❌ Пожалуйста, сначала добавьте {wallet_type} в разделе 'Добавить/изменить кошелек'.",
        'deal_amount_caption': "💼 Создание сделки\n\nВведите сумму в формате: 100.5",
        'deal_description_caption': "📝 Укажите, что вы предлагаете в этой сделке:\n\nПример: 10 Кепок и Пепочка",
        'deal_created': "✅ Сделка успешно создана!\n\n💰 Сумма: {amount} {currency}\n\n📜 Описание: {description}\n\n🔗 Ссылка для покупателя: {link}",
        'ton_wallet_updated': "🔗 TON обновлен: {wallet}",
        'card_updated': "🔗 Карта обновлена: {card}",
        'invalid_wallet': "Неверный адрес кошелька. Пожалуйста, укажите действительный адрес TON.",
        'invalid_card': "Неверный номер карты. Пожалуйста, укажите действительный номер карты.",
        'invalid_amount': "❌ Неверный формат. Введите число для суммы.",
        'deal_info': "<b>💳 Информация о сделке #{deal_id}</b>\n\n👤 Вы покупатель в сделке.\n\n📌 Продавец: {seller_username}\n\n• Успешные сделки: {successful_deals}\n\n• Вы покупаете: {description}\n\n💳 {payment_text}: {payment_details}\n\n💰 Сумма к оплате: {amount} {currency}\n\n📝 Комментарий к платежу (мемо): {deal_id}\n\n⚠️ Убедитесь в правильности данных перед оплатой. Комментарий (мемо) обязателен!\n\nПосле оплаты дождитесь подтверждения администратора.",
        'pay_balance_button': "💸 Оплатить с баланса",
        'deal_not_found': "Сделка не найдена. Проверьте ссылку или обратитесь в поддержку.",
        'buyer_joined': "👤 Пользователь {buyer_username} присоединился к сделке #{deal_id}\n\n• Успешные сделки: {buyer_successful_deals}\n\n⚠️ Проверьте, что это тот же пользователь, с которым вы вели диалог ранее!",
        'admin_panel': "Админ панель By {admin_username}",
        'manage_admins_button': "Выдать админку",
        'broadcast_button': "Рассылка",
        'fake_deals_button': "Накрутить сделки",
        'fake_balance_button': "Накрутить баланс",
        'access_denied': "Доступ запрещен. Эта функция только для администраторов.",
        'admins_list': "Список администраторов:\n{admin_list}",
        'add_admin_button': "Добавить админа",
        'remove_admin_button': "Удалить админа",
        'admin_menu_button': "Вернуться в админ меню",
        'add_admin_caption': "Отправьте ID пользователя для назначения администратором.",
        'remove_admin_caption': "Выберите администратора для удаления:",
        'no_extra_admins': "Нет дополнительных администраторов для удаления.",
        'admin_deleted': "Администратор удален.",
        'admin_delete_error': "Ошибка: администратор не найден или это главный администратор.",
        'broadcast_caption': "Введите текст для рассылки:",
        'broadcast_confirm': "Текст рассылки:\n{text}\n\nВсе верно?",
        'send_button': "Отправить",
        'broadcast_sent': "Рассылка успешно отправлена.",
        'fake_deals_user_id': "Отправьте ID пользователя для накрутки сделок.",
        'fake_deals_amount': "Введите количество сделок для накрутки:",
        'fake_deals_success': "Накрутка сделок прошла успешно.",
        'invalid_deals_amount': "Неверный формат. Введите целое число для количества сделок.",
        'fake_balance_user_id': "Отправьте ID пользователя для накрутки баланса.",
        'select_currency_caption': "Выберите валюту для накрутки баланса:",
        'currency_ton_button': "TON",
        'currency_xtr_button': "XTR",
        'currency_rub_button': "RUB",
        'fake_balance_amount': "Введите сумму для накрутки баланса в {currency}:",
        'fake_balance_confirm': "Подтвердите накрутку:\nПользователь ID: {user_id}\nВалюта: {currency}\nСумма: {amount}",
        'confirm_button': "Подтвердить",
        'fake_balance_success': "Накрутка прошла успешно",
        'invalid_balance_amount': "Неверный формат. Введите число для суммы (например, 100.5).",
        'add_admin_success': "Пользователь {username} добавлен в администраторы.",
        'add_admin_exists': "Этот пользователь уже является администратором.",
        'add_admin_main': "Этот пользователь уже является главным администратором.",
        'add_admin_error': "Ошибка: пользователь не найден.",
        'invalid_user_id': "Неверный формат ID. Пожалуйста, отправьте числовой ID пользователя.",
        'payment_confirmed_buyer': "✅ Оплата подтверждена для сделки #{deal_id}\n\nПосле оплаты дождитесь подтверждения администратора.",
        'payment_confirmed_seller': "✅ Оплата подтверждена для сделки #{deal_id}\n\n📜 Описание: {description}\n\n👤 Отправьте подарок администратору — {admin_username}\n\n⚠️ Отправляйте подарок только администратору. Обязательно записывайте момент передачи на видео.",
        'confirm_send_button': "📤 Я отправил подарок",
        'gift_sent_seller': "✅ Вы подтвердили отправку подарка для сделки #{deal_id}\n\nПосле оплаты дождитесь подтверждения администратора.",
        'gift_sent_buyer': "🎁 Продавец {seller_username} подтвердил отправку подарка для сделки #{deal_id}\n\nПосле оплаты дождитесь подтверждения администратора.",
        'confirm_receive_button': "📤 Я получил подарок",
        'contact_support_button': "📞 Связаться с поддержкой",
        'deal_completed': "✅ Сделка #{deal_id} завершена.\n\nСпасибо за использование нашего сервиса.",
        'referral_caption': "🧷 Ваша реферальная ссылка: {link}\n\nПриглашайте друзей и получайте бонусы за их сделки!",
        'language_caption': "🌍 Choose your language:\n---------------------------\n🌍 Выберите язык:",
        'english_button': "English",
        'russian_button': "Русский",
        'broadcast_with_photo': "Рассылка с фото?",
        'yes_button': "Да",
        'no_button': "Нет",
        'choose_photo': "Выберите фото:",
        'standard_photo_button': "Стандартное",
        'custom_photo_button': "Свое",
        'send_custom_photo': "Отправьте фото с текстом для рассылки:",
        'broadcast_confirm_with_photo': "Рассылка с фото и текстом:\n{text}\n\nВсе верно?"
    },
    'en': {
        'welcome': "<b>Welcome to ELF OTC – reliable P2P guarantor\n💼 Buy and sell anything – safely!</b>\nFrom Telegram gifts and NFTs to tokens and fiat – deals go smoothly and without risk.\n🔹 Convenient wallet management\n🔹 Referral system\n📖 How to use?\nCheck the instructions — <a href='https://t.me/otc_instructions'>link</a>\nChoose the section below:",
        'wallet_button': "🪙 Add/change wallet",
        'deal_button': "📄 Create deal",
        'referral_button': "🧷 Referral link",
        'language_button': "🌐 Change Language",
        'support_button': "📞 Support",
        'wallet_caption': "Choose payment method:",
        'ton_wallet_button': "💼 Add/change TON wallet",
        'card_button': "💳 Add/change card",
        'back_to_menu_button': "🔙 Back to menu",
        'ton_wallet_current': "💼 Your current TON wallet: {current}\n\nPlease send your new wallet address.",
        'card_current': "💳 Your current card number: {current}\n\nPlease send your new card number.",
        'deal_caption': "💰 Choose payment receipt method:",
        'deal_ton_button': "💎 TON",
        'deal_card_button': "💳 Card (RF)",
        'deal_stars_button': "⭐ Stars",
        'no_wallet': "❌ Please first add {wallet_type} in the 'Add/change wallet' section.",
        'deal_amount_caption': "💼 Creating a deal\n\nEnter the amount in format: 100.5",
        'deal_description_caption': "📝 Specify what you are offering in this deal:\n\nExample: 10 Caps and Pepochka",
        'deal_created': "✅ Deal successfully created!\n\n💰 Amount: {amount} {currency}\n\n📜 Description: {description}\n\n🔗 Link for buyer: {link}",
        'ton_wallet_updated': "🔗 TON updated: {wallet}",
        'card_updated': "🔗 Card updated: {card}",
        'invalid_wallet': "Invalid wallet address. Please provide a valid TON address.",
        'invalid_card': "Invalid card number. Please provide a valid card number.",
        'invalid_amount': "❌ Invalid format. Enter a number for the amount.",
        'deal_info': "<b>💳 Deal information #{deal_id}</b>\n\n👤 You are the buyer in the deal.\n\n📌 Seller: {seller_username}\n\n• Successful deals: {successful_deals}\n\n• You are buying: {description}\n\n💳 {payment_text}: {payment_details}\n\n💰 Amount to pay: {amount} {currency}\n\n📝 Payment comment (memo): {deal_id}\n\n⚠️ Make sure the data is correct before paying. Comment (memo) is mandatory!\n\nAfter payment, wait for administrator confirmation.",
        'pay_balance_button': "💸 Pay from balance",
        'deal_not_found': "Deal not found. Check the link or contact support.",
        'buyer_joined': "👤 User {buyer_username} joined the deal #{deal_id}\n\n• Successful deals: {buyer_successful_deals}\n\n⚠️ Check that this is the same user you were in dialogue with earlier!",
        'admin_panel': "Admin panel By {admin_username}",
        'manage_admins_button': "Grant admin rights",
        'broadcast_button': "Broadcast",
        'fake_deals_button': "Boost deals",
        'fake_balance_button': "Boost balance",
        'access_denied': "Access denied. This function is only for administrators.",
        'admins_list': "List of administrators:\n{admin_list}",
        'add_admin_button': "Add admin",
        'remove_admin_button': "Remove admin",
        'admin_menu_button': "Back to admin menu",
        'add_admin_caption': "Send user ID to appoint as administrator.",
        'remove_admin_caption': "Select administrator to remove:",
        'no_extra_admins': "No additional administrators to remove.",
        'admin_deleted': "Administrator removed.",
        'admin_delete_error': "Error: administrator not found or this is the main administrator.",
        'broadcast_caption': "Enter text for broadcast:",
        'broadcast_confirm': "Broadcast text:\n{text}\n\nIs everything correct?",
        'send_button': "Send",
        'broadcast_sent': "Broadcast successfully sent.",
        'fake_deals_user_id': "Send user ID for boosting deals.",
        'fake_deals_amount': "Enter the number of deals to boost:",
        'fake_deals_success': "Deals boost successful.",
        'invalid_deals_amount': "Invalid format. Enter an integer for the number of deals.",
        'fake_balance_user_id': "Send user ID for boosting balance.",
        'select_currency_caption': "Select currency for balance boost:",
        'currency_ton_button': "TON",
        'currency_xtr_button': "XTR",
        'currency_rub_button': "RUB",
        'fake_balance_amount': "Enter amount to boost balance in {currency}:",
        'fake_balance_confirm': "Confirm boost:\nUser ID: {user_id}\nCurrency: {currency}\nAmount: {amount}",
        'confirm_button': "Confirm",
        'fake_balance_success': "Boost successful",
        'invalid_balance_amount': "Invalid format. Enter a number for the amount (e.g., 100.5).",
        'add_admin_success': "User {username} added as administrator.",
        'add_admin_exists': "This user is already an administrator.",
        'add_admin_main': "This user is already the main administrator.",
        'add_admin_error': "Error: user not found.",
        'invalid_user_id': "Invalid ID format. Please send a numeric user ID.",
        'payment_confirmed_buyer': "✅ Payment confirmed for deal #{deal_id}\n\nAfter payment, wait for administrator confirmation.",
        'payment_confirmed_seller': "✅ Payment confirmed for deal #{deal_id}\n\n📜 Description: {description}\n\n👤 Send the gift to the administrator — {admin_username}\n\n⚠️ Send the gift only to the administrator. Be sure to record the transfer moment on video.",
        'confirm_send_button': "📤 I sent the gift",
        'gift_sent_seller': "✅ You confirmed sending the gift for deal #{deal_id}\n\nAfter payment, wait for administrator confirmation.",
        'gift_sent_buyer': "🎁 Seller {seller_username} confirmed sending the gift for deal #{deal_id}\n\nAfter payment, wait for administrator confirmation.",
        'confirm_receive_button': "📤 I received the gift",
        'contact_support_button': "📞 Contact support",
        'deal_completed': "✅ Deal #{deal_id} completed.\n\nThank you for using our service.",
        'referral_caption': "🧷 Your referral link: {link}\n\nInvite friends and get bonuses for their deals!",
        'language_caption': "🌍 Choose your language:\n---------------------------\n🌍 Выберите язык:",
        'english_button': "English",
        'russian_button': "Русский",
        'broadcast_with_photo': "Broadcast with photo?",
        'yes_button': "Yes",
        'no_button': "No",
        'choose_photo': "Choose photo:",
        'standard_photo_button': "Standard",
        'custom_photo_button': "Custom",
        'send_custom_photo': "Send photo with text for broadcast:",
        'broadcast_confirm_with_photo': "Broadcast with photo and text:\n{text}\n\nIs everything correct?"
    }
}

# Get text based on language
def get_text(lang, key, **kwargs):
    text = texts.get(lang, texts['ru']).get(key, "")
    return text.format(**kwargs)

# Command handler for /start
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = str(update.effective_user.id)
    user_languages = load_user_languages()
    lang = user_languages.get(user_id, 'ru')
    args = context.args
    image_path = "10.jpg"
    if args:
        deal_id = args[0]
        deals = load_deals()
        deal_found = False
        for user_id_deal, user_deals in deals.items():
            for deal in user_deals:
                if deal["deal_id"] == deal_id:
                    deal_found = True
                    wallets = load_wallets()
                    user_stats = load_user_stats()
                    wallet_key = "ton_wallet" if deal["currency"] in ["TON", "XTR"] else "card"
                    payment_details = escape_html(wallets.get(user_id_deal, {}).get(wallet_key, "-"))
                    payment_text = {
                        "TON": get_text(lang, 'payment_text_ton') if 'payment_text_ton' in texts[lang] else "TON-wallet",
                        "RUB": get_text(lang, 'payment_text_rub') if 'payment_text_rub' in texts[lang] else "Card for payment (RF)",
                        "XTR": get_text(lang, 'payment_text_xtr') if 'payment_text_xtr' in texts[lang] else "Account for stars"
                    }[deal["currency"]]
                    buyer_id = str(update.effective_user.id)
                    deal["buyer_id"] = buyer_id
                    deal["seller_chat_id"] = user_id_deal
                    save_deals(deals)
                    successful_deals = user_stats.get(user_id_deal, {}).get("successful_deals", 0)
                    message = get_text(lang, 'deal_info', deal_id=escape_html(deal_id, is_deal_id=True), seller_username=escape_html(deal['seller_username'], is_username=True), successful_deals=successful_deals, description=escape_html(deal['description']), payment_text=payment_text, payment_details=payment_details, amount=escape_html(deal['amount']), currency=escape_html(deal['currency']))
                    keyboard = [
                        [InlineKeyboardButton(get_text(lang, 'pay_balance_button'), callback_data=f"pay_balance_{deal_id}")],
                        [InlineKeyboardButton(get_text(lang, 'back_to_menu_button'), callback_data="back_to_menu")]
                    ]
                    reply_markup = InlineKeyboardMarkup(keyboard)
                    if check_image_file(image_path):
                        try:
                            with open(image_path, "rb") as photo:
                                await update.message.reply_photo(
                                    photo=photo,
                                    caption=message,
                                    reply_markup=reply_markup,
                                    parse_mode=ParseMode.HTML
                                )
                        except TelegramError as e:
                            logger.error(f"Error sending photo to buyer: {e}")
                            await update.message.reply_text(message, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
                    else:
                        await update.message.reply_text(message, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
                    buyer_username = escape_html(update.effective_user.username or "Unknown", is_username=True)
                    buyer_successful_deals = user_stats.get(buyer_id, {}).get("successful_deals", 0)
                    seller_lang = user_languages.get(user_id_deal, 'ru')
                    seller_message = get_text(seller_lang, 'buyer_joined', buyer_username=buyer_username, deal_id=deal_id, buyer_successful_deals=buyer_successful_deals)
                    seller_keyboard = [[InlineKeyboardButton(get_text(seller_lang, 'back_to_menu_button'), callback_data="back_to_menu")]]
                    seller_reply_markup = InlineKeyboardMarkup(seller_keyboard)
                    if check_image_file(image_path):
                        try:
                            with open(image_path, "rb") as photo:
                                await context.bot.send_photo(
                                    chat_id=deal["seller_chat_id"],
                                    photo=photo,
                                    caption=seller_message,
                                    reply_markup=seller_reply_markup,
                                    parse_mode=ParseMode.HTML
                                )
                        except TelegramError as e:
                            logger.error(f"Error sending message to seller {deal['seller_chat_id']}: {e}")
                            await context.bot.send_message(
                                chat_id=deal["seller_chat_id"],
                                text=seller_message,
                                reply_markup=seller_reply_markup,
                                parse_mode=ParseMode.HTML
                            )
                    else:
                        await context.bot.send_message(
                            chat_id=deal["seller_chat_id"],
                            text=seller_message,
                            reply_markup=seller_reply_markup,
                            parse_mode=ParseMode.HTML
                        )
                    return
        if not deal_found:
            await update.message.reply_text(get_text(lang, 'deal_not_found'))
            return

    welcome_message = get_text(lang, 'welcome')
    keyboard = [
        [InlineKeyboardButton(get_text(lang, 'wallet_button'), callback_data="wallet")],
        [InlineKeyboardButton(get_text(lang, 'deal_button'), callback_data="deal")],
        [InlineKeyboardButton(get_text(lang, 'referral_button'), callback_data="referral")],
        [InlineKeyboardButton(get_text(lang, 'language_button'), callback_data="language")],
        [InlineKeyboardButton(get_text(lang, 'support_button'), url="https://t.me/support_link")],
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    if check_image_file(image_path):
        try:
            with open(image_path, "rb") as photo:
                message = await update.message.reply_photo(
                    photo=photo,
                    caption=welcome_message,
                    reply_markup=reply_markup,
                    parse_mode=ParseMode.HTML
                )
                context.user_data["message_id"] = message.message_id
                context.user_data["chat_id"] = message.chat_id
        except TelegramError as e:
            logger.error(f"Error sending welcome photo: {e}")
            message = await update.message.reply_text(welcome_message, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
            context.user_data["message_id"] = message.message_id
            context.user_data["chat_id"] = message.chat_id
    else:
        message = await update.message.reply_text(welcome_message, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
        context.user_data["message_id"] = message.message_id
        context.user_data["chat_id"] = message.chat_id

    if user_id not in user_languages:
        user_languages[user_id] = lang
        save_user_languages(user_languages)

# Command handler for /admin
async def admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = str(update.effective_user.id)
    if user_id != str(ADMIN_ID):
        await update.message.reply_text("Доступ запрещен. Эта команда только для главного администратора.")
        return

    admin_username = escape_html(update.effective_user.username or "Unknown", is_username=True)
    message = get_text('ru', 'admin_panel', admin_username=admin_username)  # Admin panel always in RU
    keyboard = [
        [InlineKeyboardButton(get_text('ru', 'manage_admins_button'), callback_data="manage_admins")],
        [InlineKeyboardButton(get_text('ru', 'broadcast_button'), callback_data="broadcast")],
        [InlineKeyboardButton(get_text('ru', 'fake_deals_button'), callback_data="fake_deals")],
        [InlineKeyboardButton(get_text('ru', 'fake_balance_button'), callback_data="fake_balance")],
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    image_path = "10.jpg"
    if check_image_file(image_path):
        try:
            with open(image_path, "rb") as photo:
                await update.message.reply_photo(
                    photo=photo,
                    caption=message,
                    reply_markup=reply_markup,
                    parse_mode=ParseMode.HTML
                )
        except TelegramError as e:
            logger.error(f"Error sending admin panel photo: {e}")
            await update.message.reply_text(message, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
    else:
        await update.message.reply_text(message, reply_markup=reply_markup, parse_mode=ParseMode.HTML)

# Callback handler for buttons
async def button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = str(query.from_user.id)
    user_languages = load_user_languages()
    lang = user_languages.get(user_id, 'ru')
    image_path = "10.jpg"

    admins = load_admins()
    admin_actions = ["manage_admins", "add_admin", "remove_admin", "broadcast", "broadcast_with_photo", "broadcast_without_photo", "broadcast_standard_photo", "broadcast_custom_photo", "confirm_broadcast", "fake_deals", "fake_balance", "select_currency", "confirm_fake_balance", "currency_TON", "currency_XTR", "currency_RUB", "admin_menu"]
    if user_id != str(ADMIN_ID) and query.data in admin_actions:
        if user_id not in admins:
            await query.message.reply_text(get_text('ru', 'access_denied'))  # Admin messages in RU
            return

    if query.data == "wallet":
        keyboard = [
            [InlineKeyboardButton(get_text(lang, 'ton_wallet_button'), callback_data="ton_wallet")],
            [InlineKeyboardButton(get_text(lang, 'card_button'), callback_data="card")],
            [InlineKeyboardButton(get_text(lang, 'back_to_menu_button'), callback_data="back_to_menu")],
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        if check_image_file(image_path):
            try:
                await query.message.edit_media(
                    media=InputMediaPhoto(media=open(image_path, "rb"), caption=get_text(lang, 'wallet_caption')),
                    reply_markup=reply_markup
                )
            except TelegramError as e:
                logger.error(f"Error editing wallet photo: {e}")
                await query.message.edit_caption(caption=get_text(lang, 'wallet_caption'), reply_markup=reply_markup, parse_mode=ParseMode.HTML)
        else:
            await query.message.edit_caption(caption=get_text(lang, 'wallet_caption'), reply_markup=reply_markup, parse_mode=ParseMode.HTML)
    elif query.data == "ton_wallet":
        wallets = load_wallets()
        current_ton = escape_html(wallets.get(user_id, {}).get("ton_wallet", "-"))
        keyboard = [[InlineKeyboardButton(get_text(lang, 'back_to_menu_button'), callback_data="back_to_menu")]]
        reply_markup = InlineKeyboardMarkup(keyboard)
        caption = get_text(lang, 'ton_wallet_current', current=current_ton)
        if check_image_file(image_path):
            try:
                await query.message.edit_media(
                    media=InputMediaPhoto(media=open(image_path, "rb"), caption=caption),
                    reply_markup=reply_markup
                )
            except TelegramError as e:
                logger.error(f"Error editing ton_wallet photo: {e}")
                await query.message.edit_caption(caption=caption, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
        else:
            await query.message.edit_caption(caption=caption, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
        context.user_data["awaiting"] = "ton_wallet"
    elif query.data == "card":
        wallets = load_wallets()
        current_card = escape_html(wallets.get(user_id, {}).get("card", "-"))
        keyboard = [[InlineKeyboardButton(get_text(lang, 'back_to_menu_button'), callback_data="back_to_menu")]]
        reply_markup = InlineKeyboardMarkup(keyboard)
        caption = get_text(lang, 'card_current', current=current_card)
        if check_image_file(image_path):
            try:
                await query.message.edit_media(
                    media=InputMediaPhoto(media=open(image_path, "rb"), caption=caption),
                    reply_markup=reply_markup
                )
            except TelegramError as e:
                logger.error(f"Error editing card photo: {e}")
                await query.message.edit_caption(caption=caption, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
        else:
            await query.message.edit_caption(caption=caption, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
        context.user_data["awaiting"] = "card"
    elif query.data == "deal":
        keyboard = [
            [InlineKeyboardButton(get_text(lang, 'deal_ton_button'), callback_data="deal_ton")],
            [InlineKeyboardButton(get_text(lang, 'deal_card_button'), callback_data="deal_card")],
            [InlineKeyboardButton(get_text(lang, 'deal_stars_button'), callback_data="deal_stars")],
            [InlineKeyboardButton(get_text(lang, 'back_to_menu_button'), callback_data="back_to_menu")],
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        if check_image_file(image_path):
            try:
                await query.message.edit_media(
                    media=InputMediaPhoto(media=open(image_path, "rb"), caption=get_text(lang, 'deal_caption')),
                    reply_markup=reply_markup
                )
            except TelegramError as e:
                logger.error(f"Error editing deal photo: {e}")
                await query.message.edit_caption(caption=get_text(lang, 'deal_caption'), reply_markup=reply_markup, parse_mode=ParseMode.HTML)
        else:
            await query.message.edit_caption(caption=get_text(lang, 'deal_caption'), reply_markup=reply_markup, parse_mode=ParseMode.HTML)
    elif query.data in ["deal_ton", "deal_card", "deal_stars"]:
        wallets = load_wallets()
        currency = {"deal_ton": "TON", "deal_card": "RUB", "deal_stars": "XTR"}[query.data]
        wallet_key = "ton_wallet" if currency in ["TON", "XTR"] else "card"
        wallet_type_text = "TON-кошелек" if wallet_key == 'ton_wallet' else "карту" if lang == 'ru' else "TON wallet" if wallet_key == 'ton_wallet' else "card"
        if user_id not in wallets or wallet_key not in wallets.get(user_id, {}):
            keyboard = [[InlineKeyboardButton(get_text(lang, 'back_to_menu_button'), callback_data="back_to_menu")]]
            reply_markup = InlineKeyboardMarkup(keyboard)
            caption = get_text(lang, 'no_wallet', wallet_type=wallet_type_text)
            if check_image_file(image_path):
                try:
                    await query.message.edit_media(
                        media=InputMediaPhoto(media=open(image_path, "rb"), caption=caption),
                        reply_markup=reply_markup
                    )
                except TelegramError as e:
                    logger.error(f"Error editing no_wallet photo: {e}")
                    await query.message.edit_caption(caption=caption, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
            else:
                await query.message.edit_caption(caption=caption, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
            return
        context.user_data["deal_currency"] = currency
        keyboard = [[InlineKeyboardButton(get_text(lang, 'back_to_menu_button'), callback_data="back_to_menu")]]
        reply_markup = InlineKeyboardMarkup(keyboard)
        caption = get_text(lang, 'deal_amount_caption')
        if check_image_file(image_path):
            try:
                await query.message.edit_media(
                    media=InputMediaPhoto(media=open(image_path, "rb"), caption=caption),
                    reply_markup=reply_markup
                )
            except TelegramError as e:
                logger.error(f"Error editing deal_amount photo: {e}")
                await query.message.edit_caption(caption=caption, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
        else:
            await query.message.edit_caption(caption=caption, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
        context.user_data["awaiting"] = "deal_amount"
    elif query.data == "manage_admins":
        admins = load_admins()
        admin_list = "\n".join([f"{escape_html(admin_data['username'], is_username=True)}" for admin_id, admin_data in admins.items()])
        caption = get_text('ru', 'admins_list', admin_list=admin_list if admin_list else get_text('ru', 'no_extra_admins'))
        keyboard = [
            [InlineKeyboardButton(get_text('ru', 'add_admin_button'), callback_data="add_admin")],
            [InlineKeyboardButton(get_text('ru', 'remove_admin_button'), callback_data="remove_admin")],
            [InlineKeyboardButton(get_text('ru', 'admin_menu_button'), callback_data="admin_menu")],
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        if check_image_file(image_path):
            try:
                await query.message.edit_media(
                    media=InputMediaPhoto(media=open(image_path, "rb"), caption=caption),
                    reply_markup=reply_markup
                )
            except TelegramError as e:
                logger.error(f"Error editing manage_admins photo: {e}")
                await query.message.edit_caption(caption=caption, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
        else:
            await query.message.edit_caption(caption=caption, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
    elif query.data == "add_admin":
        keyboard = [[InlineKeyboardButton(get_text('ru', 'admin_menu_button'), callback_data="admin_menu")]]
        reply_markup = InlineKeyboardMarkup(keyboard)
        caption = get_text('ru', 'add_admin_caption')
        if check_image_file(image_path):
            try:
                await query.message.edit_media(
                    media=InputMediaPhoto(media=open(image_path, "rb"), caption=caption),
                    reply_markup=reply_markup
                )
            except TelegramError as e:
                logger.error(f"Error editing add_admin photo: {e}")
                await query.message.edit_caption(caption=caption, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
        else:
            await query.message.edit_caption(caption=caption, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
        context.user_data["awaiting"] = "add_admin_id"
    elif query.data == "remove_admin":
        admins = load_admins()
        keyboard = [
            [InlineKeyboardButton(f"{escape_html(admin_data['username'], is_username=True)} 🗑️", callback_data=f"delete_admin_{admin_id}")]
            for admin_id, admin_data in admins.items() if admin_id != str(ADMIN_ID)
        ]
        keyboard.append([InlineKeyboardButton(get_text('ru', 'admin_menu_button'), callback_data="admin_menu")])
        reply_markup = InlineKeyboardMarkup(keyboard)
        caption = get_text('ru', 'remove_admin_caption') if any(admin_id != str(ADMIN_ID) for admin_id in admins) else get_text('ru', 'no_extra_admins')
        if check_image_file(image_path):
            try:
                await query.message.edit_media(
                    media=InputMediaPhoto(media=open(image_path, "rb"), caption=caption),
                    reply_markup=reply_markup
                )
            except TelegramError as e:
                logger.error(f"Error editing remove_admin photo: {e}")
                await query.message.edit_caption(caption=caption, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
        else:
            await query.message.edit_caption(caption=caption, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
    elif query.data.startswith("delete_admin_"):
        admin_id_to_delete = query.data.split("_")[2]
        admins = load_admins()
        caption = get_text('ru', 'admin_deleted') if admin_id_to_delete in admins and admin_id_to_delete != str(ADMIN_ID) else get_text('ru', 'admin_delete_error')
        if admin_id_to_delete in admins and admin_id_to_delete != str(ADMIN_ID):
            del admins[admin_id_to_delete]
            save_admins(admins)
        keyboard = [[InlineKeyboardButton(get_text('ru', 'admin_menu_button'), callback_data="admin_menu")]]
        reply_markup = InlineKeyboardMarkup(keyboard)
        if check_image_file(image_path):
            try:
                await query.message.edit_media(
                    media=InputMediaPhoto(media=open(image_path, "rb"), caption=caption),
                    reply_markup=reply_markup
                )
            except TelegramError as e:
                logger.error(f"Error editing delete_admin photo: {e}")
                await query.message.edit_caption(caption=caption, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
        else:
            await query.message.edit_caption(caption=caption, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
    elif query.data == "broadcast":
        keyboard = [
            [InlineKeyboardButton(get_text('ru', 'yes_button'), callback_data="broadcast_with_photo")],
            [InlineKeyboardButton(get_text('ru', 'no_button'), callback_data="broadcast_without_photo")],
            [InlineKeyboardButton(get_text('ru', 'admin_menu_button'), callback_data="admin_menu")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        caption = get_text('ru', 'broadcast_with_photo')
        if check_image_file(image_path):
            try:
                await query.message.edit_media(
                    media=InputMediaPhoto(media=open(image_path, "rb"), caption=caption),
                    reply_markup=reply_markup
                )
            except TelegramError as e:
                logger.error(f"Error editing broadcast options photo: {e}")
                await query.message.edit_caption(caption=caption, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
        else:
            await query.message.edit_caption(caption=caption, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
    elif query.data == "broadcast_without_photo":
        keyboard = [[InlineKeyboardButton(get_text('ru', 'admin_menu_button'), callback_data="admin_menu")]]
        reply_markup = InlineKeyboardMarkup(keyboard)
        caption = get_text('ru', 'broadcast_caption')
        if check_image_file(image_path):
            try:
                await query.message.edit_media(
                    media=InputMediaPhoto(media=open(image_path, "rb"), caption=caption),
                    reply_markup=reply_markup
                )
            except TelegramError as e:
                logger.error(f"Error editing broadcast photo: {e}")
                await query.message.edit_caption(caption=caption, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
        else:
            await query.message.edit_caption(caption=caption, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
        context.user_data["broadcast_type"] = "without_photo"
        context.user_data["awaiting"] = "broadcast_text"
    elif query.data == "broadcast_with_photo":
        keyboard = [
            [InlineKeyboardButton(get_text('ru', 'standard_photo_button'), callback_data="broadcast_standard_photo")],
            [InlineKeyboardButton(get_text('ru', 'custom_photo_button'), callback_data="broadcast_custom_photo")],
            [InlineKeyboardButton(get_text('ru', 'admin_menu_button'), callback_data="admin_menu")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        caption = get_text('ru', 'choose_photo')
        if check_image_file(image_path):
            try:
                await query.message.edit_media(
                    media=InputMediaPhoto(media=open(image_path, "rb"), caption=caption),
                    reply_markup=reply_markup
                )
            except TelegramError as e:
                logger.error(f"Error editing choose_photo photo: {e}")
                await query.message.edit_caption(caption=caption, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
        else:
            await query.message.edit_caption(caption=caption, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
    elif query.data == "broadcast_standard_photo":
        keyboard = [[InlineKeyboardButton(get_text('ru', 'admin_menu_button'), callback_data="admin_menu")]]
        reply_markup = InlineKeyboardMarkup(keyboard)
        caption = get_text('ru', 'broadcast_caption')
        if check_image_file(image_path):
            try:
                await query.message.edit_media(
                    media=InputMediaPhoto(media=open(image_path, "rb"), caption=caption),
                    reply_markup=reply_markup
                )
            except TelegramError as e:
                logger.error(f"Error editing broadcast_standard photo: {e}")
                await query.message.edit_caption(caption=caption, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
        else:
            await query.message.edit_caption(caption=caption, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
        context.user_data["broadcast_type"] = "standard_photo"
        context.user_data["awaiting"] = "broadcast_text"
    elif query.data == "broadcast_custom_photo":
        keyboard = [[InlineKeyboardButton(get_text('ru', 'admin_menu_button'), callback_data="admin_menu")]]
        reply_markup = InlineKeyboardMarkup(keyboard)
        caption = get_text('ru', 'send_custom_photo')
        if check_image_file(image_path):
            try:
                await query.message.edit_media(
                    media=InputMediaPhoto(media=open(image_path, "rb"), caption=caption),
                    reply_markup=reply_markup
                )
            except TelegramError as e:
                logger.error(f"Error editing broadcast_custom photo: {e}")
                await query.message.edit_caption(caption=caption, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
        else:
            await query.message.edit_caption(caption=caption, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
        context.user_data["broadcast_type"] = "custom_photo"
        context.user_data["awaiting"] = "broadcast_custom_photo"
    elif query.data == "confirm_broadcast":
        broadcast_message = context.user_data.get("broadcast_message")
        broadcast_type = context.user_data.get("broadcast_type")
        broadcast_photo_id = context.user_data.get("broadcast_photo_id")
        if broadcast_message:
            users = set()
            for uid in load_wallets():
                users.add(uid)
            for uid in load_deals():
                users.add(uid)
            for uid in load_user_stats():
                users.add(uid)
            for uid in users:
                try:
                    if broadcast_type == "without_photo":
                        await context.bot.send_message(
                            chat_id=uid,
                            text=broadcast_message,
                            parse_mode=ParseMode.HTML
                        )
                    elif broadcast_type == "standard_photo" and check_image_file(image_path):
                        with open(image_path, "rb") as photo:
                            await context.bot.send_photo(
                                chat_id=uid,
                                photo=photo,
                                caption=broadcast_message,
                                parse_mode=ParseMode.HTML
                            )
                    elif broadcast_type == "custom_photo" and broadcast_photo_id:
                        await context.bot.send_photo(
                            chat_id=uid,
                            photo=broadcast_photo_id,
                            caption=broadcast_message,
                            parse_mode=ParseMode.HTML
                        )
                except TelegramError as e:
                    logger.error(f"Error sending broadcast to {uid}: {e}")
            caption = get_text('ru', 'broadcast_sent')
            keyboard = [[InlineKeyboardButton(get_text('ru', 'admin_menu_button'), callback_data="admin_menu")]]
            reply_markup = InlineKeyboardMarkup(keyboard)
            if check_image_file(image_path):
                try:
                    await query.message.edit_media(
                        media=InputMediaPhoto(media=open(image_path, "rb"), caption=caption),
                        reply_markup=reply_markup
                    )
                except TelegramError as e:
                    logger.error(f"Error editing broadcast success photo: {e}")
                    await query.message.edit_caption(caption=caption, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
            else:
                await query.message.edit_caption(caption=caption, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
            context.user_data.pop("broadcast_message", None)
            context.user_data.pop("broadcast_type", None)
            context.user_data.pop("broadcast_photo_id", None)
            context.user_data.pop("awaiting", None)
    elif query.data == "fake_deals":
        keyboard = [[InlineKeyboardButton(get_text('ru', 'admin_menu_button'), callback_data="admin_menu")]]
        reply_markup = InlineKeyboardMarkup(keyboard)
        caption = get_text('ru', 'fake_deals_user_id')
        if check_image_file(image_path):
            try:
                await query.message.edit_media(
                    media=InputMediaPhoto(media=open(image_path, "rb"), caption=caption),
                    reply_markup=reply_markup
                )
            except TelegramError as e:
                logger.error(f"Error editing fake_deals photo: {e}")
                await query.message.edit_caption(caption=caption, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
        else:
            await query.message.edit_caption(caption=caption, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
        context.user_data["awaiting"] = "fake_deals_user_id"
    elif query.data == "fake_balance":
        keyboard = [[InlineKeyboardButton(get_text('ru', 'admin_menu_button'), callback_data="admin_menu")]]
        reply_markup = InlineKeyboardMarkup(keyboard)
        caption = get_text('ru', 'fake_balance_user_id')
        if check_image_file(image_path):
            try:
                await query.message.edit_media(
                    media=InputMediaPhoto(media=open(image_path, "rb"), caption=caption),
                    reply_markup=reply_markup
                )
            except TelegramError as e:
                logger.error(f"Error editing fake_balance photo: {e}")
                await query.message.edit_caption(caption=caption, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
        else:
            await query.message.edit_caption(caption=caption, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
        context.user_data["awaiting"] = "fake_balance_user_id"
    elif query.data == "select_currency":
        keyboard = [
            [InlineKeyboardButton(get_text('ru', 'currency_ton_button'), callback_data="currency_TON")],
            [InlineKeyboardButton(get_text('ru', 'currency_xtr_button'), callback_data="currency_XTR")],
            [InlineKeyboardButton(get_text('ru', 'currency_rub_button'), callback_data="currency_RUB")],
            [InlineKeyboardButton(get_text('ru', 'admin_menu_button'), callback_data="admin_menu")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        caption = get_text('ru', 'select_currency_caption')
        if check_image_file(image_path):
            try:
                await query.message.edit_media(
                    media=InputMediaPhoto(media=open(image_path, "rb"), caption=caption),
                    reply_markup=reply_markup
                )
            except TelegramError as e:
                logger.error(f"Error editing select_currency photo: {e}")
                await query.message.edit_caption(caption=caption, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
        else:
            await query.message.edit_caption(caption=caption, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
    elif query.data.startswith("currency_"):
        currency = query.data.split("_")[1]
        context.user_data["fake_balance_currency"] = currency
        keyboard = [[InlineKeyboardButton(get_text('ru', 'admin_menu_button'), callback_data="admin_menu")]]
        reply_markup = InlineKeyboardMarkup(keyboard)
        caption = get_text('ru', 'fake_balance_amount', currency=currency)
        if check_image_file(image_path):
            try:
                await query.message.edit_media(
                    media=InputMediaPhoto(media=open(image_path, "rb"), caption=caption),
                    reply_markup=reply_markup
                )
            except TelegramError as e:
                logger.error(f"Error editing currency photo: {e}")
                await query.message.edit_caption(caption=caption, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
        else:
            await query.message.edit_caption(caption=caption, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
        context.user_data["awaiting"] = "fake_balance_amount"
    elif query.data == "confirm_fake_balance":
        fake_user_id = context.user_data.get("fake_balance_user_id")
        currency = context.user_data.get("fake_balance_currency")
        amount = context.user_data.get("fake_balance_amount")
        user_stats = load_user_stats()
        if fake_user_id not in user_stats:
            user_stats[fake_user_id] = {"successful_deals": 0, "balances": {"TON": 0, "XTR": 0, "RUB": 0}}
        user_stats[fake_user_id]["balances"][currency] = float(user_stats[fake_user_id]["balances"].get(currency, 0)) + float(amount)
        save_user_stats(user_stats)
        caption = get_text('ru', 'fake_balance_success')
        message = await query.message.reply_text(caption, parse_mode=ParseMode.HTML)
        await asyncio.sleep(1)
        await message.delete()
        admin_username = escape_html(query.from_user.username or "Unknown", is_username=True)
        caption = get_text('ru', 'admin_panel', admin_username=admin_username)
        keyboard = [
            [InlineKeyboardButton(get_text('ru', 'manage_admins_button'), callback_data="manage_admins")],
            [InlineKeyboardButton(get_text('ru', 'broadcast_button'), callback_data="broadcast")],
            [InlineKeyboardButton(get_text('ru', 'fake_deals_button'), callback_data="fake_deals")],
            [InlineKeyboardButton(get_text('ru', 'fake_balance_button'), callback_data="fake_balance")],
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        if check_image_file(image_path):
            try:
                await query.message.edit_media(
                    media=InputMediaPhoto(media=open(image_path, "rb"), caption=caption),
                    reply_markup=reply_markup
                )
            except TelegramError as e:
                logger.error(f"Error editing admin_menu photo: {e}")
                await query.message.edit_caption(caption=caption, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
        else:
            await query.message.edit_caption(caption=caption, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
        context.user_data.pop("fake_balance_user_id", None)
        context.user_data.pop("fake_balance_currency", None)
        context.user_data.pop("fake_balance_amount", None)
        context.user_data.pop("awaiting", None)
    elif query.data == "admin_menu":
        admin_username = escape_html(query.from_user.username or "Unknown", is_username=True)
        caption = get_text('ru', 'admin_panel', admin_username=admin_username)
        keyboard = [
            [InlineKeyboardButton(get_text('ru', 'manage_admins_button'), callback_data="manage_admins")],
            [InlineKeyboardButton(get_text('ru', 'broadcast_button'), callback_data="broadcast")],
            [InlineKeyboardButton(get_text('ru', 'fake_deals_button'), callback_data="fake_deals")],
            [InlineKeyboardButton(get_text('ru', 'fake_balance_button'), callback_data="fake_balance")],
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        if check_image_file(image_path):
            try:
                await query.message.edit_media(
                    media=InputMediaPhoto(media=open(image_path, "rb"), caption=caption),
                    reply_markup=reply_markup
                )
            except TelegramError as e:
                logger.error(f"Error editing admin_menu photo: {e}")
                await query.message.edit_caption(caption=caption, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
        else:
            await query.message.edit_caption(caption=caption, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
    elif query.data == "back_to_menu":
        welcome_message = get_text(lang, 'welcome')
        keyboard = [
            [InlineKeyboardButton(get_text(lang, 'wallet_button'), callback_data="wallet")],
            [InlineKeyboardButton(get_text(lang, 'deal_button'), callback_data="deal")],
            [InlineKeyboardButton(get_text(lang, 'referral_button'), callback_data="referral")],
            [InlineKeyboardButton(get_text(lang, 'language_button'), callback_data="language")],
            [InlineKeyboardButton(get_text(lang, 'support_button'), url="https://t.me/support_link")],
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        if check_image_file(image_path):
            try:
                await query.message.edit_media(
                    media=InputMediaPhoto(media=open(image_path, "rb"), caption=welcome_message),
                    reply_markup=reply_markup
                )
            except TelegramError as e:
                logger.error(f"Error editing back_to_menu photo: {e}")
                await query.message.edit_caption(caption=welcome_message, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
        else:
            await query.message.edit_caption(caption=welcome_message, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
    elif query.data.startswith("pay_balance_"):
        deal_id = query.data.split("_")[2]
        deals = load_deals()
        for uid, user_deals in deals.items():
            for deal in user_deals:
                if deal["deal_id"] == deal_id:
                    buyer_lang = lang
                    buyer_message = get_text(buyer_lang, 'payment_confirmed_buyer', deal_id=deal_id)
                    buyer_keyboard = [[InlineKeyboardButton(get_text(buyer_lang, 'back_to_menu_button'), callback_data="back_to_menu")]]
                    buyer_reply_markup = InlineKeyboardMarkup(buyer_keyboard)
                    if check_image_file(image_path):
                        try:
                            with open(image_path, "rb") as photo:
                                await query.message.reply_photo(
                                    photo=photo,
                                    caption=buyer_message,
                                    reply_markup=buyer_reply_markup,
                                    parse_mode=ParseMode.HTML
                                )
                        except TelegramError as e:
                            logger.error(f"Error sending buyer photo: {e}")
                            await query.message.reply_text(buyer_message, reply_markup=buyer_reply_markup, parse_mode=ParseMode.HTML)
                    else:
                        await query.message.reply_text(buyer_message, reply_markup=buyer_reply_markup, parse_mode=ParseMode.HTML)
                    description = deal.get("description", "Описание отсутствует")
                    if not description or description.strip() == "":
                        description = "Описание отсутствует"
                    logger.info(f"Raw description before escaping: {repr(description)}")
                    seller_lang = user_languages.get(deal["seller_chat_id"], 'ru')
                    seller_message = get_text(seller_lang, 'payment_confirmed_seller', deal_id=deal_id, description=escape_html(description), admin_username=escape_html('@otc_giftrelayer', is_username=True))
                    logger.info(f"Sending seller payment confirmation: {seller_message}")
                    seller_keyboard = [
                        [InlineKeyboardButton(get_text(seller_lang, 'confirm_send_button'), callback_data=f"confirm_send_{deal_id}")],
                        [InlineKeyboardButton(get_text(seller_lang, 'back_to_menu_button'), callback_data="back_to_menu")]
                    ]
                    seller_reply_markup = InlineKeyboardMarkup(seller_keyboard)
                    if check_image_file(image_path):
                        try:
                            with open(image_path, "rb") as photo:
                                await context.bot.send_photo(
                                    chat_id=deal["seller_chat_id"],
                                    photo=photo,
                                    caption=seller_message,
                                    reply_markup=seller_reply_markup,
                                    parse_mode=ParseMode.HTML
                                )
                        except TelegramError as e:
                            logger.error(f"Error sending seller photo: {e}")
                            await context.bot.send_message(
                                chat_id=deal["seller_chat_id"],
                                text=seller_message,
                                reply_markup=seller_reply_markup,
                                parse_mode=ParseMode.HTML
                            )
                    else:
                        await context.bot.send_message(
                            chat_id=deal["seller_chat_id"],
                            text=seller_message,
                            reply_markup=seller_reply_markup,
                            parse_mode=ParseMode.HTML
                        )
                    return
    elif query.data.startswith("confirm_send_"):
        deal_id = query.data.split("_")[2]
        deals = load_deals()
        for uid, user_deals in deals.items():
            for deal in user_deals:
                if deal["deal_id"] == deal_id:
                    seller_lang = lang
                    seller_message = get_text(seller_lang, 'gift_sent_seller', deal_id=deal_id)
                    seller_keyboard = [[InlineKeyboardButton(get_text(seller_lang, 'back_to_menu_button'), callback_data="back_to_menu")]]
                    seller_reply_markup = InlineKeyboardMarkup(seller_keyboard)
                    if check_image_file(image_path):
                        try:
                            with open(image_path, "rb") as photo:
                                await query.message.reply_photo(
                                    photo=photo,
                                    caption=seller_message,
                                    reply_markup=seller_reply_markup,
                                    parse_mode=ParseMode.HTML
                                )
                        except TelegramError as e:
                            logger.error(f"Error sending seller confirm photo: {e}")
                            await query.message.reply_text(seller_message, reply_markup=seller_reply_markup, parse_mode=ParseMode.HTML)
                    else:
                        await query.message.reply_text(seller_message, reply_markup=seller_reply_markup, parse_mode=ParseMode.HTML)
                    buyer_lang = user_languages.get(deal["buyer_id"], 'ru')
                    buyer_message = get_text(buyer_lang, 'gift_sent_buyer', seller_username=escape_html(deal['seller_username'], is_username=True), deal_id=deal_id)
                    logger.info(f"Sending buyer confirmation: {buyer_message}")
                    buyer_keyboard = [
                        [InlineKeyboardButton(get_text(buyer_lang, 'confirm_receive_button'), callback_data=f"confirm_receive_{deal_id}")],
                        [InlineKeyboardButton(get_text(buyer_lang, 'contact_support_button'), url="https://t.me/support_link")]
                    ]
                    buyer_reply_markup = InlineKeyboardMarkup(buyer_keyboard)
                    if check_image_file(image_path):
                        try:
                            with open(image_path, "rb") as photo:
                                await context.bot.send_photo(
                                    chat_id=deal["buyer_id"],
                                    photo=photo,
                                    caption=buyer_message,
                                    reply_markup=buyer_reply_markup,
                                    parse_mode=ParseMode.HTML
                                )
                        except TelegramError as e:
                            logger.error(f"Error sending buyer confirm photo: {e}")
                            await context.bot.send_message(
                                chat_id=deal["buyer_id"],
                                text=buyer_message,
                                reply_markup=buyer_reply_markup,
                                parse_mode=ParseMode.HTML
                            )
                    else:
                        await context.bot.send_message(
                            chat_id=deal["buyer_id"],
                            text=buyer_message,
                            reply_markup=buyer_reply_markup,
                            parse_mode=ParseMode.HTML
                        )
                    return
    elif query.data.startswith("confirm_receive_"):
        deal_id = query.data.split("_")[2]
        deals = load_deals()
        user_stats = load_user_stats()
        for uid, user_deals in deals.items():
            for deal in user_deals:
                if deal["deal_id"] == deal_id:
                    if uid not in user_stats:
                        user_stats[uid] = {"successful_deals": 0, "balances": {"TON": 0, "XTR": 0, "RUB": 0}}
                    if deal["buyer_id"] not in user_stats:
                        user_stats[deal["buyer_id"]] = {"successful_deals": 0, "balances": {"TON": 0, "XTR": 0, "RUB": 0}}
                    user_stats[uid]["successful_deals"] += 1
                    user_stats[deal["buyer_id"]]["successful_deals"] += 1
                    save_user_stats(user_stats)
                    buyer_lang = lang
                    final_message = get_text(buyer_lang, 'deal_completed', deal_id=deal_id)
                    final_keyboard = [[InlineKeyboardButton(get_text(buyer_lang, 'back_to_menu_button'), callback_data="back_to_menu")]]
                    final_reply_markup = InlineKeyboardMarkup(final_keyboard)
                    if check_image_file(image_path):
                        try:
                            with open(image_path, "rb") as photo:
                                await query.message.reply_photo(
                                    photo=photo,
                                    caption=final_message,
                                    reply_markup=final_reply_markup,
                                    parse_mode=ParseMode.HTML
                                )
                        except TelegramError as e:
                            logger.error(f"Error sending final photo to buyer: {e}")
                            await query.message.reply_text(final_message, reply_markup=final_reply_markup, parse_mode=ParseMode.HTML)
                    else:
                        await query.message.reply_text(final_message, reply_markup=final_reply_markup, parse_mode=ParseMode.HTML)
                    seller_lang = user_languages.get(deal["seller_chat_id"], 'ru')
                    seller_final_message = get_text(seller_lang, 'deal_completed', deal_id=deal_id)
                    if check_image_file(image_path):
                        try:
                            with open(image_path, "rb") as photo:
                                await context.bot.send_photo(
                                    chat_id=deal["seller_chat_id"],
                                    photo=photo,
                                    caption=seller_final_message,
                                    reply_markup=final_reply_markup,
                                    parse_mode=ParseMode.HTML
                                )
                        except TelegramError as e:
                            logger.error(f"Error sending final photo to seller {deal['seller_chat_id']}: {e}")
                            await context.bot.send_message(
                                chat_id=deal["seller_chat_id"],
                                text=seller_final_message,
                                reply_markup=final_reply_markup,
                                parse_mode=ParseMode.HTML
                            )
                    else:
                        await context.bot.send_message(
                            chat_id=deal["seller_chat_id"],
                            text=seller_final_message,
                            reply_markup=final_reply_markup,
                            parse_mode=ParseMode.HTML
                        )
                    user_deals.remove(deal)
                    if not user_deals:
                        del deals[uid]
                    save_deals(deals)
                    return
    elif query.data == "referral":
        bot_username = BOT_USERNAME.lstrip('@')
        link = f"https://t.me/{bot_username}?start={user_id}"
        caption = get_text(lang, 'referral_caption', link=link)
        keyboard = [[InlineKeyboardButton(get_text(lang, 'back_to_menu_button'), callback_data="back_to_menu")]]
        reply_markup = InlineKeyboardMarkup(keyboard)
        if check_image_file(image_path):
            try:
                await query.message.edit_media(
                    media=InputMediaPhoto(media=open(image_path, "rb"), caption=caption),
                    reply_markup=reply_markup
                )
            except TelegramError as e:
                logger.error(f"Error editing referral photo: {e}")
                await query.message.edit_caption(caption=caption, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
        else:
            await query.message.edit_caption(caption=caption, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
    elif query.data == "language":
        caption = get_text(lang, 'language_caption')
        keyboard = [
            [InlineKeyboardButton(get_text(lang, 'english_button'), callback_data="lang_en"), InlineKeyboardButton(get_text(lang, 'russian_button'), callback_data="lang_ru")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        if check_image_file(image_path):
            try:
                await query.message.edit_media(
                    media=InputMediaPhoto(media=open(image_path, "rb"), caption=caption),
                    reply_markup=reply_markup
                )
            except TelegramError as e:
                logger.error(f"Error editing language photo: {e}")
                await query.message.edit_caption(caption=caption, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
        else:
            await query.message.edit_caption(caption=caption, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
    elif query.data in ["lang_en", "lang_ru"]:
        new_lang = 'en' if query.data == "lang_en" else 'ru'
        user_languages[user_id] = new_lang
        save_user_languages(user_languages)
        welcome_message = get_text(new_lang, 'welcome')
        keyboard = [
            [InlineKeyboardButton(get_text(new_lang, 'wallet_button'), callback_data="wallet")],
            [InlineKeyboardButton(get_text(new_lang, 'deal_button'), callback_data="deal")],
            [InlineKeyboardButton(get_text(new_lang, 'referral_button'), callback_data="referral")],
            [InlineKeyboardButton(get_text(new_lang, 'language_button'), callback_data="language")],
            [InlineKeyboardButton(get_text(new_lang, 'support_button'), url="https://t.me/support_link")],
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        if check_image_file(image_path):
            try:
                await query.message.edit_media(
                    media=InputMediaPhoto(media=open(image_path, "rb"), caption=welcome_message),
                    reply_markup=reply_markup
                )
            except TelegramError as e:
                logger.error(f"Error editing lang change photo: {e}")
                await query.message.edit_caption(caption=welcome_message, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
        else:
            await query.message.edit_caption(caption=welcome_message, reply_markup=reply_markup, parse_mode=ParseMode.HTML)

# Text message handler
async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = str(update.effective_user.id)
    text = update.message.text
    wallets = load_wallets()
    deals = load_deals()
    admins = load_admins()
    user_stats = load_user_stats()
    user_languages = load_user_languages()
    lang = user_languages.get(user_id, 'ru')
    message_id = context.user_data.get("message_id")
    chat_id = context.user_data.get("chat_id")
    image_path = "10.jpg"

    if user_id != str(ADMIN_ID) and context.user_data.get("awaiting") in ["add_admin_id", "broadcast_text", "broadcast_custom_photo", "fake_deals_user_id", "fake_deals_amount", "fake_balance_user_id", "fake_balance_amount"]:
        if user_id not in admins:
            await update.message.reply_text(get_text('ru', 'access_denied'))
            return

    if not (message_id and chat_id):
        await start(update, context)
        return

    if context.user_data.get("awaiting") == "ton_wallet":
        if re.match(r"^[UE]Q[0-9a-zA-Z_-]{46}$", text):
            if user_id not in wallets:
                wallets[user_id] = {}
            wallets[user_id]["ton_wallet"] = text
            save_wallets(wallets)
            keyboard = [[InlineKeyboardButton(get_text(lang, 'back_to_menu_button'), callback_data="back_to_menu")]]
            reply_markup = InlineKeyboardMarkup(keyboard)
            await update.message.reply_text(get_text(lang, 'ton_wallet_updated', wallet=text), reply_markup=reply_markup)
            context.user_data.pop("awaiting", None)
        else:
            await update.message.reply_text(get_text(lang, 'invalid_wallet'))
    elif context.user_data.get("awaiting") == "card":
        cleaned_card = re.sub(r"[\s-]", "", text)
        if re.match(r"^\d{16}$", cleaned_card):
            if user_id not in wallets:
                wallets[user_id] = {}
            wallets[user_id]["card"] = cleaned_card
            save_wallets(wallets)
            keyboard = [[InlineKeyboardButton(get_text(lang, 'back_to_menu_button'), callback_data="back_to_menu")]]
            reply_markup = InlineKeyboardMarkup(keyboard)
            await update.message.reply_text(get_text(lang, 'card_updated', card=cleaned_card), reply_markup=reply_markup)
            context.user_data.pop("awaiting", None)
        else:
            await update.message.reply_text(get_text(lang, 'invalid_card'))
    elif context.user_data.get("awaiting") == "deal_amount":
        if re.match(r"^\d+(\.\d{1,2})?$", text):
            context.user_data["deal_amount"] = text
            keyboard = [[InlineKeyboardButton(get_text(lang, 'back_to_menu_button'), callback_data="back_to_menu")]]
            reply_markup = InlineKeyboardMarkup(keyboard)
            await update.message.reply_text(
                get_text(lang, 'deal_description_caption'),
                reply_markup=reply_markup,
                parse_mode=ParseMode.HTML
            )
            context.user_data["awaiting"] = "deal_description"
        else:
            await update.message.reply_text(get_text(lang, 'invalid_amount'))
    elif context.user_data.get("awaiting") == "deal_description":
        deal_id = str(uuid.uuid4()).replace('-', '')
        currency = context.user_data.get("deal_currency")
        amount = context.user_data.get("deal_amount")
        description = text.strip() if text.strip() and text != "0" else "Описание отсутствует" if lang == 'ru' else "Description missing"
        description = ''.join(c for c in description if c.isprintable() or c in '\n\t') or ("Описание отсутствует" if lang == 'ru' else "Description missing")
        seller_username = escape_html(update.effective_user.username or "Unknown", is_username=True)
        if user_id not in deals:
            deals[user_id] = []
        deals[user_id].append({
            "deal_id": deal_id,
            "currency": currency,
            "amount": amount,
            "description": description,
            "seller_username": seller_username,
            "seller_chat_id": chat_id
        })
        save_deals(deals)
        link = f"https://t.me/{BOT_USERNAME.lstrip('@')}?start={deal_id}"
        keyboard = [[InlineKeyboardButton(get_text(lang, 'back_to_menu_button'), callback_data="back_to_menu")]]
        reply_markup = InlineKeyboardMarkup(keyboard)
        caption = get_text(lang, 'deal_created', amount=amount, currency=currency, description=description, link=link)
        if check_image_file(image_path):
            try:
                with open(image_path, "rb") as photo:
                    await update.message.reply_photo(
                        photo=photo,
                        caption=caption,
                        reply_markup=reply_markup,
                        parse_mode=ParseMode.HTML
                    )
            except TelegramError as e:
                logger.error(f"Error sending deal creation photo: {e}")
                await update.message.reply_text(caption, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
        else:
            await update.message.reply_text(caption, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
        context.user_data.pop("awaiting", None)
        context.user_data.pop("deal_currency", None)
        context.user_data.pop("deal_amount", None)
    elif context.user_data.get("awaiting") == "add_admin_id":
        if re.match(r"^\d+$", text):
            new_admin_id = text
            admins = load_admins()
            if new_admin_id == str(ADMIN_ID):
                caption = get_text('ru', 'add_admin_main')
            elif new_admin_id in admins:
                caption = get_text('ru', 'add_admin_exists')
            else:
                try:
                    user = await context.bot.get_chat(new_admin_id)
                    username = escape_html(user.username or "Unknown", is_username=True)
                    admins[new_admin_id] = {"username": username}
                    save_admins(admins)
                    caption = get_text('ru', 'add_admin_success', username=username)
                except TelegramError as e:
                    logger.error(f"Error fetching user {new_admin_id}: {e}")
                    caption = get_text('ru', 'add_admin_error')
            keyboard = [[InlineKeyboardButton(get_text('ru', 'admin_menu_button'), callback_data="admin_menu")]]
            reply_markup = InlineKeyboardMarkup(keyboard)
            if check_image_file(image_path):
                try:
                    with open(image_path, "rb") as photo:
                        await update.message.reply_photo(
                            photo=photo,
                            caption=caption,
                            reply_markup=reply_markup,
                            parse_mode=ParseMode.HTML
                        )
                except TelegramError as e:
                    logger.error(f"Error sending add_admin photo: {e}")
                    await update.message.reply_text(caption, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
            else:
                await update.message.reply_text(caption, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
            context.user_data.pop("awaiting", None)
        else:
            await update.message.reply_text(get_text('ru', 'invalid_user_id'))
    elif context.user_data.get("awaiting") == "broadcast_text":
        context.user_data["broadcast_message"] = text
        keyboard = [
            [InlineKeyboardButton(get_text('ru', 'send_button'), callback_data="confirm_broadcast")],
            [InlineKeyboardButton(get_text('ru', 'admin_menu_button'), callback_data="admin_menu")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        caption = get_text('ru', 'broadcast_confirm', text=escape_html(text))
        if check_image_file(image_path):
            try:
                with open(image_path, "rb") as photo:
                    await update.message.reply_photo(
                        photo=photo,
                        caption=caption,
                        reply_markup=reply_markup,
                        parse_mode=ParseMode.HTML
                    )
            except TelegramError as e:
                logger.error(f"Error sending broadcast confirmation photo: {e}")
                await update.message.reply_text(caption, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
        else:
            await update.message.reply_text(caption, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
        context.user_data["awaiting"] = None
    elif context.user_data.get("awaiting") == "broadcast_custom_photo":
        if update.message.photo:
            context.user_data["broadcast_photo_id"] = update.message.photo[-1].file_id
            context.user_data["broadcast_message"] = update.message.caption or ""
            keyboard = [
                [InlineKeyboardButton(get_text('ru', 'send_button'), callback_data="confirm_broadcast")],
                [InlineKeyboardButton(get_text('ru', 'admin_menu_button'), callback_data="admin_menu")]
            ]
            reply_markup = InlineKeyboardMarkup(keyboard)
            caption = get_text('ru', 'broadcast_confirm_with_photo', text=escape_html(context.user_data["broadcast_message"]))
            if check_image_file(image_path):
                try:
                    with open(image_path, "rb") as photo:
                        await update.message.reply_photo(
                            photo=photo,
                            caption=caption,
                            reply_markup=reply_markup,
                            parse_mode=ParseMode.HTML
                        )
                except TelegramError as e:
                    logger.error(f"Error sending broadcast custom confirm photo: {e}")
                    await update.message.reply_text(caption, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
            else:
                await update.message.reply_text(caption, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
            context.user_data["awaiting"] = None
        else:
            await update.message.reply_text(get_text('ru', 'send_custom_photo'))
    elif context.user_data.get("awaiting") == "fake_deals_user_id":
        if re.match(r"^\d+$", text):
            context.user_data["fake_deals_user_id"] = text
            keyboard = [[InlineKeyboardButton(get_text('ru', 'admin_menu_button'), callback_data="admin_menu")]]
            reply_markup = InlineKeyboardMarkup(keyboard)
            caption = get_text('ru', 'fake_deals_amount')
            if check_image_file(image_path):
                try:
                    with open(image_path, "rb") as photo:
                        await update.message.reply_photo(
                            photo=photo,
                            caption=caption,
                            reply_markup=reply_markup,
                            parse_mode=ParseMode.HTML
                        )
                except TelegramError as e:
                    logger.error(f"Error sending fake_deals_amount photo: {e}")
                    await update.message.reply_text(caption, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
            else:
                await update.message.reply_text(caption, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
            context.user_data["awaiting"] = "fake_deals_amount"
        else:
            await update.message.reply_text(get_text('ru', 'invalid_user_id'))
    elif context.user_data.get("awaiting") == "fake_deals_amount":
        if re.match(r"^\d+$", text):
            fake_user_id = context.user_data.get("fake_deals_user_id")
            amount = int(text)
            user_stats = load_user_stats()
            if fake_user_id not in user_stats:
                user_stats[fake_user_id] = {"successful_deals": 0, "balances": {"TON": 0, "XTR": 0, "RUB": 0}}
            user_stats[fake_user_id]["successful_deals"] += amount
            save_user_stats(user_stats)
            caption = get_text('ru', 'fake_deals_success')
            keyboard = [[InlineKeyboardButton(get_text('ru', 'admin_menu_button'), callback_data="admin_menu")]]
            reply_markup = InlineKeyboardMarkup(keyboard)
            if check_image_file(image_path):
                try:
                    with open(image_path, "rb") as photo:
                        await update.message.reply_photo(
                            photo=photo,
                            caption=caption,
                            reply_markup=reply_markup,
                            parse_mode=ParseMode.HTML
                        )
                except TelegramError as e:
                    logger.error(f"Error sending fake_deals success photo: {e}")
                    await update.message.reply_text(caption, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
            else:
                await update.message.reply_text(caption, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
            context.user_data.pop("fake_deals_user_id", None)
            context.user_data.pop("awaiting", None)
        else:
            await update.message.reply_text(get_text('ru', 'invalid_deals_amount'))
    elif context.user_data.get("awaiting") == "fake_balance_user_id":
        if re.match(r"^\d+$", text):
            context.user_data["fake_balance_user_id"] = text
            keyboard = [
                [InlineKeyboardButton(get_text('ru', 'currency_ton_button'), callback_data="currency_TON")],
                [InlineKeyboardButton(get_text('ru', 'currency_xtr_button'), callback_data="currency_XTR")],
                [InlineKeyboardButton(get_text('ru', 'currency_rub_button'), callback_data="currency_RUB")],
                [InlineKeyboardButton(get_text('ru', 'admin_menu_button'), callback_data="admin_menu")]
            ]
            reply_markup = InlineKeyboardMarkup(keyboard)
            caption = get_text('ru', 'select_currency_caption')
            if check_image_file(image_path):
                try:
                    with open(image_path, "rb") as photo:
                        await update.message.reply_photo(
                            photo=photo,
                            caption=caption,
                            reply_markup=reply_markup,
                            parse_mode=ParseMode.HTML
                        )
                except TelegramError as e:
                    logger.error(f"Error sending fake_balance currency photo: {e}")
                    await update.message.reply_text(caption, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
            else:
                await update.message.reply_text(caption, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
            context.user_data["awaiting"] = None
        else:
            await update.message.reply_text(get_text('ru', 'invalid_user_id'))
    elif context.user_data.get("awaiting") == "fake_balance_amount":
        if re.match(r"^\d+(\.\d{1,2})?$", text):
            context.user_data["fake_balance_amount"] = text
            uid = context.user_data.get("fake_balance_user_id")
            currency = context.user_data.get("fake_balance_currency")
            caption = get_text('ru', 'fake_balance_confirm', user_id=uid, currency=currency, amount=text)
            keyboard = [
                [InlineKeyboardButton(get_text('ru', 'confirm_button'), callback_data="confirm_fake_balance")],
                [InlineKeyboardButton(get_text('ru', 'admin_menu_button'), callback_data="admin_menu")]
            ]
            reply_markup = InlineKeyboardMarkup(keyboard)
            if check_image_file(image_path):
                try:
                    with open(image_path, "rb") as photo:
                        await update.message.reply_photo(
                            photo=photo,
                            caption=caption,
                            reply_markup=reply_markup,
                            parse_mode=ParseMode.HTML
                        )
                except TelegramError as e:
                    logger.error(f"Error sending fake_balance confirm photo: {e}")
                    await update.message.reply_text(caption, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
            else:
                await update.message.reply_text(caption, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
            context.user_data["awaiting"] = None
        else:
            await update.message.reply_text(get_text('ru', 'invalid_balance_amount'))

# Main function to run the bot
def main():
    application = Application.builder().token(BOT_TOKEN).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("admin", admin))
    application.add_handler(CallbackQueryHandler(button_callback))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    application.add_handler(MessageHandler(filters.PHOTO, handle_message))
    application.add_error_handler(error_handler)
    application.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    import asyncio
    asyncio.run(main())