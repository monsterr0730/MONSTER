#!/usr/bin/env python3
import telebot
import os
import json
import time
import random
import string
import threading
from datetime import datetime, timedelta
from pymongo import MongoClient
from functools import lru_cache
from concurrent.futures import ThreadPoolExecutor

# =============== THREAD POOL ===============
executor = ThreadPoolExecutor(max_workers=30)

# =============== MONGODB ===============
MONGO_URI = "mongodb+srv://mohitrao83076_db_user:LugF1xwlenkWRE1F@monster.ydmmckl.mongodb.net/?retryWrites=true&w=majority&appName=MONSTER"

client = MongoClient(MONGO_URI, 
                     serverSelectionTimeoutMS=5000,
                     connectTimeoutMS=5000,
                     socketTimeoutMS=5000,
                     maxPoolSize=150,
                     minPoolSize=30)

try:
    client.admin.command('ping')
    print("✅ MongoDB Connected!")
except Exception as e:
    print(f"❌ MongoDB Connection Failed: {e}")
    exit(1)

db = client["reseller_bot"]

# Collections
users_collection = db["users"]
keys_collection = db["keys"]
sold_collection = db["sold"]
transactions_collection = db["transactions"]

# Indexes
users_collection.create_index("_id")
users_collection.create_index("is_reseller")
keys_collection.create_index([("loader", 1), ("duration", 1), ("used", 1)])
sold_collection.create_index([("loader", 1), ("duration", 1)])
transactions_collection.create_index("user_id")

print("✅ Collections Ready!")

# =============== CONFIGURATION ===============
BOT_TOKEN = "8032697667:AAEjAKUC9rWQQrDYI_aXdp02HXvLq_qn7Gk"

# Main Owners
OWNER_IDS = [7192516189, 8245008546]

# 9 LOADERS with fancy names
LOADERS = {
    "1": {"name": "𝗭𝗧𝗥𝗫 𝗟𝗢𝗔𝗗𝗘𝗥", "emoji": "⚡", "color": "🔴"},
    "2": {"name": "𝗞𝗜𝗡𝗚 𝗖𝗛𝗘𝗔𝗧", "emoji": "👑", "color": "🟡"},
    "3": {"name": "𝗣𝗛𝗔𝗡𝗧𝗢𝗠 𝗦𝗘𝗥𝗩𝗘𝗥", "emoji": "👻", "color": "🔵"},
    "4": {"name": "𝗧𝗪𝗢𝟵𝟱 𝗟𝗢𝗔𝗗𝗘𝗥", "emoji": "🔥", "color": "🟠"},
    "5": {"name": "𝗞𝗜𝗡𝗚 𝗔𝗡𝗗𝗥𝗢𝗜𝗗", "emoji": "🤖", "color": "🟢"},
    "6": {"name": "𝗕𝗛𝗔𝗚𝗔𝗪𝗔 𝗟𝗢𝗔𝗗𝗘𝗥", "emoji": "🟠", "color": "🟧"},
    "7": {"name": "𝗫𝗦𝗜𝗟𝗘𝗡𝗧", "emoji": "🔇", "color": "⚪"},
    "8": {"name": "𝗗𝗘𝗙𝗜𝗡𝗘", "emoji": "📐", "color": "🟣"},
    "9": {"name": "𝗫𝗦𝗜𝗟𝗘𝗡𝗧 𝗠𝗢𝗗", "emoji": "🎭", "color": "🌈"}
}

# Prices for each loader (same prices for all)
KEY_PRICES_BASE = {
    "2h": {"price": 10, "display": "𝟮 𝗛𝗼𝘂𝗿𝘀", "hours": 2},
    "5h": {"price": 20, "display": "𝟱 𝗛𝗼𝘂𝗿𝘀", "hours": 5},
    "12h": {"price": 35, "display": "𝟭𝟮 𝗛𝗼𝘂𝗿𝘀", "hours": 12},
    "1d": {"price": 70, "display": "𝟭 𝗗𝗮𝘆", "hours": 24},
    "3d": {"price": 175, "display": "𝟯 𝗗𝗮𝘆𝘀", "hours": 72},
    "7d": {"price": 270, "display": "𝟳 𝗗𝗮𝘆𝘀", "hours": 168},
    "15d": {"price": 500, "display": "𝟭𝟱 𝗗𝗮𝘆𝘀", "hours": 360},
    "30d": {"price": 980, "display": "𝟯𝟬 𝗗𝗮𝘆𝘀", "hours": 720},
    "60d": {"price": 1820, "display": "𝟲𝟬 𝗗𝗮𝘆𝘀", "hours": 1440}
}

# Create price dict for each loader
KEY_PRICES = {}
for loader_id in LOADERS:
    KEY_PRICES[loader_id] = KEY_PRICES_BASE.copy()

DURATIONS = ["2h", "5h", "12h", "1d", "3d", "7d", "15d", "30d", "60d"]

# Cache for stock
stock_cache = {}
stock_cache_time = 0
stock_cache_lock = threading.Lock()

# Folders
KEYS_FOLDER = "keys"
SOLD_FOLDER = "sold_logs"

for folder in [KEYS_FOLDER, SOLD_FOLDER]:
    os.makedirs(folder, exist_ok=True)

for loader_id in LOADERS:
    for dur in DURATIONS:
        os.makedirs(os.path.join(KEYS_FOLDER, loader_id, dur), exist_ok=True)
        os.makedirs(os.path.join(SOLD_FOLDER, loader_id, dur), exist_ok=True)

bot = telebot.TeleBot(BOT_TOKEN, num_threads=100)

# =============== HELPER FUNCTIONS ===============

def is_owner(user_id):
    return int(user_id) in OWNER_IDS

def is_reseller(user_id):
    try:
        user = users_collection.find_one({"_id": str(user_id)})
        if not user:
            return False
        return user.get("is_reseller", False)
    except:
        return False

def get_user_balance(user_id):
    try:
        if is_reseller(str(user_id)) or is_owner(user_id):
            return float('inf')
        
        user = users_collection.find_one({"_id": str(user_id)})
        if not user:
            user_data = {
                "_id": str(user_id),
                "balance": 0,
                "total_spent": 0,
                "keys": [],
                "is_reseller": False,
                "created_at": datetime.now().isoformat()
            }
            users_collection.insert_one(user_data)
            return 0
        return user.get("balance", 0)
    except Exception as e:
        print(f"Error: {e}")
        return 0

def update_user_balance(user_id, amount, reason, admin_id=None):
    try:
        user_id = str(user_id)
        
        if is_reseller(user_id) or is_owner(user_id):
            return float('inf')
        
        user = users_collection.find_one({"_id": user_id})
        
        if not user:
            new_balance = amount if amount > 0 else 0
            user_data = {
                "_id": user_id,
                "balance": new_balance,
                "total_spent": 0 if amount > 0 else abs(amount),
                "keys": [],
                "is_reseller": False,
                "created_at": datetime.now().isoformat(),
                "transactions": [{
                    "amount": amount,
                    "reason": reason,
                    "time": datetime.now().isoformat(),
                    "admin_id": str(admin_id) if admin_id else None
                }]
            }
            users_collection.insert_one(user_data)
            return new_balance
        
        current_balance = user.get("balance", 0)
        new_balance = current_balance + amount
        
        if new_balance < 0:
            return current_balance
        
        users_collection.update_one(
            {"_id": user_id},
            {
                "$set": {
                    "balance": new_balance,
                    "total_spent": user.get("total_spent", 0) + (abs(amount) if amount < 0 else 0)
                },
                "$push": {
                    "transactions": {
                        "amount": amount,
                        "reason": reason,
                        "time": datetime.now().isoformat(),
                        "admin_id": str(admin_id) if admin_id else None
                    }
                }
            }
        )
        
        transactions_collection.insert_one({
            "user_id": user_id,
            "amount": amount,
            "reason": reason,
            "time": datetime.now().isoformat(),
            "admin_id": str(admin_id) if admin_id else None
        })
        
        return new_balance
        
    except Exception as e:
        print(f"Error: {e}")
        return 0

def get_cached_stock(loader_id=None):
    global stock_cache, stock_cache_time
    
    with stock_cache_lock:
        current_time = time.time()
        if current_time - stock_cache_time > 30:
            try:
                stock_cache = {}
                for lid in LOADERS:
                    stock_cache[lid] = {dur: 0 for dur in DURATIONS}
                    for dur in DURATIONS:
                        count = keys_collection.count_documents({
                            "loader": lid, 
                            "duration": dur, 
                            "used": False
                        })
                        stock_cache[lid][dur] = count
                stock_cache_time = current_time
            except Exception as e:
                print(f"Cache error: {e}")
        
        if loader_id:
            return stock_cache.get(loader_id, {dur: 0 for dur in DURATIONS})
        return stock_cache

def get_and_delete_key(loader_id, duration):
    try:
        key_doc = keys_collection.find_one_and_update(
            {"loader": loader_id, "duration": duration, "used": False},
            {"$set": {
                "used": True,
                "used_at": datetime.now().isoformat()
            }},
            sort=[("added_at", 1)]
        )
        
        if not key_doc:
            return None
        
        key = key_doc["key"]
        
        sold_collection.insert_one({
            "key": key,
            "loader": loader_id,
            "loader_name": LOADERS[loader_id]["name"],
            "duration": duration,
            "sold_at": datetime.now().isoformat(),
            "price": KEY_PRICES[loader_id][duration]["price"]
        })
        
        # Clear cache
        global stock_cache_time
        stock_cache_time = 0
        
        return key
        
    except Exception as e:
        print(f"Error: {e}")
        return None

def add_key_to_user(user_id, loader_id, key, duration):
    try:
        expiry = datetime.now() + timedelta(hours=KEY_PRICES[loader_id][duration]["hours"])
        users_collection.update_one(
            {"_id": str(user_id)},
            {"$push": {"keys": {
                "loader": loader_id,
                "loader_name": LOADERS[loader_id]["name"],
                "key": key,
                "duration": duration,
                "display": KEY_PRICES[loader_id][duration]["display"],
                "purchased_at": datetime.now().isoformat(),
                "expires_at": expiry.isoformat(),
                "status": "active"
            }}}
        )
        return True
    except Exception as e:
        print(f"Error: {e}")
        return False

def upload_keys_to_db(loader_id, duration, keys_list):
    try:
        keys_to_insert = []
        for key in keys_list:
            key = key.strip()
            if key:
                keys_to_insert.append({
                    "key": key,
                    "loader": loader_id,
                    "loader_name": LOADERS[loader_id]["name"],
                    "duration": duration,
                    "added_at": datetime.now().isoformat(),
                    "used": False
                })
        
        if keys_to_insert:
            keys_collection.insert_many(keys_to_insert, ordered=False)
            
            # Save to folder backup
            folder_path = os.path.join(KEYS_FOLDER, loader_id, duration)
            for key in keys_list:
                if key:
                    key_file = os.path.join(folder_path, f"{key}.txt")
                    with open(key_file, "w") as f:
                        f.write(key)
            
            # Clear cache
            global stock_cache_time
            stock_cache_time = 0
        
        return len(keys_to_insert)
    except Exception as e:
        print(f"Error: {e}")
        return 0

def make_reseller(user_id, created_by=None):
    try:
        users_collection.update_one(
            {"_id": str(user_id)},
            {"$set": {
                "is_reseller": True,
                "balance": float('inf'),
                "created_by": str(created_by) if created_by else None
            }},
            upsert=True
        )
        return True
    except Exception as e:
        print(f"Error: {e}")
        return False

def sync_keys_from_mongodb():
    print("🔄 Syncing keys from MongoDB...")
    try:
        # Clear folders
        for loader_id in LOADERS:
            for dur in DURATIONS:
                folder = os.path.join(KEYS_FOLDER, loader_id, dur)
                if os.path.exists(folder):
                    for f in os.listdir(folder):
                        os.remove(os.path.join(folder, f))
        
        # Get all unused keys
        unused_keys = keys_collection.find({"used": False})
        count = 0
        
        for key_data in unused_keys:
            loader_id = key_data["loader"]
            duration = key_data["duration"]
            key = key_data["key"]
            folder = os.path.join(KEYS_FOLDER, loader_id, duration)
            os.makedirs(folder, exist_ok=True)
            key_file = os.path.join(folder, f"{key}.txt")
            with open(key_file, "w") as f:
                f.write(key)
            count += 1
        
        print(f"✅ Synced {count} keys")
        return count
    except Exception as e:
        print(f"Error: {e}")
        return 0

# =============== BOT COMMANDS ===============

@bot.message_handler(commands=['start'])
def start(m):
    uid = str(m.chat.id)
    
    def handle_start():
        try:
            balance = get_user_balance(uid)
            is_reseller_user = is_reseller(uid)
            
            if balance <= 0 and not is_reseller_user and not is_owner(uid):
                bot.send_message(m.chat.id, 
                    f"❌ **𝗔𝗖𝗖𝗘𝗦𝗦 𝗗𝗘𝗡𝗜𝗘𝗗** ❌\n\n"
                    f"━━━━━━━━━━━━━━━━━━━\n"
                    f"💢 𝗬𝗼𝘂 𝗱𝗼𝗻'𝘁 𝗵𝗮𝘃𝗲 𝗮𝗻𝘆 𝗯𝗮𝗹𝗮𝗻𝗰𝗲\n"
                    f"━━━━━━━━━━━━━━━━━━━\n\n"
                    f"📞 𝗖𝗼𝗻𝘁𝗮𝗰𝘁 𝗮𝗱𝗺𝗶𝗻 𝘁𝗼 𝗮𝗱𝗱 𝗯𝗮𝗹𝗮𝗻𝗰𝗲", 
                    parse_mode="Markdown")
                return
            
            # Create loader selection keyboard - 3 rows of 3 buttons each
            keyboard = []
            row = []
            for i, (loader_id, loader_info) in enumerate(LOADERS.items(), 1):
                btn_text = f"{loader_info['emoji']} {loader_info['name']}"
                row.append(telebot.types.InlineKeyboardButton(btn_text, callback_data=f"loader_{loader_id}"))
                if i % 3 == 0:
                    keyboard.append(row)
                    row = []
            if row:
                keyboard.append(row)
            
            # Action buttons
            keyboard.append([
                telebot.types.InlineKeyboardButton("💰 𝗕𝗔𝗟𝗔𝗡𝗖𝗘", callback_data="my_balance"),
                telebot.types.InlineKeyboardButton("🔑 𝗠𝗬 𝗞𝗘𝗬𝗦", callback_data="my_keys")
            ])
            
            if is_owner(uid) or is_reseller_user:
                keyboard.append([telebot.types.InlineKeyboardButton("👑 𝗔𝗗𝗠𝗜𝗡 𝗣𝗔𝗡𝗘𝗟", callback_data="admin_panel")])
            
            reply_markup = telebot.types.InlineKeyboardMarkup(keyboard)
            
            balance_text = "𝗨𝗡𝗟𝗜𝗠𝗜𝗧𝗘𝗗 💰" if balance == float('inf') else f"₹{balance}"
            
            msg = (
                f"✨ **𝗠𝗨𝗟𝗧𝗜 𝗖𝗛𝗘𝗔𝗧 𝗟𝗢𝗔𝗗𝗘𝗥𝗦** ✨\n\n"
                f"━━━━━━━━━━━━━━━━━━━\n"
                f"💎 **𝗬𝗢𝗨𝗥 𝗕𝗔𝗟𝗔𝗡𝗖𝗘** : `{balance_text}`\n"
                f"━━━━━━━━━━━━━━━━━━━\n\n"
                f"🎯 **𝗦𝗘𝗟𝗘𝗖𝗧 𝗬𝗢𝗨𝗥 𝗟𝗢𝗔𝗗𝗘𝗥**\n\n"
                f"⚡ 𝗭𝗧𝗥𝗫 𝗟𝗢𝗔𝗗𝗘𝗥 | 👑 𝗞𝗜𝗡𝗚 𝗖𝗛𝗘𝗔𝗧\n"
                f"👻 𝗣𝗛𝗔𝗡𝗧𝗢𝗠 𝗦𝗘𝗥𝗩𝗘𝗥 | 🔥 𝗧𝗪𝗢𝟵𝟱 𝗟𝗢𝗔𝗗𝗘𝗥\n"
                f"🤖 𝗞𝗜𝗡𝗚 𝗔𝗡𝗗𝗥𝗢𝗜𝗗 | 🟠 𝗕𝗛𝗔𝗚𝗔𝗪𝗔 𝗟𝗢𝗔𝗗𝗘𝗥\n"
                f"🔇 𝗫𝗦𝗜𝗟𝗘𝗡𝗧 | 📐 𝗗𝗘𝗙𝗜𝗡𝗘 | 🎭 𝗫𝗦𝗜𝗟𝗘𝗡𝗧 𝗠𝗢𝗗\n\n"
                f"⬇️ **𝗖𝗟𝗜𝗖𝗞 𝗢𝗡 𝗬𝗢𝗨𝗥 𝗟𝗢𝗔𝗗𝗘𝗥** ⬇️"
            )
            
            bot.send_message(m.chat.id, msg, reply_markup=reply_markup, parse_mode="Markdown")
        except Exception as e:
            print(f"Error: {e}")
    
    executor.submit(handle_start)

# Rest of the callback handler (similar to before but with 9 loaders)
@bot.callback_query_handler(func=lambda call: True)
def callback(call):
    data = call.data
    
    # Loader selection
    if data.startswith("loader_"):
        loader_id = data.replace("loader_", "")
        user_id = str(call.from_user.id)
        
        def show_loader_plans():
            try:
                balance = get_user_balance(user_id)
                
                if balance <= 0 and balance != float('inf') and not is_reseller(user_id) and not is_owner(user_id):
                    bot.answer_callback_query(call.id, "No balance!")
                    return
                
                # Create plans keyboard
                keyboard = []
                stock = get_cached_stock(loader_id)
                
                for dur in DURATIONS:
                    price = KEY_PRICES[loader_id][dur]["price"]
                    stock_count = stock[dur]
                    
                    if stock_count > 0:
                        status = "✅"
                    else:
                        status = "❌"
                    
                    btn_text = f"{status} {KEY_PRICES[loader_id][dur]['display']} - ₹{price} [{stock_count} 𝗹𝗲𝗳𝘁]"
                    keyboard.append([telebot.types.InlineKeyboardButton(btn_text, callback_data=f"buy_{loader_id}_{dur}")])
                
                keyboard.append([telebot.types.InlineKeyboardButton("🔙 𝗕𝗔𝗖𝗞", callback_data="back_to_loaders")])
                
                reply_markup = telebot.types.InlineKeyboardMarkup(keyboard)
                
                balance_text = "𝗨𝗡𝗟𝗜𝗠𝗜𝗧𝗘𝗗 💰" if balance == float('inf') else f"₹{balance}"
                
                msg = (
                    f"🌟 **{LOADERS[loader_id]['name']}** 🌟\n\n"
                    f"━━━━━━━━━━━━━━━━━━━\n"
                    f"💎 **𝗬𝗢𝗨𝗥 𝗕𝗔𝗟𝗔𝗡𝗖𝗘** : `{balance_text}`\n"
                    f"━━━━━━━━━━━━━━━━━━━\n\n"
                    f"📦 **𝗔𝗩𝗔𝗜𝗟𝗔𝗕𝗟𝗘 𝗣𝗟𝗔𝗡𝗦**\n\n"
                    f"⬇️ **𝗖𝗟𝗜𝗖𝗞 𝗧𝗢 𝗕𝗨𝗬** ⬇️"
                )
                
                bot.edit_message_text(msg, call.message.chat.id, call.message.message_id, 
                                    reply_markup=reply_markup, parse_mode="Markdown")
                bot.answer_callback_query(call.id)
            except Exception as e:
                print(f"Error: {e}")
        
        executor.submit(show_loader_plans)
    
    # Back to loaders
    elif data == "back_to_loaders":
        user_id = str(call.from_user.id)
        balance = get_user_balance(user_id)
        is_reseller_user = is_reseller(user_id)
        
        keyboard = []
        row = []
        for i, (loader_id, loader_info) in enumerate(LOADERS.items(), 1):
            btn_text = f"{loader_info['emoji']} {loader_info['name']}"
            row.append(telebot.types.InlineKeyboardButton(btn_text, callback_data=f"loader_{loader_id}"))
            if i % 3 == 0:
                keyboard.append(row)
                row = []
        if row:
            keyboard.append(row)
        
        keyboard.append([
            telebot.types.InlineKeyboardButton("💰 𝗕𝗔𝗟𝗔𝗡𝗖𝗘", callback_data="my_balance"),
            telebot.types.InlineKeyboardButton("🔑 𝗠𝗬 𝗞𝗘𝗬𝗦", callback_data="my_keys")
        ])
        
        if is_owner(user_id) or is_reseller_user:
            keyboard.append([telebot.types.InlineKeyboardButton("👑 𝗔𝗗𝗠𝗜𝗡 𝗣𝗔𝗡𝗘𝗟", callback_data="admin_panel")])
        
        reply_markup = telebot.types.InlineKeyboardMarkup(keyboard)
        
        balance_text = "𝗨𝗡𝗟𝗜𝗠𝗜𝗧𝗘𝗗 💰" if balance == float('inf') else f"₹{balance}"
        
        msg = (
            f"✨ **𝗠𝗨𝗟𝗧𝗜 𝗖𝗛𝗘𝗔𝗧 𝗟𝗢𝗔𝗗𝗘𝗥𝗦** ✨\n\n"
            f"━━━━━━━━━━━━━━━━━━━\n"
            f"💎 **𝗬𝗢𝗨𝗥 𝗕𝗔𝗟𝗔𝗡𝗖𝗘** : `{balance_text}`\n"
            f"━━━━━━━━━━━━━━━━━━━\n\n"
            f"🎯 **𝗦𝗘𝗟𝗘𝗖𝗧 𝗬𝗢𝗨𝗥 𝗟𝗢𝗔𝗗𝗘𝗥**\n\n"
            f"⚡ 𝗭𝗧𝗥𝗫 𝗟𝗢𝗔𝗗𝗘𝗥 | 👑 𝗞𝗜𝗡𝗚 𝗖𝗛𝗘𝗔𝗧\n"
            f"👻 𝗣𝗛𝗔𝗡𝗧𝗢𝗠 𝗦𝗘𝗥𝗩𝗘𝗥 | 🔥 𝗧𝗪𝗢𝟵𝟱 𝗟𝗢𝗔𝗗𝗘𝗥\n"
            f"🤖 𝗞𝗜𝗡𝗚 𝗔𝗡𝗗𝗥𝗢𝗜𝗗 | 🟠 𝗕𝗛𝗔𝗚𝗔𝗪𝗔 𝗟𝗢𝗔𝗗𝗘𝗥\n"
            f"🔇 𝗫𝗦𝗜𝗟𝗘𝗡𝗧 | 📐 𝗗𝗘𝗙𝗜𝗡𝗘 | 🎭 𝗫𝗦𝗜𝗟𝗘𝗡𝗧 𝗠𝗢𝗗\n\n"
            f"⬇️ **𝗖𝗟𝗜𝗖𝗞 𝗢𝗡 𝗬𝗢𝗨𝗥 𝗟𝗢𝗔𝗗𝗘𝗥** ⬇️"
        )
        
        bot.edit_message_text(msg, call.message.chat.id, call.message.message_id, 
                            reply_markup=reply_markup, parse_mode="Markdown")
        bot.answer_callback_query(call.id)
    
    # Buy key
    elif data.startswith("buy_"):
        parts = data.split("_")
        if len(parts) == 3:
            loader_id = parts[1]
            duration = parts[2]
            user_id = str(call.from_user.id)
            
            def handle_buy():
                try:
                    balance = get_user_balance(user_id)
                    
                    if balance <= 0 and balance != float('inf'):
                        bot.answer_callback_query(call.id, "No balance!")
                        return
                    
                    stock = get_cached_stock(loader_id)[duration]
                    if stock == 0:
                        bot.answer_callback_query(call.id, "Out of stock!")
                        return
                    
                    price = KEY_PRICES[loader_id][duration]["price"]
                    
                    if balance != float('inf') and balance < price:
                        bot.answer_callback_query(call.id, f"Insufficient! Need ₹{price}")
                        return
                    
                    # Get key
                    key = get_and_delete_key(loader_id, duration)
                    if not key:
                        bot.send_message(call.message.chat.id, "❌ No key available!")
                        return
                    
                    # Deduct balance
                    if balance != float('inf'):
                        update_user_balance(user_id, -price, f"purchase_{loader_id}_{duration}")
                        new_balance = get_user_balance(user_id)
                        balance_text = f"₹{new_balance}"
                    else:
                        balance_text = "𝗨𝗡𝗟𝗜𝗠𝗜𝗧𝗘𝗗 💰"
                    
                    # Add to user's keys
                    add_key_to_user(user_id, loader_id, key, duration)
                    
                    msg = (
                        f"✅ **𝗞𝗘𝗬 𝗗𝗘𝗟𝗜𝗩𝗘𝗥𝗘𝗗** ✅\n\n"
                        f"━━━━━━━━━━━━━━━━━━━\n"
                        f"📦 **𝗟𝗼𝗮𝗱𝗲𝗿** : {LOADERS[loader_id]['name']}\n"
                        f"🔑 **𝗞𝗲𝘆** : `{key}`\n"
                        f"⏱️ **𝗗𝘂𝗿𝗮𝘁𝗶𝗼𝗻** : {KEY_PRICES[loader_id][duration]['display']}\n"
                        f"💰 **𝗣𝗿𝗶𝗰𝗲** : ₹{price}\n"
                        f"💵 **𝗕𝗮𝗹𝗮𝗻𝗰𝗲** : {balance_text}\n"
                        f"━━━━━━━━━━━━━━━━━━━\n\n"
                        f"🔥 **𝗛𝗮𝗽𝗽𝘆 𝗛𝗮𝗰𝗸𝗶𝗻𝗴!** 🔥"
                    )
                    
                    bot.send_message(call.message.chat.id, msg, parse_mode="Markdown")
                    bot.answer_callback_query(call.id, "✅ Key Delivered!")
                except Exception as e:
                    print(f"Error: {e}")
                    bot.answer_callback_query(call.id, "Error!")
            
            executor.submit(handle_buy)
    
    # My balance
    elif data == "my_balance":
        user_id = str(call.from_user.id)
        balance = get_user_balance(user_id)
        balance_text = "𝗨𝗡𝗟𝗜𝗠𝗜𝗧𝗘𝗗 💰" if balance == float('inf') else f"₹{balance}"
        
        msg = (
            f"💰 **𝗬𝗢𝗨𝗥 𝗕𝗔𝗟𝗔𝗡𝗖𝗘** 💰\n\n"
            f"━━━━━━━━━━━━━━━━━━━\n"
            f"💎 **𝗕𝗮𝗹𝗮𝗻𝗰𝗲** : `{balance_text}`\n"
            f"━━━━━━━━━━━━━━━━━━━\n\n"
        )
        
        if balance == float('inf'):
            msg += "👑 **𝗬𝗼𝘂 𝗵𝗮𝘃𝗲 𝘂𝗻𝗹𝗶𝗺𝗶𝘁𝗲𝗱 𝗯𝗮𝗹𝗮𝗻𝗰𝗲!**"
        elif balance > 0:
            msg += "✅ **𝗬𝗼𝘂 𝗵𝗮𝘃𝗲 𝘀𝘂𝗳𝗳𝗶𝗰𝗶𝗲𝗻𝘁 𝗯𝗮𝗹𝗮𝗻𝗰𝗲!**\n🎯 **𝗨𝘀𝗲 /𝘀𝘁𝗮𝗿𝘁 𝘁𝗼 𝗯𝘂𝘆 𝗸𝗲𝘆𝘀!**"
        else:
            msg += "❌ **𝗡𝗼 𝗯𝗮𝗹𝗮𝗻𝗰𝗲!**\n📞 **𝗖𝗼𝗻𝘁𝗮𝗰𝘁 𝗮𝗱𝗺𝗶𝗻!**"
        
        bot.send_message(call.message.chat.id, msg, parse_mode="Markdown")
        bot.answer_callback_query(call.id)
    
    # My keys
    elif data == "my_keys":
        user_id = str(call.from_user.id)
        user = users_collection.find_one({"_id": user_id}, {"keys": 1})
        keys = user.get("keys", []) if user else []
        
        if not keys:
            msg = (
                f"🔑 **𝗬𝗢𝗨𝗥 𝗞𝗘𝗬𝗦** 🔑\n\n"
                f"━━━━━━━━━━━━━━━━━━━\n"
                f"❌ **𝗡𝗼 𝗸𝗲𝘆𝘀 𝗽𝘂𝗿𝗰𝗵𝗮𝘀𝗲𝗱 𝘆𝗲𝘁!**\n"
                f"━━━━━━━━━━━━━━━━━━━\n\n"
                f"🎯 **𝗨𝘀𝗲 /𝘀𝘁𝗮𝗿𝘁 𝘁𝗼 𝗯𝘂𝘆 𝗸𝗲𝘆𝘀!**"
            )
            bot.send_message(call.message.chat.id, msg, parse_mode="Markdown")
        else:
            msg = f"🔑 **𝗬𝗢𝗨𝗥 𝗞𝗘𝗬𝗦** 🔑\n━━━━━━━━━━━━━━━━━━━\n\n"
            for k in keys[:10]:
                msg += f"📦 **{k.get('loader_name', 'Unknown')}**\n"
                msg += f"🔑 `{k['key']}`\n"
                msg += f"⏱️ {k['display']}\n"
                msg += f"📅 𝗘𝘅𝗽𝗶𝗿𝗲𝘀: {k['expires_at'][:10]}\n"
                msg += f"━━━━━━━━━━━━━━━━━━━\n"
            if len(keys) > 10:
                msg += f"\n📊 **𝗧𝗼𝘁𝗮𝗹: {len(keys)} 𝗸𝗲𝘆𝘀** (𝘀𝗵𝗼𝘄𝗶𝗻𝗴 𝟭𝟬)"
            bot.send_message(call.message.chat.id, msg, parse_mode="Markdown")
        bot.answer_callback_query(call.id)
    
    # Admin panel
    elif data == "admin_panel":
        uid = str(call.from_user.id)
        
        if is_owner(uid):
            keyboard = [
                [telebot.types.InlineKeyboardButton("📤 𝗨𝗣𝗟𝗢𝗔𝗗 𝗞𝗘𝗬𝗦", callback_data="upload_keys")],
                [telebot.types.InlineKeyboardButton("📊 𝗖𝗛𝗘𝗖𝗞 𝗦𝗧𝗢𝗖𝗞", callback_data="check_stock")],
                [telebot.types.InlineKeyboardButton("💰 𝗔𝗗𝗗 𝗕𝗔𝗟𝗔𝗡𝗖𝗘", callback_data="add_balance")],
                [telebot.types.InlineKeyboardButton("💸 𝗥𝗘𝗠𝗢𝗩𝗘 𝗕𝗔𝗟𝗔𝗡𝗖𝗘", callback_data="remove_balance")],
                [telebot.types.InlineKeyboardButton("👥 𝗔𝗗𝗗 𝗥𝗘𝗦𝗘𝗟𝗟𝗘𝗥", callback_data="add_reseller")],
                [telebot.types.InlineKeyboardButton("📜 𝗦𝗢𝗟𝗗 𝗞𝗘𝗬𝗦", callback_data="sold_count")],
                [telebot.types.InlineKeyboardButton("📈 𝗦𝗔𝗟𝗘𝗦 𝗥𝗘𝗣𝗢𝗥𝗧", callback_data="sales_report")],
                [telebot.types.InlineKeyboardButton("📢 𝗕𝗥𝗢𝗔𝗗𝗖𝗔𝗦𝗧", callback_data="broadcast_msg")],
                [telebot.types.InlineKeyboardButton("🔄 𝗥𝗘𝗦𝗘𝗧 𝗦𝗧𝗢𝗖𝗞", callback_data="reset_stock")],
                [telebot.types.InlineKeyboardButton("🚪 𝗖𝗟𝗢𝗦𝗘", callback_data="close_panel")]
            ]
        elif is_reseller(uid):
            keyboard = [
                [telebot.types.InlineKeyboardButton("📊 𝗖𝗛𝗘𝗖𝗞 𝗦𝗧𝗢𝗖𝗞", callback_data="check_stock")],
                [telebot.types.InlineKeyboardButton("💰 𝗔𝗗𝗗 𝗕𝗔𝗟𝗔𝗡𝗖𝗘", callback_data="add_balance")],
                [telebot.types.InlineKeyboardButton("💸 𝗥𝗘𝗠𝗢𝗩𝗘 𝗕𝗔𝗟𝗔𝗡𝗖𝗘", callback_data="remove_balance")],
                [telebot.types.InlineKeyboardButton("👥 𝗔𝗗𝗗 𝗥𝗘𝗦𝗘𝗟𝗟𝗘𝗥", callback_data="add_reseller")],
                [telebot.types.InlineKeyboardButton("📈 𝗦𝗔𝗟𝗘𝗦 𝗥𝗘𝗣𝗢𝗥𝗧", callback_data="sales_report")],
                [telebot.types.InlineKeyboardButton("🚪 𝗖𝗟𝗢𝗦𝗘", callback_data="close_panel")]
            ]
        else:
            bot.answer_callback_query(call.id, "Access denied!")
            return
        
        reply_markup = telebot.types.InlineKeyboardMarkup(keyboard)
        
        msg = (
            f"👑 **𝗔𝗗𝗠𝗜𝗡 𝗣𝗔𝗡𝗘𝗟** 👑\n\n"
            f"━━━━━━━━━━━━━━━━━━━\n"
            f"⚡ **𝗦𝗲𝗹𝗲𝗰𝘁 𝗮𝗻 𝗼𝗽𝘁𝗶𝗼𝗻**\n"
            f"━━━━━━━━━━━━━━━━━━━"
        )
        
        bot.edit_message_text(msg, call.message.chat.id, call.message.message_id, 
                            reply_markup=reply_markup, parse_mode="Markdown")
        bot.answer_callback_query(call.id)
    
    # Quick responses for other callbacks (same as before)
    elif data == "upload_keys":
        bot.send_message(call.message.chat.id, 
            "📤 **𝗨𝗣𝗟𝗢𝗔𝗗 𝗞𝗘𝗬𝗦**\n━━━━━━━━━━━━━━━━━━━\n\n"
            "**𝗙𝗼𝗿𝗺𝗮𝘁:**\n`/upload LOADER_NUMBER DURATION KEY1,KEY2,KEY3`\n\n"
            "**𝗟𝗼𝗮𝗱𝗲𝗿𝘀 (𝟭-𝟵):**\n"
            "1=𝗭𝗧𝗥𝗫 | 2=𝗞𝗜𝗡𝗚 | 3=𝗣𝗛𝗔𝗡𝗧𝗢𝗠\n"
            "4=𝗧𝗪𝗢𝟵𝟱 | 5=𝗞𝗜𝗡𝗚 𝗔𝗡𝗗 | 6=𝗕𝗛𝗔𝗚𝗔𝗪𝗔\n"
            "7=𝗫𝗦𝗜𝗟𝗘𝗡𝗧 | 8=𝗗𝗘𝗙𝗜𝗡𝗘 | 9=𝗫𝗦𝗜𝗟𝗘𝗡𝗧 𝗠𝗢𝗗\n\n"
            "**𝗘𝘅𝗮𝗺𝗽𝗹𝗲:**\n`/upload 1 1d ABC123,DEF456`", 
            parse_mode="Markdown")
        bot.answer_callback_query(call.id)
    
    elif data == "check_stock":
        stock = get_cached_stock()
        msg = "📊 **𝗦𝗧𝗢𝗖𝗞 𝗥𝗘𝗣𝗢𝗥𝗧** 📊\n━━━━━━━━━━━━━━━━━━━\n\n"
        for loader_id in LOADERS:
            msg += f"**{LOADERS[loader_id]['name']}:**\n"
            total = 0
            for dur in DURATIONS:
                count = stock[loader_id][dur]
                total += count
                if count > 0:
                    msg += f"  ✅ {KEY_PRICES[loader_id][dur]['display']}: {count}\n"
            if total == 0:
                msg += f"  ❌ 𝗡𝗼 𝗸𝗲𝘆𝘀 𝗮𝘃𝗮𝗶𝗹𝗮𝗯𝗹𝗲\n"
            msg += "━━━━━━━━━━━━━━━━━━━\n"
        bot.send_message(call.message.chat.id, msg, parse_mode="Markdown")
        bot.answer_callback_query(call.id)
    
    elif data == "add_balance":
        bot.send_message(call.message.chat.id, 
            "💰 **𝗔𝗗𝗗 𝗕𝗔𝗟𝗔𝗡𝗖𝗘**\n━━━━━━━━━━━━━━━━━━━\n\n"
            "**𝗙𝗼𝗿𝗺𝗮𝘁:**\n`/add USER_ID AMOUNT`\n\n"
            "**𝗘𝘅𝗮𝗺𝗽𝗹𝗲:**\n`/add 7192516189 500`", 
            parse_mode="Markdown")
        bot.answer_callback_query(call.id)
    
    elif data == "remove_balance":
        bot.send_message(call.message.chat.id, 
            "💸 **𝗥𝗘𝗠𝗢𝗩𝗘 𝗕𝗔𝗟𝗔𝗡𝗖𝗘**\n━━━━━━━━━━━━━━━━━━━\n\n"
            "**𝗙𝗼𝗿𝗺𝗮𝘁:**\n`/remove USER_ID AMOUNT`\n\n"
            "**𝗘𝘅𝗮𝗺𝗽𝗹𝗲:**\n`/remove 7192516189 100`", 
            parse_mode="Markdown")
        bot.answer_callback_query(call.id)
    
    elif data == "add_reseller":
        bot.send_message(call.message.chat.id, 
            "👥 **𝗔𝗗𝗗 𝗥𝗘𝗦𝗘𝗟𝗟𝗘𝗥**\n━━━━━━━━━━━━━━━━━━━\n\n"
            "**𝗙𝗼𝗿𝗺𝗮𝘁:**\n`/addreseller USER_ID`\n\n"
            "**𝗘𝘅𝗮𝗺𝗽𝗹𝗲:**\n`/addreseller 7192516189`", 
            parse_mode="Markdown")
        bot.answer_callback_query(call.id)
    
    elif data == "sold_count":
        msg = "📜 **𝗦𝗢𝗟𝗗 𝗞𝗘𝗬𝗦** 📜\n━━━━━━━━━━━━━━━━━━━\n\n"
        total_sold = 0
        for loader_id in LOADERS:
            msg += f"**{LOADERS[loader_id]['name']}:**\n"
            loader_total = 0
            for dur in DURATIONS:
                count = sold_collection.count_documents({"loader": loader_id, "duration": dur})
                if count > 0:
                    msg += f"  • {KEY_PRICES[loader_id][dur]['display']}: {count}\n"
                    loader_total += count
            if loader_total > 0:
                msg += f"  📊 **𝗧𝗼𝘁𝗮𝗹:** {loader_total}\n"
            else:
                msg += f"  ❌ 𝗡𝗼 𝘀𝗼𝗹𝗱 𝘆𝗲𝘁\n"
            msg += "━━━━━━━━━━━━━━━━━━━\n"
            total_sold += loader_total
        msg += f"\n📦 **𝗧𝗼𝘁𝗮𝗹 𝗦𝗼𝗹𝗱:** {total_sold} 𝗸𝗲𝘆𝘀"
        bot.send_message(call.message.chat.id, msg, parse_mode="Markdown")
        bot.answer_callback_query(call.id)
    
    elif data == "sales_report":
        total_revenue = 0
        total_sold = 0
        msg = "📈 **𝗦𝗔𝗟𝗘𝗦 𝗥𝗘𝗣𝗢𝗥𝗧** 📈\n━━━━━━━━━━━━━━━━━━━\n\n"
        
        for loader_id in LOADERS:
            loader_sold = 0
            loader_revenue = 0
            msg += f"**{LOADERS[loader_id]['name']}:**\n"
            
            for dur in DURATIONS:
                sold_count = sold_collection.count_documents({"loader": loader_id, "duration": dur})
                if sold_count > 0:
                    revenue = sold_count * KEY_PRICES[loader_id][dur]["price"]
                    loader_sold += sold_count
                    loader_revenue += revenue
                    msg += f"  • {KEY_PRICES[loader_id][dur]['display']}: {sold_count} (₹{revenue})\n"
            
            if loader_sold > 0:
                msg += f"  📊 **𝗧𝗼𝘁𝗮𝗹:** {loader_sold} | ₹{loader_revenue}\n"
            else:
                msg += f"  ❌ 𝗡𝗼 𝘀𝗮𝗹𝗲𝘀 𝘆𝗲𝘁\n"
            msg += "━━━━━━━━━━━━━━━━━━━\n"
            total_sold += loader_sold
            total_revenue += loader_revenue
        
        stock = get_cached_stock()
        available = sum(sum(stock[lid].values()) for lid in stock)
        
        msg += f"\n📦 **𝗔𝘃𝗮𝗶𝗹𝗮𝗯𝗹𝗲:** {available} 𝗸𝗲𝘆𝘀\n"
        msg += f"✅ **𝗧𝗼𝘁𝗮𝗹 𝗦𝗼𝗹𝗱:** {total_sold} 𝗸𝗲𝘆𝘀\n"
        msg += f"💰 **𝗧𝗼𝘁𝗮𝗹 𝗥𝗲𝘃𝗲𝗻𝘂𝗲:** ₹{total_revenue}\n"
        msg += f"📅 {datetime.now().strftime('%d %b %Y, %I:%M %p')}"
        
        bot.send_message(call.message.chat.id, msg, parse_mode="Markdown")
        bot.answer_callback_query(call.id)
    
    elif data == "broadcast_msg":
        bot.send_message(call.message.chat.id, 
            "📢 **𝗕𝗥𝗢𝗔𝗗𝗖𝗔𝗦𝗧**\n━━━━━━━━━━━━━━━━━━━\n\n"
            "**𝗥𝗲𝗽𝗹𝘆 𝘁𝗼 𝗮 𝗺𝗲𝘀𝘀𝗮𝗴𝗲 𝘄𝗶𝘁𝗵:**\n`/broadcast`\n\n"
            "**𝗧𝗼 𝘀𝗲𝗻𝗱 𝘁𝗼 𝗮𝗹𝗹 𝘂𝘀𝗲𝗿𝘀!**", 
            parse_mode="Markdown")
        bot.answer_callback_query(call.id)
    
    elif data == "reset_stock":
        keyboard = telebot.types.InlineKeyboardMarkup()
        keyboard.add(telebot.types.InlineKeyboardButton("✅ 𝗖𝗢𝗡𝗙𝗜𝗥𝗠", callback_data="confirm_reset"))
        keyboard.add(telebot.types.InlineKeyboardButton("❌ 𝗖𝗔𝗡𝗖𝗘𝗟", callback_data="close_panel"))
        bot.send_message(call.message.chat.id, 
            "⚠️ **𝗪𝗔𝗥𝗡𝗜𝗡𝗚!** ⚠️\n━━━━━━━━━━━━━━━━━━━\n\n"
            "**𝗧𝗵𝗶𝘀 𝘄𝗶𝗹𝗹 𝗱𝗲𝗹𝗲𝘁𝗲 𝗔𝗟𝗟 𝗸𝗲𝘆𝘀!**\n\n"
            "**𝗔𝗿𝗲 𝘆𝗼𝘂 𝘀𝘂𝗿𝗲?**", 
            reply_markup=keyboard, parse_mode="Markdown")
        bot.answer_callback_query(call.id)
    
    elif data == "confirm_reset":
        result = keys_collection.delete_many({})
        global stock_cache_time
        stock_cache_time = 0
        
        # Clear folders
        for loader_id in LOADERS:
            for dur in DURATIONS:
                folder = os.path.join(KEYS_FOLDER, loader_id, dur)
                if os.path.exists(folder):
                    for f in os.listdir(folder):
                        os.remove(os.path.join(folder, f))
        
        bot.send_message(call.message.chat.id, 
            f"✅ **𝗥𝗘𝗦𝗘𝗧 𝗖𝗢𝗠𝗣𝗟𝗘𝗧𝗘!** ✅\n━━━━━━━━━━━━━━━━━━━\n\n"
            f"🗑️ **𝗗𝗲𝗹𝗲𝘁𝗲𝗱 {result.deleted_count} 𝗸𝗲𝘆𝘀**", 
            parse_mode="Markdown")
        bot.answer_callback_query(call.id)
    
    elif data == "close_panel":
        bot.delete_message(call.message.chat.id, call.message.message_id)
        bot.answer_callback_query(call.id)

# =============== ADMIN COMMANDS ===============

@bot.message_handler(commands=['add'])
def add_balance_cmd(m):
    uid = str(m.chat.id)
    
    if not is_owner(uid) and not is_reseller(uid):
        bot.reply_to(m, "❌ Admin only!")
        return
    
    args = m.text.split()
    if len(args) != 3:
        bot.reply_to(m, "📖 **Usage:**\n`/add USER_ID AMOUNT`\n\n**Example:**\n`/add 7192516189 500`", parse_mode="Markdown")
        return
    
    target = args[1]
    try:
        amount = int(args[2])
        if amount <= 0:
            bot.reply_to(m, "❌ Amount must be positive!")
            return
    except:
        bot.reply_to(m, "❌ Invalid amount!")
        return
    
    def handle_add():
        new_balance = update_user_balance(target, amount, f"add_by_{uid}", uid)
        
        if new_balance == float('inf'):
            balance_text = "𝗨𝗡𝗟𝗜𝗠𝗜𝗧𝗘𝗗 💰"
        else:
            balance_text = f"₹{new_balance}"
        
        bot.reply_to(m, 
            f"✅ **𝗕𝗔𝗟𝗔𝗡𝗖𝗘 𝗔𝗗𝗗𝗘𝗗** ✅\n━━━━━━━━━━━━━━━━━━━\n"
            f"👤 **𝗨𝘀𝗲𝗿** : `{target}`\n"
            f"💰 **𝗔𝗺𝗼𝘂𝗻𝘁** : ₹{amount}\n"
            f"💵 **𝗡𝗲𝘄** : {balance_text}\n"
            f"━━━━━━━━━━━━━━━━━━━", parse_mode="Markdown")
        
        try:
            bot.send_message(int(target), 
                f"💰 **𝗕𝗮𝗹𝗮𝗻𝗰𝗲 𝗨𝗽𝗱𝗮𝘁𝗲𝗱!** 💰\n━━━━━━━━━━━━━━━━━━━\n"
                f"✅ **+₹{amount}**\n"
                f"💵 **𝗡𝗲𝘄** : {balance_text}\n"
                f"━━━━━━━━━━━━━━━━━━━\n\n"
                f"🎯 **𝗨𝘀𝗲 /𝘀𝘁𝗮𝗿𝘁 𝘁𝗼 𝗯𝘂𝘆 𝗸𝗲𝘆𝘀!**", parse_mode="Markdown")
        except:
            pass
    
    executor.submit(handle_add)

@bot.message_handler(commands=['remove'])
def remove_balance_cmd(m):
    uid = str(m.chat.id)
    
    if not is_owner(uid) and not is_reseller(uid):
        bot.reply_to(m, "❌ Admin only!")
        return
    
    args = m.text.split()
    if len(args) != 3:
        bot.reply_to(m, "📖 **Usage:**\n`/remove USER_ID AMOUNT`\n\n**Example:**\n`/remove 7192516189 100`", parse_mode="Markdown")
        return
    
    target = args[1]
    try:
        amount = int(args[2])
        if amount <= 0:
            bot.reply_to(m, "❌ Amount must be positive!")
            return
    except:
        bot.reply_to(m, "❌ Invalid amount!")
        return
    
    def handle_remove():
        current_balance = get_user_balance(target)
        
        if current_balance == float('inf'):
            bot.reply_to(m, "❌ Cannot remove balance from reseller/owner!")
            return
        
        if current_balance < amount:
            bot.reply_to(m, f"❌ User has only ₹{current_balance} balance!")
            return
        
        new_balance = update_user_balance(target, -amount, f"remove_by_{uid}", uid)
        
        bot.reply_to(m, 
            f"✅ **𝗕𝗔𝗟𝗔𝗡𝗖𝗘 𝗥𝗘𝗠𝗢𝗩𝗘𝗗** ✅\n━━━━━━━━━━━━━━━━━━━\n"
            f"👤 **𝗨𝘀𝗲𝗿** : `{target}`\n"
            f"💰 **𝗔𝗺𝗼𝘂𝗻𝘁** : ₹{amount}\n"
            f"💵 **𝗡𝗲𝘄** : ₹{new_balance}\n"
            f"━━━━━━━━━━━━━━━━━━━", parse_mode="Markdown")
        
        try:
            bot.send_message(int(target), 
                f"⚠️ **𝗕𝗮𝗹𝗮𝗻𝗰𝗲 𝗨𝗽𝗱𝗮𝘁𝗲𝗱!** ⚠️\n━━━━━━━━━━━━━━━━━━━\n"
                f"❌ **-₹{amount}**\n"
                f"💵 **𝗡𝗲𝘄** : ₹{new_balance}\n"
                f"━━━━━━━━━━━━━━━━━━━", parse_mode="Markdown")
        except:
            pass
    
    executor.submit(handle_remove)

@bot.message_handler(commands=['upload'])
def upload_keys_cmd(m):
    uid = str(m.chat.id)
    
    if not is_owner(uid):
        bot.reply_to(m, "❌ Only owners can upload keys!")
        return
    
    args = m.text.split()
    if len(args) < 4:
        bot.reply_to(m, 
            "📤 **𝗨𝗣𝗟𝗢𝗔𝗗 𝗞𝗘𝗬𝗦**\n━━━━━━━━━━━━━━━━━━━\n\n"
            "**𝗙𝗼𝗿𝗺𝗮𝘁:**\n`/upload LOADER DURATION KEY1,KEY2,KEY3`\n\n"
            "**𝗟𝗼𝗮𝗱𝗲𝗿𝘀 (𝟭-𝟵):**\n"
            "1=𝗭𝗧𝗥𝗫 | 2=𝗞𝗜𝗡𝗚 | 3=𝗣𝗛𝗔𝗡𝗧𝗢𝗠\n"
            "4=𝗧𝗪𝗢𝟵𝟱 | 5=𝗞𝗜𝗡𝗚 𝗔𝗡𝗗 | 6=𝗕𝗛𝗔𝗚𝗔𝗪𝗔\n"
            "7=𝗫𝗦𝗜𝗟𝗘𝗡𝗧 | 8=𝗗𝗘𝗙𝗜𝗡𝗘 | 9=𝗫𝗦𝗜𝗟𝗘𝗡𝗧 𝗠𝗢𝗗\n\n"
            "**𝗘𝘅𝗮𝗺𝗽𝗹𝗲:**\n`/upload 1 1d ABC123,DEF456`", 
            parse_mode="Markdown")
        return
    
    loader_id = args[1]
    duration = args[2]
    keys_str = " ".join(args[3:])
    
    if loader_id not in LOADERS:
        bot.reply_to(m, "❌ Invalid loader! Use 1-9")
        return
    
    if duration not in DURATIONS:
        bot.reply_to(m, f"❌ Invalid duration! Available: {', '.join(DURATIONS)}")
        return
    
    keys_list = [k.strip() for k in keys_str.split(",")]
    
    def handle_upload():
        uploaded = upload_keys_to_db(loader_id, duration, keys_list)
        
        if uploaded > 0:
            bot.reply_to(m, 
                f"✅ **𝗨𝗣𝗟𝗢𝗔𝗗𝗘𝗗** ✅\n━━━━━━━━━━━━━━━━━━━\n"
                f"📦 **{uploaded} 𝗸𝗲𝘆(𝘀)** 𝘁𝗼 {LOADERS[loader_id]['name']}\n"
                f"⏱️ **{KEY_PRICES[loader_id][duration]['display']}**\n"
                f"━━━━━━━━━━━━━━━━━━━", parse_mode="Markdown")
        else:
            bot.reply_to(m, "❌ Failed to upload keys!")
    
    executor.submit(handle_upload)

@bot.message_handler(commands=['addreseller'])
def add_reseller_cmd(m):
    uid = str(m.chat.id)
    
    if not is_owner(uid) and not is_reseller(uid):
        bot.reply_to(m, "❌ Admin only!")
        return
    
    args = m.text.split()
    if len(args) != 2:
        bot.reply_to(m, "📖 **Usage:**\n`/addreseller USER_ID`\n\n**Example:**\n`/addreseller 7192516189`", parse_mode="Markdown")
        return
    
    target = args[1]
    
    def handle_add_reseller():
        if is_reseller(target):
            bot.reply_to(m, f"❌ User `{target}` is already a reseller!", parse_mode="Markdown")
            return
        
        success = make_reseller(target, uid)
        
        if success:
            bot.reply_to(m, 
                f"✅ **𝗥𝗘𝗦𝗘𝗟𝗟𝗘𝗥 𝗔𝗗𝗗𝗘𝗗** ✅\n━━━━━━━━━━━━━━━━━━━\n"
                f"👤 **𝗨𝘀𝗲𝗿** : `{target}`\n"
                f"💰 **𝗕𝗮𝗹𝗮𝗻𝗰𝗲** : 𝗨𝗡𝗟𝗜𝗠𝗜𝗧𝗘𝗗\n"
                f"━━━━━━━━━━━━━━━━━━━\n\n"
                f"✨ **𝗧𝗵𝗲𝘆 𝗰𝗮𝗻 𝗻𝗼𝘄 𝗺𝗮𝗻𝗮𝗴𝗲 𝘂𝘀𝗲𝗿𝘀!**", 
                parse_mode="Markdown")
            
            try:
                bot.send_message(int(target), 
                    f"👑 **𝗬𝗢𝗨 𝗔𝗥𝗘 𝗡𝗢𝗪 𝗔 𝗥𝗘𝗦𝗘𝗟𝗟𝗘𝗥!** 👑\n━━━━━━━━━━━━━━━━━━━\n"
                    f"💰 **𝗕𝗮𝗹𝗮𝗻𝗰𝗲** : 𝗨𝗡𝗟𝗜𝗠𝗜𝗧𝗘𝗗\n"
                    f"━━━━━━━━━━━━━━━━━━━\n\n"
                    f"**𝗬𝗼𝘂 𝗰𝗮𝗻 𝗻𝗼𝘄:**\n"
                    f"✅ `/add USER_ID AMOUNT`\n"
                    f"✅ `/remove USER_ID AMOUNT`\n"
                    f"✅ `/addreseller USER_ID`\n\n"
                    f"📊 **𝗨𝘀𝗲 `/𝗮𝗱𝗺𝗶𝗻` 𝗳𝗼𝗿 𝗽𝗮𝗻𝗲𝗹!**", 
                    parse_mode="Markdown")
            except:
                pass
        else:
            bot.reply_to(m, f"❌ Failed to add reseller!")
    
    executor.submit(handle_add_reseller)

@bot.message_handler(commands=['broadcast'])
def broadcast_cmd(m):
    uid = str(m.chat.id)
    
    if not is_owner(uid):
        bot.reply_to(m, "❌ Only owners can broadcast!")
        return
    
    if not m.reply_to_message:
        bot.reply_to(m, "⚠️ Reply to a message to broadcast!")
        return
    
    def handle_broadcast():
        success = 0
        fail = 0
        
        for user in users_collection.find({}, {"_id": 1}):
            try:
                bot.copy_message(user["_id"], m.chat.id, m.reply_to_message.message_id)
                success += 1
            except:
                fail += 1
        
        bot.reply_to(m, 
            f"📢 **𝗕𝗥𝗢𝗔𝗗𝗖𝗔𝗦𝗧 𝗥𝗘𝗦𝗨𝗟𝗧**\n━━━━━━━━━━━━━━━━━━━\n"
            f"✅ **𝗦𝘂𝗰𝗰𝗲𝘀𝘀** : {success}\n"
            f"❌ **𝗙𝗮𝗶𝗹𝗲𝗱** : {fail}\n"
            f"━━━━━━━━━━━━━━━━━━━", parse_mode="Markdown")
    
    executor.submit(handle_broadcast)

@bot.message_handler(commands=['report'])
def report_cmd(m):
    uid = str(m.chat.id)
    
    if not is_owner(uid) and not is_reseller(uid):
        return
    
    def handle_report():
        total_revenue = 0
        total_sold = 0
        msg = "📈 **𝗦𝗔𝗟𝗘𝗦 𝗥𝗘𝗣𝗢𝗥𝗧** 📈\n━━━━━━━━━━━━━━━━━━━\n\n"
        
        for loader_id in LOADERS:
            loader_sold = 0
            loader_revenue = 0
            msg += f"**{LOADERS[loader_id]['name']}:**\n"
            
            for dur in DURATIONS:
                sold_count = sold_collection.count_documents({"loader": loader_id, "duration": dur})
                if sold_count > 0:
                    revenue = sold_count * KEY_PRICES[loader_id][dur]["price"]
                    loader_sold += sold_count
                    loader_revenue += revenue
                    msg += f"  • {KEY_PRICES[loader_id][dur]['display']}: {sold_count} (₹{revenue})\n"
            
            if loader_sold > 0:
                msg += f"  📊 **𝗧𝗼𝘁𝗮𝗹:** {loader_sold} | ₹{loader_revenue}\n"
            else:
                msg += f"  ❌ 𝗡𝗼 𝘀𝗮𝗹𝗲𝘀 𝘆𝗲𝘁\n"
            msg += "━━━━━━━━━━━━━━━━━━━\n"
            total_sold += loader_sold
            total_revenue += loader_revenue
        
        stock = get_cached_stock()
        available = sum(sum(stock[lid].values()) for lid in stock)
        
        msg += f"\n📦 **𝗔𝘃𝗮𝗶𝗹𝗮𝗯𝗹𝗲:** {available} 𝗸𝗲𝘆𝘀\n"
        msg += f"✅ **𝗧𝗼𝘁𝗮𝗹 𝗦𝗼𝗹𝗱:** {total_sold} 𝗸𝗲𝘆𝘀\n"
        msg += f"💰 **𝗧𝗼𝘁𝗮𝗹 𝗥𝗲𝘃𝗲𝗻𝘂𝗲:** ₹{total_revenue}\n"
        msg += f"📅 {datetime.now().strftime('%d %b %Y, %I:%M %p')}"
        
        bot.send_message(m.chat.id, msg, parse_mode="Markdown")
    
    executor.submit(handle_report)

@bot.message_handler(commands=['reset'])
def reset_cmd(m):
    uid = str(m.chat.id)
    
    if not is_owner(uid):
        bot.reply_to(m, "❌ Only owners can reset stock!")
        return
    
    def handle_reset():
        result = keys_collection.delete_many({})
        global stock_cache_time
        stock_cache_time = 0
        
        # Clear folders
        for loader_id in LOADERS:
            for dur in DURATIONS:
                folder = os.path.join(KEYS_FOLDER, loader_id, dur)
                if os.path.exists(folder):
                    for f in os.listdir(folder):
                        os.remove(os.path.join(folder, f))
        
        bot.reply_to(m, 
            f"✅ **𝗥𝗘𝗦𝗘𝗧 𝗖𝗢𝗠𝗣𝗟𝗘𝗧𝗘!** ✅\n━━━━━━━━━━━━━━━━━━━\n"
            f"🗑️ **𝗗𝗲𝗹𝗲𝘁𝗲𝗱 {result.deleted_count} 𝗸𝗲𝘆𝘀**\n"
            f"━━━━━━━━━━━━━━━━━━━", parse_mode="Markdown")
    
    executor.submit(handle_reset)

@bot.message_handler(commands=['ping'])
def ping(m):
    bot.reply_to(m, "🏓 **𝗣𝗼𝗻𝗴! 𝗕𝗼𝘁 𝗶𝘀 𝗮𝗹𝗶𝘃𝗲!**", parse_mode="Markdown")

# =============== START BOT ===============
if __name__ == "__main__":
    print("=" * 60)
    print("🤖 𝗠𝗨𝗟𝗧𝗜 𝗖𝗛𝗘𝗔𝗧 𝗕𝗢𝗧 𝗦𝗧𝗔𝗥𝗧𝗜𝗡𝗚...")
    print("=" * 60)
    print(f"👑 𝗢𝘄𝗻𝗲𝗿𝘀: {OWNER_IDS}")
    print(f"📦 𝗟𝗼𝗮𝗱𝗲𝗿𝘀: {len(LOADERS)}")
    print(f"💾 𝗗𝗮𝘁𝗮𝗯𝗮𝘀𝗲: 𝗠𝗼𝗻𝗴𝗼𝗗𝗕")
    print("=" * 60)
    
    # Display all loaders
    print("\n📋 𝗟𝗢𝗔𝗗𝗘𝗥𝗦 𝗟𝗜𝗦𝗧:")
    for lid, loader in LOADERS.items():
        print(f"   {lid}. {loader['emoji']} {loader['name']}")
    
    print("\n" + "=" * 60)
    
    # Sync keys from MongoDB
    try:
        sync_keys_from_mongodb()
    except Exception as e:
        print(f"⚠️ Sync warning: {e}")
    
    # Show stats
    try:
        total_keys = keys_collection.count_documents({"used": False})
        used_keys = keys_collection.count_documents({"used": True})
        resellers = users_collection.count_documents({"is_reseller": True})
        
        print(f"\n📊 𝗦𝘁𝗮𝘁𝘀: {total_keys} available, {used_keys} used")
        print(f"👑 𝗥𝗲𝘀𝗲𝗹𝗹𝗲𝗿𝘀: {resellers}")
    except Exception as e:
        print(f"⚠️ Stats error: {e}")
    
    print("\n" + "=" * 60)
    print("✅ 𝗕𝗢𝗧 𝗜𝗦 𝗥𝗨𝗡𝗡𝗜𝗡𝗚...")
    print("=" * 60)
    
    # Start bot with auto-restart
    while True:
        try:
            bot.infinity_polling(timeout=10, long_polling_timeout=5)
        except Exception as e:
            print(f"❌ Error: {e}")
            print("🔄 Restarting in 5 seconds...")
            time.sleep(5)
