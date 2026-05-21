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
executor = ThreadPoolExecutor(max_workers=10)

# =============== MONGODB ===============
MONGO_URI = "mongodb+srv://mohitrao83076_db_user:LugF1xwlenkWRE1F@monster.ydmmckl.mongodb.net/?retryWrites=true&w=majority&appName=MONSTER"

client = MongoClient(MONGO_URI, 
                     serverSelectionTimeoutMS=5000,
                     connectTimeoutMS=5000,
                     socketTimeoutMS=5000,
                     maxPoolSize=50,
                     minPoolSize=10)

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
BOT_TOKEN = "8910991610:AAGXfG--rTl9iZZ8FS8ce8HnQhQQUqP1CgY"

# Main Owners
OWNER_IDS = [7192516189]

# Loaders
LOADERS = {
    "1": {"name": "ZTRX LOADER", "emoji": "⚡"},
    "2": {"name": "KING CHEAT", "emoji": "👑"}
}

# Prices for each loader and duration
KEY_PRICES = {
    "1": {  # ZTRX LOADER
        "2h": {"price": 10, "display": "2 Hours", "hours": 2},
        "5h": {"price": 20, "display": "5 Hours", "hours": 5},
        "12h": {"price": 35, "display": "12 Hours", "hours": 12},
        "1d": {"price": 70, "display": "1 Day", "hours": 24},
        "3d": {"price": 175, "display": "3 Days", "hours": 72},
        "7d": {"price": 270, "display": "7 Days", "hours": 168},
        "15d": {"price": 500, "display": "15 Days", "hours": 360},
        "30d": {"price": 980, "display": "30 Days", "hours": 720},
        "60d": {"price": 1820, "display": "60 Days", "hours": 1440}
    },
    "2": {  # KING CHEAT
        "2h": {"price": 10, "display": "2 Hours", "hours": 2},
        "5h": {"price": 20, "display": "5 Hours", "hours": 5},
        "12h": {"price": 35, "display": "12 Hours", "hours": 12},
        "1d": {"price": 70, "display": "1 Day", "hours": 24},
        "3d": {"price": 175, "display": "3 Days", "hours": 72},
        "7d": {"price": 270, "display": "7 Days", "hours": 168},
        "15d": {"price": 500, "display": "15 Days", "hours": 360},
        "30d": {"price": 980, "display": "30 Days", "hours": 720},
        "60d": {"price": 1820, "display": "60 Days", "hours": 1440}
    }
}

DURATIONS = ["2h", "5h", "12h", "1d", "3d", "7d", "15d", "30d", "60d"]

# Cache for stock
stock_cache = {}
stock_cache_time = 0
stock_cache_lock = threading.Lock()

# Folders for keys storage
KEYS_FOLDER = "keys"
SOLD_FOLDER = "sold_logs"

for folder in [KEYS_FOLDER, SOLD_FOLDER]:
    os.makedirs(folder, exist_ok=True)

# Create folders for each loader
for loader_id in LOADERS:
    for dur in DURATIONS:
        os.makedirs(os.path.join(KEYS_FOLDER, loader_id, dur), exist_ok=True)
        os.makedirs(os.path.join(SOLD_FOLDER, loader_id, dur), exist_ok=True)

bot = telebot.TeleBot(BOT_TOKEN, num_threads=20)

# =============== HELPER FUNCTIONS ===============

def is_owner(user_id):
    return int(user_id) in OWNER_IDS

def is_reseller(user_id):
    """Check if user is reseller"""
    try:
        user = users_collection.find_one({"_id": str(user_id)})
        if not user:
            return False
        return user.get("is_reseller", False)
    except:
        return False

def get_user_balance(user_id):
    """Get user balance - resellers have unlimited"""
    try:
        if is_reseller(str(user_id)):
            return float('inf')
        
        if is_owner(user_id):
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
        print(f"Error getting balance: {e}")
        return 0

def update_user_balance(user_id, amount, reason, admin_id=None):
    """Update user balance"""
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
            print(f"✅ New user: {user_id}, Balance: {new_balance}")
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
        print(f"Error updating balance: {e}")
        return 0

def get_cached_stock(loader_id=None):
    """Get stock from cache"""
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
                print(f"Error updating stock cache: {e}")
        
        if loader_id:
            return stock_cache.get(loader_id, {dur: 0 for dur in DURATIONS})
        return stock_cache

def get_stock_count(loader_id=None):
    return get_cached_stock(loader_id)

def clear_stock_cache():
    global stock_cache_time
    stock_cache_time = 0

def get_and_delete_key(loader_id, duration):
    """Get a key and mark as used"""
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
        
        # Log sold key
        sold_collection.insert_one({
            "key": key,
            "loader": loader_id,
            "loader_name": LOADERS[loader_id]["name"],
            "duration": duration,
            "sold_at": datetime.now().isoformat(),
            "price": KEY_PRICES[loader_id][duration]["price"]
        })
        
        # Save to sold folder
        sold_folder = os.path.join(SOLD_FOLDER, loader_id, duration)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        sold_key_path = os.path.join(sold_folder, f"{key}_{timestamp}.txt")
        with open(sold_key_path, "w") as f:
            f.write(f"Loader: {LOADERS[loader_id]['name']}\nKey: {key}\nSold At: {datetime.now().isoformat()}\nDuration: {duration}")
        
        clear_stock_cache()
        return key
        
    except Exception as e:
        print(f"Error getting key: {e}")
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
        print(f"Error adding key: {e}")
        return False

def upload_keys_to_db(loader_id, duration, keys_list):
    """Upload keys to database"""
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
            
            # Also save to folder
            folder_path = os.path.join(KEYS_FOLDER, loader_id, duration)
            for key in keys_list:
                if key:
                    key_file = os.path.join(folder_path, f"{key}.txt")
                    with open(key_file, "w") as f:
                        f.write(key)
            
            clear_stock_cache()
        
        return len(keys_to_insert)
    except Exception as e:
        print(f"Error uploading keys: {e}")
        return 0

def make_reseller(user_id, created_by=None):
    """Make a user reseller with unlimited balance"""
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
        print(f"✅ User {user_id} is now a RESELLER!")
        return True
    except Exception as e:
        print(f"Error making reseller: {e}")
        return False

def sync_keys_from_mongodb():
    """Sync keys from MongoDB to folders on startup"""
    print("🔄 Syncing keys from MongoDB...")
    try:
        for loader_id in LOADERS:
            for dur in DURATIONS:
                folder = os.path.join(KEYS_FOLDER, loader_id, dur)
                if os.path.exists(folder):
                    for f in os.listdir(folder):
                        os.remove(os.path.join(folder, f))
        
        unused_keys = keys_collection.find({"used": False})
        count = 0
        
        for key_data in unused_keys:
            loader_id = key_data["loader"]
            duration = key_data["duration"]
            key = key_data["key"]
            folder = os.path.join(KEYS_FOLDER, loader_id, duration)
            key_file = os.path.join(folder, f"{key}.txt")
            with open(key_file, "w") as f:
                f.write(key)
            count += 1
        
        print(f"✅ Synced {count} keys")
        return count
    except Exception as e:
        print(f"Error syncing keys: {e}")
        return 0

# =============== BOT COMMANDS ===============

@bot.message_handler(commands=['start'])
def start(m):
    uid = str(m.chat.id)
    
    def handle_start():
        balance = get_user_balance(uid)
        is_reseller_user = is_reseller(uid)
        
        if balance <= 0 and not is_reseller_user and not is_owner(uid):
            bot.send_message(m.chat.id, f"❌ **ACCESS DENIED** ❌\n\nYou don't have any balance.\n\nContact admin to add balance.", parse_mode="Markdown")
            return
        
        # Create loader selection keyboard
        keyboard = []
        for loader_id, loader_info in LOADERS.items():
            keyboard.append([telebot.types.InlineKeyboardButton(
                f"{loader_info['emoji']} {loader_info['name']}", 
                callback_data=f"loader_{loader_id}"
            )])
        
        keyboard.append([telebot.types.InlineKeyboardButton("💰 My Balance", callback_data="my_balance")])
        keyboard.append([telebot.types.InlineKeyboardButton("🔑 My Keys", callback_data="my_keys")])
        
        if is_owner(uid) or is_reseller_user:
            keyboard.append([telebot.types.InlineKeyboardButton("👑 Admin Panel", callback_data="admin_panel")])
        
        reply_markup = telebot.types.InlineKeyboardMarkup(keyboard)
        
        balance_text = "UNLIMITED 💰" if balance == float('inf') else f"₹{balance}"
        
        msg = f"🔑 **WELCOME TO KEY SHOP** 🔑\n\n"
        msg += f"💰 Your Balance: **{balance_text}**\n\n"
        msg += f"📦 **Select Loader:**\n\n"
        msg += f"⚡ **ZTRX LOADER** - High speed loader\n"
        msg += f"👑 **KING CHEAT** - Premium cheat loader\n\n"
        msg += f"Click on any loader to view available plans!"
        
        bot.send_message(m.chat.id, msg, reply_markup=reply_markup, parse_mode="Markdown")
    
    executor.submit(handle_start)

@bot.message_handler(commands=['admin'])
def admin_panel(m):
    uid = str(m.chat.id)
    
    def handle_admin():
        if is_owner(uid):
            keyboard = [
                [telebot.types.InlineKeyboardButton("📤 Upload Keys", callback_data="upload_keys")],
                [telebot.types.InlineKeyboardButton("📊 Check Stock", callback_data="check_stock")],
                [telebot.types.InlineKeyboardButton("💰 Add Balance", callback_data="add_balance")],
                [telebot.types.InlineKeyboardButton("💸 Remove Balance", callback_data="remove_balance")],
                [telebot.types.InlineKeyboardButton("👥 Add Reseller", callback_data="add_reseller")],
                [telebot.types.InlineKeyboardButton("📜 Sold Keys Count", callback_data="sold_count")],
                [telebot.types.InlineKeyboardButton("📈 Sales Report", callback_data="sales_report")],
                [telebot.types.InlineKeyboardButton("📢 Broadcast", callback_data="broadcast_msg")],
                [telebot.types.InlineKeyboardButton("🔄 Reset Stock", callback_data="reset_stock")],
                [telebot.types.InlineKeyboardButton("🚪 Close", callback_data="close_panel")]
            ]
            reply_markup = telebot.types.InlineKeyboardMarkup(keyboard)
            stock = get_cached_stock()
            total_keys = sum(sum(stock[lid].values()) for lid in stock)
            bot.send_message(m.chat.id, f"👑 **OWNER PANEL** 👑\n\n📦 Total Keys: {total_keys}\n\nSelect option:", reply_markup=reply_markup, parse_mode="Markdown")
        
        elif is_reseller(uid):
            keyboard = [
                [telebot.types.InlineKeyboardButton("📊 Check Stock", callback_data="check_stock")],
                [telebot.types.InlineKeyboardButton("💰 Add Balance", callback_data="add_balance")],
                [telebot.types.InlineKeyboardButton("💸 Remove Balance", callback_data="remove_balance")],
                [telebot.types.InlineKeyboardButton("👥 Add Reseller", callback_data="add_reseller")],
                [telebot.types.InlineKeyboardButton("📈 Sales Report", callback_data="sales_report")],
                [telebot.types.InlineKeyboardButton("🚪 Close", callback_data="close_panel")]
            ]
            reply_markup = telebot.types.InlineKeyboardMarkup(keyboard)
            bot.send_message(m.chat.id, f"👑 **RESELLER PANEL** 👑\n\n💰 Balance: UNLIMITED\n\nSelect option:", reply_markup=reply_markup, parse_mode="Markdown")
        else:
            bot.reply_to(m, "❌ Admin access only!")
    
    executor.submit(handle_admin)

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
            balance_text = "UNLIMITED 💰"
        else:
            balance_text = f"₹{new_balance}"
        
        bot.reply_to(m, f"✅ **BALANCE ADDED** ✅\n\n👤 User: `{target}`\n💰 Amount: ₹{amount}\n💵 New Balance: {balance_text}", parse_mode="Markdown")
        
        try:
            bot.send_message(int(target), f"💰 ₹{amount} added to your balance!\n💵 New Balance: {balance_text}\n\nUse /start to buy keys!", parse_mode="Markdown")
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
        
        bot.reply_to(m, f"✅ **BALANCE REMOVED** ✅\n\n👤 User: `{target}`\n💰 Amount: ₹{amount}\n💵 New Balance: ₹{new_balance}", parse_mode="Markdown")
        
        try:
            bot.send_message(int(target), f"⚠️ ₹{amount} removed from your balance!\n💵 New Balance: ₹{new_balance}", parse_mode="Markdown")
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
        bot.reply_to(m, "📖 **Usage:**\n`/upload LOADER_NUMBER DURATION KEY1,KEY2,KEY3`\n\n"
                       "**Loaders:**\n1 = ZTRX LOADER\n2 = KING CHEAT\n\n"
                       "**Durations:** 2h, 5h, 12h, 1d, 3d, 7d, 15d, 30d, 60d\n\n"
                       "**Examples:**\n"
                       "`/upload 1 1d KEY1,KEY2,KEY3`\n"
                       "`/upload 2 7d ABC123,DEF456`", parse_mode="Markdown")
        return
    
    loader_id = args[1]
    duration = args[2]
    keys_str = " ".join(args[3:])
    
    if loader_id not in LOADERS:
        bot.reply_to(m, f"❌ Invalid loader! Use 1 for ZTRX LOADER or 2 for KING CHEAT")
        return
    
    if duration not in DURATIONS:
        bot.reply_to(m, f"❌ Invalid duration! Available: {', '.join(DURATIONS)}")
        return
    
    keys_list = [k.strip() for k in keys_str.split(",")]
    
    def handle_upload():
        uploaded = upload_keys_to_db(loader_id, duration, keys_list)
        
        if uploaded > 0:
            bot.reply_to(m, f"✅ Uploaded {uploaded} key(s) to {LOADERS[loader_id]['name']} for {KEY_PRICES[loader_id][duration]['display']}")
            
            # Show updated stock
            stock = get_cached_stock(loader_id)
            msg = f"📦 **Updated Stock - {LOADERS[loader_id]['name']}:**\n"
            for dur in DURATIONS:
                msg += f"• {KEY_PRICES[loader_id][dur]['display']}: {stock[dur]} keys\n"
            bot.send_message(m.chat.id, msg, parse_mode="Markdown")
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
            bot.reply_to(m, f"✅ **RESELLER ADDED!** ✅\n\n👤 User: `{target}`\n💰 Balance: UNLIMITED\n\nThis user can now add/remove balance for anyone!", parse_mode="Markdown")
            
            try:
                bot.send_message(int(target), f"👑 **You are now a RESELLER!** 👑\n\n💰 Balance: UNLIMITED\n\nYou can now:\n• Add balance: `/add USER_ID AMOUNT`\n• Remove balance: `/remove USER_ID AMOUNT`\n• Add resellers: `/addreseller USER_ID`\n\nUse `/admin` for panel!", parse_mode="Markdown")
            except:
                pass
        else:
            bot.reply_to(m, f"❌ Failed to add reseller!", parse_mode="Markdown")
    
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
        
        bot.reply_to(m, f"✅ Broadcast sent!\n✅ Success: {success}\n❌ Failed: {fail}")
    
    executor.submit(handle_broadcast)

@bot.message_handler(commands=['report'])
def report_cmd(m):
    uid = str(m.chat.id)
    
    if not is_owner(uid) and not is_reseller(uid):
        return
    
    def handle_report():
        total_revenue = 0
        total_sold = 0
        
        msg = "📊 **SALES REPORT** 📊\n\n"
        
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
                    msg += f"  • {KEY_PRICES[loader_id][dur]['display']}: {sold_count} sold (₹{revenue})\n"
            
            msg += f"  📊 Total: {loader_sold} keys | ₹{loader_revenue}\n\n"
            total_sold += loader_sold
            total_revenue += loader_revenue
        
        # Get stock
        stock = get_cached_stock()
        available = sum(sum(stock[lid].values()) for lid in stock)
        
        # Get total balance
        all_users = users_collection.find({"balance": {"$ne": float('inf')}}, {"balance": 1})
        total_balance = sum(u.get("balance", 0) for u in all_users)
        reseller_count = users_collection.count_documents({"is_reseller": True})
        
        msg += f"📦 **Overall:**\n"
        msg += f"• Available Keys: {available}\n"
        msg += f"• Total Sold: {total_sold}\n"
        msg += f"• Total Revenue: ₹{total_revenue}\n"
        msg += f"• User Balance: ₹{total_balance}\n"
        msg += f"• Resellers: {reseller_count}\n"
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
        clear_stock_cache()
        
        # Clear folders
        for loader_id in LOADERS:
            for dur in DURATIONS:
                folder = os.path.join(KEYS_FOLDER, loader_id, dur)
                if os.path.exists(folder):
                    for f in os.listdir(folder):
                        os.remove(os.path.join(folder, f))
        
        bot.reply_to(m, f"✅ Stock reset! Deleted {result.deleted_count} keys.")
    
    executor.submit(handle_reset)

# =============== CALLBACK HANDLER ===============
@bot.callback_query_handler(func=lambda call: True)
def callback(call):
    data = call.data
    
    # Loader selection
    if data.startswith("loader_"):
        loader_id = data.replace("loader_", "")
        user_id = str(call.from_user.id)
        
        def show_loader_plans():
            balance = get_user_balance(user_id)
            
            if balance <= 0 and balance != float('inf') and not is_reseller(user_id) and not is_owner(user_id):
                bot.answer_callback_query(call.id, "No balance!")
                return
            
            # Create plans keyboard for this loader
            keyboard = []
            stock = get_cached_stock(loader_id)
            
            for dur in DURATIONS:
                price = KEY_PRICES[loader_id][dur]["price"]
                stock_count = stock[dur]
                status = "✅" if stock_count > 0 else "❌"
                button_text = f"{status} {KEY_PRICES[loader_id][dur]['display']} - ₹{price} ({stock_count} left)"
                keyboard.append([telebot.types.InlineKeyboardButton(button_text, callback_data=f"buy_{loader_id}_{dur}")])
            
            keyboard.append([telebot.types.InlineKeyboardButton("🔙 Back to Loaders", callback_data="back_to_loaders")])
            
            reply_markup = telebot.types.InlineKeyboardMarkup(keyboard)
            
            balance_text = "UNLIMITED 💰" if balance == float('inf') else f"₹{balance}"
            
            msg = f"🔑 **{LOADERS[loader_id]['name']}** 🔑\n\n"
            msg += f"💰 Your Balance: **{balance_text}**\n\n"
            msg += f"📦 **Available Plans:**\n"
            for dur in DURATIONS:
                msg += f"• {KEY_PRICES[loader_id][dur]['display']}: ₹{KEY_PRICES[loader_id][dur]['price']}\n"
            msg += f"\nSelect duration to buy key:"
            
            bot.edit_message_text(msg, call.message.chat.id, call.message.message_id, reply_markup=reply_markup, parse_mode="Markdown")
            bot.answer_callback_query(call.id)
        
        executor.submit(show_loader_plans)
    
    # Back to loaders
    elif data == "back_to_loaders":
        user_id = str(call.from_user.id)
        balance = get_user_balance(user_id)
        is_reseller_user = is_reseller(user_id)
        
        keyboard = []
        for lid, loader_info in LOADERS.items():
            keyboard.append([telebot.types.InlineKeyboardButton(
                f"{loader_info['emoji']} {loader_info['name']}", 
                callback_data=f"loader_{lid}"
            )])
        
        keyboard.append([telebot.types.InlineKeyboardButton("💰 My Balance", callback_data="my_balance")])
        keyboard.append([telebot.types.InlineKeyboardButton("🔑 My Keys", callback_data="my_keys")])
        
        if is_owner(user_id) or is_reseller_user:
            keyboard.append([telebot.types.InlineKeyboardButton("👑 Admin Panel", callback_data="admin_panel")])
        
        reply_markup = telebot.types.InlineKeyboardMarkup(keyboard)
        
        balance_text = "UNLIMITED 💰" if balance == float('inf') else f"₹{balance}"
        
        msg = f"🔑 **WELCOME TO KEY SHOP** 🔑\n\n"
        msg += f"💰 Your Balance: **{balance_text}**\n\n"
        msg += f"📦 **Select Loader:**\n\n"
        msg += f"⚡ **ZTRX LOADER** - High speed loader\n"
        msg += f"👑 **KING CHEAT** - Premium cheat loader"
        
        bot.edit_message_text(msg, call.message.chat.id, call.message.message_id, reply_markup=reply_markup, parse_mode="Markdown")
        bot.answer_callback_query(call.id)
    
    # Buy key
    elif data.startswith("buy_"):
        parts = data.split("_")
        if len(parts) == 3:
            loader_id = parts[1]
            duration = parts[2]
            user_id = str(call.from_user.id)
            
            def handle_buy():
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
                    balance_text = "UNLIMITED 💰"
                
                # Add to user's keys
                add_key_to_user(user_id, loader_id, key, duration)
                
                msg = f"✅ **KEY DELIVERED!** ✅\n\n"
                msg += f"📦 Loader: {LOADERS[loader_id]['name']}\n"
                msg += f"🔑 Key: `{key}`\n"
                msg += f"⏱ Duration: {KEY_PRICES[loader_id][duration]['display']}\n"
                msg += f"💰 Price: ₹{price}\n"
                msg += f"💵 Balance Left: {balance_text}\n\n"
                msg += f"💀 Happy Hacking!"
                
                bot.send_message(call.message.chat.id, msg, parse_mode="Markdown")
                bot.answer_callback_query(call.id, "Key delivered!")
            
            executor.submit(handle_buy)
    
    # My balance
    elif data == "my_balance":
        user_id = str(call.from_user.id)
        balance = get_user_balance(user_id)
        balance_text = "UNLIMITED 💰" if balance == float('inf') else f"₹{balance}"
        
        msg = f"💰 **YOUR BALANCE** 💰\n\n💵 Balance: **{balance_text}**\n\n"
        if balance == float('inf'):
            msg += "👑 You have unlimited balance!"
        elif balance > 0:
            msg += "✅ You have sufficient balance!\nUse /start to buy keys."
        else:
            msg += "❌ No balance! Contact admin."
        
        bot.send_message(call.message.chat.id, msg, parse_mode="Markdown")
        bot.answer_callback_query(call.id)
    
    # My keys
    elif data == "my_keys":
        user_id = str(call.from_user.id)
        user = users_collection.find_one({"_id": user_id}, {"keys": 1})
        keys = user.get("keys", []) if user else []
        
        if not keys:
            bot.send_message(call.message.chat.id, "🔑 No keys purchased yet!", parse_mode="Markdown")
        else:
            msg = "🔑 **YOUR KEYS** 🔑\n\n"
            for k in keys[:10]:
                msg += f"📦 **{k.get('loader_name', 'Unknown')}**\n"
                msg += f"🔑 Key: `{k['key']}`\n"
                msg += f"⏱ Duration: {k['display']}\n"
                msg += f"📅 Expires: {k['expires_at'][:10]}\n"
                msg += f"📊 Status: {k['status']}\n\n"
            if len(keys) > 10:
                msg += f"📊 Total: {len(keys)} keys (showing 10)"
            bot.send_message(call.message.chat.id, msg, parse_mode="Markdown")
        bot.answer_callback_query(call.id)
    
    # Admin panel
    elif data == "admin_panel":
        uid = str(call.from_user.id)
        
        if is_owner(uid):
            keyboard = [
                [telebot.types.InlineKeyboardButton("📤 Upload Keys", callback_data="upload_keys")],
                [telebot.types.InlineKeyboardButton("📊 Check Stock", callback_data="check_stock")],
                [telebot.types.InlineKeyboardButton("💰 Add Balance", callback_data="add_balance")],
                [telebot.types.InlineKeyboardButton("💸 Remove Balance", callback_data="remove_balance")],
                [telebot.types.InlineKeyboardButton("👥 Add Reseller", callback_data="add_reseller")],
                [telebot.types.InlineKeyboardButton("📜 Sold Keys Count", callback_data="sold_count")],
                [telebot.types.InlineKeyboardButton("📈 Sales Report", callback_data="sales_report")],
                [telebot.types.InlineKeyboardButton("📢 Broadcast", callback_data="broadcast_msg")],
                [telebot.types.InlineKeyboardButton("🔄 Reset Stock", callback_data="reset_stock")],
                [telebot.types.InlineKeyboardButton("🚪 Close", callback_data="close_panel")]
            ]
        elif is_reseller(uid):
            keyboard = [
                [telebot.types.InlineKeyboardButton("📊 Check Stock", callback_data="check_stock")],
                [telebot.types.InlineKeyboardButton("💰 Add Balance", callback_data="add_balance")],
                [telebot.types.InlineKeyboardButton("💸 Remove Balance", callback_data="remove_balance")],
                [telebot.types.InlineKeyboardButton("👥 Add Reseller", callback_data="add_reseller")],
                [telebot.types.InlineKeyboardButton("📈 Sales Report", callback_data="sales_report")],
                [telebot.types.InlineKeyboardButton("🚪 Close", callback_data="close_panel")]
            ]
        else:
            bot.answer_callback_query(call.id, "Access denied!")
            return
        
        reply_markup = telebot.types.InlineKeyboardMarkup(keyboard)
        bot.edit_message_text("👑 **ADMIN PANEL** 👑\n\nSelect option:", call.message.chat.id, call.message.message_id, reply_markup=reply_markup, parse_mode="Markdown")
        bot.answer_callback_query(call.id)
    
    # Check stock
    elif data == "check_stock":
        stock = get_cached_stock()
        msg = "📊 **STOCK REPORT** 📊\n\n"
        for loader_id in LOADERS:
            msg += f"**{LOADERS[loader_id]['name']}:**\n"
            for dur in DURATIONS:
                msg += f"  • {KEY_PRICES[loader_id][dur]['display']}: {stock[loader_id][dur]} keys\n"
            msg += "\n"
        bot.send_message(call.message.chat.id, msg, parse_mode="Markdown")
        bot.answer_callback_query(call.id)
    
    # Upload keys
    elif data == "upload_keys":
        bot.send_message(call.message.chat.id, "📤 **Upload Keys**\n\nSend command:\n`/upload LOADER DURATION KEY1,KEY2,KEY3`\n\n"
                       "**Loaders:** 1=ZTRX, 2=KING\n"
                       "**Durations:** 2h,5h,12h,1d,3d,7d,15d,30d,60d\n\n"
                       "**Example:** `/upload 1 1d KEY1,KEY2,KEY3`", parse_mode="Markdown")
        bot.answer_callback_query(call.id)
    
    # Add balance
    elif data == "add_balance":
        bot.send_message(call.message.chat.id, "💰 **Add Balance**\n\nSend command:\n`/add USER_ID AMOUNT`\n\nExample:\n`/add 7192516189 500`", parse_mode="Markdown")
        bot.answer_callback_query(call.id)
    
    # Remove balance
    elif data == "remove_balance":
        bot.send_message(call.message.chat.id, "💸 **Remove Balance**\n\nSend command:\n`/remove USER_ID AMOUNT`\n\nExample:\n`/remove 7192516189 100`", parse_mode="Markdown")
        bot.answer_callback_query(call.id)
    
    # Add reseller
    elif data == "add_reseller":
        bot.send_message(call.message.chat.id, "👥 **Add Reseller**\n\nSend command:\n`/addreseller USER_ID`\n\nExample:\n`/addreseller 7192516189`", parse_mode="Markdown")
        bot.answer_callback_query(call.id)
    
    # Sold count
    elif data == "sold_count":
        sold_counts = {}
        total_sold = 0
        msg = "📊 **SOLD KEYS** 📊\n\n"
        
        for loader_id in LOADERS:
            msg += f"**{LOADERS[loader_id]['name']}:**\n"
            for dur in DURATIONS:
                count = sold_collection.count_documents({"loader": loader_id, "duration": dur})
                sold_counts[f"{loader_id}_{dur}"] = count
                total_sold += count
                if count > 0:
                    msg += f"  • {KEY_PRICES[loader_id][dur]['display']}: {count} sold\n"
            msg += "\n"
        
        msg += f"📦 Total Sold: {total_sold} keys"
        bot.send_message(call.message.chat.id, msg, parse_mode="Markdown")
        bot.answer_callback_query(call.id)
    
    # Sales report
    elif data == "sales_report":
        total_revenue = 0
        total_sold = 0
        msg = "📊 **SALES REPORT** 📊\n\n"
        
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
                    msg += f"  • {KEY_PRICES[loader_id][dur]['display']}: {sold_count} sold (₹{revenue})\n"
            
            msg += f"  📊 Total: {loader_sold} keys | ₹{loader_revenue}\n\n"
            total_sold += loader_sold
            total_revenue += loader_revenue
        
        # Get stock
        stock = get_cached_stock()
        available = sum(sum(stock[lid].values()) for lid in stock)
        
        msg += f"📦 **Overall:**\n"
        msg += f"• Available: {available} keys\n"
        msg += f"• Total Sold: {total_sold}\n"
        msg += f"• Total Revenue: ₹{total_revenue}\n"
        msg += f"📅 {datetime.now().strftime('%d %b %Y, %I:%M %p')}"
        
        bot.send_message(call.message.chat.id, msg, parse_mode="Markdown")
        bot.answer_callback_query(call.id)
    
    # Broadcast
    elif data == "broadcast_msg":
        bot.send_message(call.message.chat.id, "📢 **Broadcast**\n\nReply to a message with `/broadcast` to send to all users!")
        bot.answer_callback_query(call.id)
    
    # Reset stock
    elif data == "reset_stock":
        keyboard = telebot.types.InlineKeyboardMarkup()
        keyboard.add(telebot.types.InlineKeyboardButton("✅ CONFIRM", callback_data="confirm_reset"))
        keyboard.add(telebot.types.InlineKeyboardButton("❌ CANCEL", callback_data="close_panel"))
        bot.send_message(call.message.chat.id, "⚠️ **WARNING!** ⚠️\n\nThis will delete ALL keys!\nAre you sure?", reply_markup=keyboard)
        bot.answer_callback_query(call.id)
    
    # Confirm reset
    elif data == "confirm_reset":
        result = keys_collection.delete_many({})
        clear_stock_cache()
        
        # Clear folders
        for loader_id in LOADERS:
            for dur in DURATIONS:
                folder = os.path.join(KEYS_FOLDER, loader_id, dur)
                if os.path.exists(folder):
                    for f in os.listdir(folder):
                        os.remove(os.path.join(folder, f))
        
        bot.send_message(call.message.chat.id, f"✅ Reset complete! Deleted {result.deleted_count} keys.")
        bot.answer_callback_query(call.id)
    
    # Close panel
    elif data == "close_panel":
        bot.delete_message(call.message.chat.id, call.message.message_id)
        bot.answer_callback_query(call.id)

# =============== START BOT ===============
if __name__ == "__main__":
    print("=" * 50)
    print("🤖 BOT STARTING...")
    print("=" * 50)
    print(f"👑 Owners: {OWNER_IDS}")
    print(f"📦 Loaders: {len(LOADERS)}")
    print(f"💾 Database: MongoDB")
    print("=" * 50)
    
    # Sync keys
    sync_keys_from_mongodb()
    
    # Show stats
    total_keys = keys_collection.count_documents({"used": False})
    used_keys = keys_collection.count_documents({"used": True})
    resellers = users_collection.count_documents({"is_reseller": True})
    
    print(f"📊 Stats: {total_keys} available, {used_keys} used")
    print(f"👑 Resellers: {resellers}")
    print("=" * 50)
    print("✅ BOT IS RUNNING...")
    print("=" * 50)
    
    bot.infinity_polling()
