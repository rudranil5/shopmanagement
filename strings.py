"""Texts in English and Bengali."""
from pathlib import Path

VERSION = 12  # app.py, db.py and strings.py must come from the same download

LANG_FILE = Path.home() / ".shoptill_lang"
LANG = 1 if LANG_FILE.exists() and LANG_FILE.read_text().strip() == "bn" else 0

T = {  # key: (English, Bengali)
    "billing": ("Billing", "বিলিং"), "stockin": ("Stock in", "স্টক এন্ট্রি"),
    "stock": ("Current stock", "বর্তমান স্টক"), "batches": ("Batches and prices", "ব্যাচ ও দাম"),
    "trans": ("Transactions", "লেনদেন"),
    "scan": ("Scan barcode, or type product ID or name, then Enter",
             "বারকোড স্ক্যান করুন, অথবা প্রোডাক্ট আইডি বা নাম লিখে Enter চাপুন"),
    "e_many": ("Several products match. Scan or type the Product ID:\n{0}",
               "একাধিক পণ্য মিলেছে। প্রোডাক্ট আইডি স্ক্যান বা টাইপ করুন:\n{0}"),
    "customer": ("Customer name (optional)", "ক্রেতার নাম (ঐচ্ছিক)"),
    "Cash": ("Cash", "নগদ"), "Card": ("Card", "কার্ড"), "UPI": ("UPI", "ইউপিআই"),
    "item": ("Item", "পণ্য"), "batch": ("Batch", "ব্যাচ"), "qty": ("Qty", "পরিমাণ"),
    "mrp": ("MRP", "এমআরপি"), "price": ("Price", "বিক্রয়মূল্য"), "amount": ("Amount", "মোট"),
    "mrp_total": ("MRP total", "মোট এমআরপি"), "discount": ("Discount", "ছাড়"),
    "complete": ("Complete sale  F9", "বিক্রি সম্পন্ন করুন  F9"), "clear": ("Clear bill", "বিল মুছুন"),
    "remove": ("Remove one", "একটি বাদ দিন"),
    "f_barcode": ("Barcode (scan it; optional)", "বারকোড (স্ক্যান করুন; ঐচ্ছিক)"),
    "f_name": ("Product name", "পণ্যের নাম"), "f_category": ("Category", "ক্যাটেগরি"),
    "f_supplier": ("Seller name", "বিক্রেতার নাম"), "f_invoice_no": ("Seller bill no.", "বিক্রেতার বিল নং"),
    "f_batch_code": ("Batch number (blank = automatic)", "ব্যাচ নম্বর (ফাঁকা = স্বয়ংক্রিয়)"),
    "f_serial_no": ("Serial number", "সিরিয়াল নম্বর"), "f_weight": ("Weight / size", "ওজন / পরিমাণ"),
    "f_unit": ("Unit", "একক"), "f_qty": ("Quantity bought", "কতটি কেনা হলো"),
    "f_buy": ("Buying price per piece ₹", "ক্রয়মূল্য (প্রতি পিস) ₹"), "f_mrp": ("MRP ₹", "এমআরপি ₹"),
    "f_sell": ("Selling price ₹", "বিক্রয়মূল্য ₹"),
    "f_expiry": ("Expiry (YYYY-MM-DD)", "মেয়াদ শেষ (YYYY-MM-DD)"),
    "f_reorder": ("Low-stock alert at", "স্টক কম হলে সতর্কতা (পরিমাণ)"),
    "autonote": ("Date, time and product ID are saved automatically.",
                 "তারিখ, সময় ও প্রোডাক্ট আইডি নিজে থেকেই সংরক্ষিত হয়।"),
    "save": ("Save stock", "স্টক সংরক্ষণ করুন"), "pid": ("Product ID", "প্রোডাক্ট আইডি"),
    "category": ("Category", "ক্যাটেগরি"), "weight": ("Weight", "ওজন"),
    "instock": ("In stock", "বর্তমান স্টক"), "costval": ("Stock value (cost)", "স্টকের ক্রয়মূল্য"),
    "sellval": ("Stock value (selling)", "স্টকের বিক্রয়মূল্য"), "status": ("Status", "অবস্থা"),
    "ok": ("OK", "ঠিক আছে"), "low": ("Low", "কম"), "out": ("Out of stock", "শেষ"),
    "sum_stock": ("Products: {0}   |   Stock value (cost): {1}   |   Low or out: {2}",
                  "পণ্য: {0}টি   |   স্টকের ক্রয়মূল্য: {1}   |   কম বা শেষ: {2}টি"),
    "search": ("Search name, barcode, ID, batch or seller", "খুঁজুন: নাম, বারকোড, আইডি, ব্যাচ বা বিক্রেতা"),
    "bought_on": ("Bought on", "ক্রয়ের সময়"), "seller": ("Seller", "বিক্রেতা"),
    "invoice": ("Bill no.", "বিল নং"), "serial": ("Serial", "সিরিয়াল"),
    "expiry": ("Expiry", "মেয়াদ"), "bought": ("Bought", "কেনা"), "left": ("Left", "বাকি"),
    "buy": ("Buy", "ক্রয়মূল্য"), "setprice": ("Set selling price", "বিক্রয়মূল্য পরিবর্তন করুন"),
    "askprice": ("New selling price for {0} (MRP {1})", "{0} এর নতুন বিক্রয়মূল্য (এমআরপি {1})"),
    "datetime": ("Date and time", "তারিখ ও সময়"), "type": ("Type", "ধরন"), "ref": ("Ref", "রেফ"),
    "profit": ("Profit", "লাভ"), "all": ("All", "সব"), "fbought": ("Stock in", "স্টক ইন"),
    "fsold": ("Sold", "বিক্রি"), "in": ("Stock in", "স্টক ইন"), "out_t": ("Sale", "বিক্রি"),
    "today": ("Today: {0} bills, sales {1}, profit {2}", "আজ: {0}টি বিল, বিক্রি {1}, লাভ {2}"),
    "export": ("Export CSV", "CSV এক্সপোর্ট"),
    "e_name": ("Product name is required.", "পণ্যের নাম দিতে হবে।"),
    "e_qty": ("Quantity must be a whole number, 1 or more.", "পরিমাণ ১ বা তার বেশি পূর্ণসংখ্যা হতে হবে।"),
    "e_num": ("'{0}' is not a valid number.", "'{0}' সঠিক সংখ্যা নয়।"),
    "e_mrp": ("Selling price cannot be above MRP.", "বিক্রয়মূল্য এমআরপি-র বেশি হতে পারবে না।"),
    "e_nostock": ("No sellable stock for {0}.", "{0} এর বিক্রির মতো স্টক নেই।"),
    "e_notenough": ("Not enough stock left for {0}.", "{0} এর স্টক যথেষ্ট নেই।"),
    "e_date": ("Write the expiry date as YYYY-MM-DD.", "মেয়াদের তারিখ YYYY-MM-DD ভাবে লিখুন।"),
    "saved": ("Saved", "সংরক্ষিত"),
    "added": ("{0} × {1} added.\nProduct ID: {2}", "{0} × {1} যোগ হয়েছে।\nপ্রোডাক্ট আইডি: {2}"),
    "sale_t": ("Sale saved", "বিক্রি সম্পন্ন"),
    "sale_ok": ("Bill {0} saved. Print the bill now?", "বিল {0} সংরক্ষিত হয়েছে। এখন প্রিন্ট করবেন?"),
    "r_bill": ("Bill", "বিল"), "r_total": ("Total", "মোট"), "r_saved": ("You saved", "আপনি সাশ্রয় করেছেন"),
    "r_cust": ("Customer", "ক্রেতা"),
    "dberr": ("Cannot open the database", "ডাটাবেস খোলা যায়নি"),
    "dbhelp": ("Check that MySQL is running and config.ini is correct.",
               "MySQL চালু আছে কিনা এবং config.ini ঠিক আছে কিনা দেখুন।"),
}

T.update(yes=("Yes", "হ্যাঁ"), no=("No", "না"))
T.update(print=("Print bill", "বিল প্রিন্ট করুন"), print_last=("Print last bill", "শেষ বিল প্রিন্ট করুন"),
         hint_qty=("Change the yellow Qty and Price boxes with the arrows or by typing (Qty 0 removes the item).",
                   "হলুদ পরিমাণ ও দামের ঘর তীর চিহ্ন দিয়ে বা লিখে বদলান (পরিমাণ 0 দিলে পণ্যটি বাদ যাবে)।"),
         no_bill=("There is no bill to print yet.", "প্রিন্ট করার মতো বিল এখনও নেই।"),
         e_nobill=("Select a sale row first.", "আগে একটি বিক্রির সারি বেছে নিন।"),
         r_no=("Bill No.", "বিল নং"), r_pay=("Payment", "পেমেন্ট"),
         r_thanks=("Thank you. Visit again!", "ধন্যবাদ। আবার আসবেন!"))

T.update(company=("Company", "কোম্পানি"), remarks=("Remarks", "মন্তব্য"), stock_left=("Stock left", "স্টক বাকি"),
         f_company=("Company / brand", "কোম্পানি / ব্র্যান্ড"), f_remarks=("Remarks (optional)", "মন্তব্য (ঐচ্ছিক)"),
         warn_t=("Low stock", "স্টক কম"),
         warn_low=("Only {1} of {0} will be left, below the warning level of {2}.\nStill want to sell?",
                   "{0} এর মাত্র {1}টি বাকি থাকবে, যা সতর্কতার সীমা {2}-এর নিচে।\nতবুও বিক্রি করবেন?"),
         warn_line=("Below warning level: {0}", "সতর্কতার সীমার নিচে: {0}"))

T.update(mode_new=("New item", "নতুন পণ্য"), mode_old=("Existing item", "আগের পণ্য"),
         hint_new=("New item: fill in the details. A Product ID is created when you save.",
                   "নতুন পণ্য: তথ্য লিখুন। সংরক্ষণ করলে প্রোডাক্ট আইডি নিজে থেকে তৈরি হবে।"),
         hint_old=("Existing item: type a barcode, product ID or name and pick the item from the list. "
                   "Its details fill in automatically.",
                   "আগের পণ্য: বারকোড, প্রোডাক্ট আইডি বা নাম লিখে তালিকা থেকে পণ্যটি বেছে নিন। বাকি তথ্য নিজে থেকেই ভরে যাবে।"),
         pid_is=("Product ID: {0}", "প্রোডাক্ট আইডি: {0}"),
         e_pick=("Pick the item from the list that appears while you type its barcode or name.",
                 "বারকোড বা নাম লেখার সময় যে তালিকা আসে, সেখান থেকে পণ্যটি বেছে নিন।"),
         e_dupe=("This barcode already belongs to {0} {1}. Use Existing item to add stock to it.",
                 "এই বারকোড আগে থেকেই {0} {1} এর। স্টক যোগ করতে 'আগের পণ্য' বেছে নিন।"),
         e_none=("No existing item matches that barcode or product ID.",
                 "এই বারকোড বা প্রোডাক্ট আইডি দিয়ে কোনো পণ্য পাওয়া যায়নি।"),
         clear_form=("Clear form", "ফর্ম মুছুন"))

T.update(barcode=("Barcode", "বারকোড"), import_csv=("Import CSV", "CSV ইমপোর্ট"),
         template_csv=("CSV template", "CSV টেমপ্লেট"),
         warn_same_t=("Item already exists", "পণ্যটি আগে থেকেই আছে"),
         warn_same=("{0} is already an item with the same name and company.\nAdd this stock to it instead of creating a new item?",
                    "একই নাম ও কোম্পানির পণ্য {0} আগে থেকেই আছে।\nনতুন পণ্য না বানিয়ে এই স্টক সেটির সাথে যোগ করবেন?"),
         imp_ok=("{0} rows imported, {1} new items created.", "{0}টি সারি ইমপোর্ট হয়েছে, নতুন পণ্য তৈরি হয়েছে {1}টি।"),
         imp_bad=("Nothing was imported. Please fix these rows and try again:\n{0}",
                  "কিছুই ইমপোর্ট হয়নি। এই সারিগুলো ঠিক করে আবার চেষ্টা করুন:\n{0}"),
         imp_row=("Row {0}: {1}", "সারি {0}: {1}"), imp_empty=("The file has no rows.", "ফাইলে কোনো সারি নেই।"),
         e_pid=("Product ID {0} does not exist.", "প্রোডাক্ট আইডি {0} পাওয়া যায়নি।"))

T.update(
    login_title=("Sign in to Shop Till", "Shop Till-এ সাইন ইন করুন"),
    login_hint=("Enter your username and password.", "আপনার ইউজারনেম ও পাসওয়ার্ড দিন।"),
    username=("Username", "ইউজারনেম"), password=("Password", "পাসওয়ার্ড"),
    confirm_pw=("Repeat password", "পাসওয়ার্ড আবার লিখুন"), login_btn=("Sign in", "সাইন ইন"),
    quit=("Quit", "বন্ধ করুন"), ok=("OK", "ঠিক আছে"), cancel=("Cancel", "বাতিল"),
    create=("Create account", "অ্যাকাউন্ট তৈরি করুন"),
    e_login=("Wrong username or password, or the account is locked for a few minutes.",
             "ইউজারনেম বা পাসওয়ার্ড ভুল, অথবা অ্যাকাউন্ট কয়েক মিনিটের জন্য লক করা আছে।"),
    setup_title=("Create the owner account", "মালিকের অ্যাকাউন্ট তৈরি করুন"),
    setup_hint=("This is the first start. Choose a username and a strong password for the shop owner. "
                "There is no default password.",
                "এটি প্রথমবার চালু করা হচ্ছে। মালিকের জন্য একটি ইউজারনেম ও শক্তিশালী পাসওয়ার্ড বেছে নিন। কোনো ডিফল্ট পাসওয়ার্ড নেই।"),
    e_pw_short=("The password needs at least 10 characters, including a letter and a number, and must not be "
                "a common password or the username.",
                "পাসওয়ার্ডে অন্তত 10টি অক্ষর থাকতে হবে, তাতে অক্ষর ও সংখ্যা দুটোই লাগবে; এটি সাধারণ পাসওয়ার্ড বা ইউজারনেম হতে পারবে না।"),
    e_pw_match=("The two passwords are different.", "দুটি পাসওয়ার্ড মেলেনি।"),
    e_user_bad=("Username: 3 to 30 letters, numbers, dots or underscores.",
                "ইউজারনেমে 3 থেকে 30টি ইংরেজি অক্ষর, সংখ্যা, ডট বা আন্ডারস্কোর থাকতে পারবে।"),
    e_user_taken=("That username already exists.", "এই ইউজারনেম আগে থেকেই আছে।"),
    e_old_pw=("The current password is wrong.", "বর্তমান পাসওয়ার্ড ভুল।"),
    e_pw_same=("The new password must be different from the current one.",
               "নতুন পাসওয়ার্ড বর্তমানটির থেকে আলাদা হতে হবে।"),
    e_self=("You cannot disable your own account.", "নিজের অ্যাকাউন্ট বন্ধ করা যাবে না।"),
    e_last_owner=("There must always be at least one active owner.", "অন্তত একজন সক্রিয় মালিক সবসময় থাকতে হবে।"),
    e_denied=("Only the owner can do this.", "শুধু মালিক এটি করতে পারবেন।"),
    e_pick_user=("Select a user first.", "আগে একজন ব্যবহারকারী বেছে নিন।"),
    lock_title=("Screen locked", "স্ক্রিন লক করা আছে"),
    lock_hint=("The screen locked after {0} minutes without use. Enter your password to continue. Your bill is kept.",
               "{0} মিনিট ব্যবহার না করায় স্ক্রিন লক হয়েছে। চালিয়ে যেতে পাসওয়ার্ড দিন। আপনার বিল ঠিকই আছে।"),
    unlock=("Unlock", "আনলক"), logout=("Log out", "লগ আউট"),
    logout_bill=("The bill has items that are not sold yet. Log out and discard them?",
                 "বিলে এমন পণ্য আছে যা এখনও বিক্রি হয়নি। লগ আউট করে সেগুলো বাদ দেবেন?"),
    signed_in=("Signed in: {0} ({1})", "সাইন ইন: {0} ({1})"), role_owner=("Owner", "মালিক"),
    role_staff=("Staff", "কর্মী"), change_pw=("Change my password", "আমার পাসওয়ার্ড বদলান"),
    old_pw=("Current password", "বর্তমান পাসওয়ার্ড"), new_pw=("New password", "নতুন পাসওয়ার্ড"),
    pw_changed=("Password changed.", "পাসওয়ার্ড বদলানো হয়েছে।"),
    must_change_hint=("You must choose a new password before you continue.",
                      "চালিয়ে যাওয়ার আগে একটি নতুন পাসওয়ার্ড বেছে নিন।"),
    admin=("Admin", "অ্যাডমিন"), users=("Users", "ব্যবহারকারী"), activity=("Activity log", "কার্যকলাপের তালিকা"),
    add_user=("Add user", "ব্যবহারকারী যোগ করুন"), reset_pw=("Reset password", "পাসওয়ার্ড রিসেট"),
    toggle_user=("Disable / enable", "চালু / বন্ধ করুন"), user=("User", "ব্যবহারকারী"), role=("Role", "ভূমিকা"),
    active=("Active", "সক্রিয়"), disabled=("Disabled", "বন্ধ"), last_login=("Last sign-in", "শেষ সাইন ইন"),
    when=("Time", "সময়"), action=("Action", "কাজ"), detail=("Details", "বিবরণ"),
    reset_t=("Reset password for {0}", "{0}-এর পাসওয়ার্ড রিসেট"),
    reset_hint=("They must choose their own new password at the next sign-in.",
                "পরের বার সাইন ইন করার সময় তাঁকে নিজের নতুন পাসওয়ার্ড বেছে নিতে হবে।"),
    backup=("Encrypted backup", "এনক্রিপ্টেড ব্যাকআপ"), restore=("Restore backup", "ব্যাকআপ থেকে ফেরত আনুন"),
    backup_hint=("The backup file is encrypted with this password. Keep it safe: without it the backup cannot be "
                 "opened. User accounts are not included.",
                 "ব্যাকআপ ফাইলটি এই পাসওয়ার্ড দিয়ে এনক্রিপ্ট হবে। সযত্নে রাখুন: এটি ছাড়া ব্যাকআপ খোলা যাবে না। ব্যবহারকারীর অ্যাকাউন্ট ব্যাকআপে থাকে না।"),
    backup_pw=("Backup password", "ব্যাকআপের পাসওয়ার্ড"), backup_ok=("Backup saved.", "ব্যাকআপ সংরক্ষিত হয়েছে।"),
    restore_hint=("Restoring REPLACES all current stock, bills and sales with the backup. Type RESTORE to confirm.",
                  "ফেরত আনলে বর্তমান সব স্টক, বিল ও বিক্রির তথ্য ব্যাকআপ দিয়ে বদলে যাবে। নিশ্চিত করতে RESTORE লিখুন।"),
    restore_word=("Confirmation", "নিশ্চিতকরণ"), restored=("Backup restored.", "ব্যাকআপ ফেরত আনা হয়েছে।"),
    e_restore_word=("Type RESTORE exactly to continue.", "চালিয়ে যেতে ঠিক RESTORE লিখুন।"),
    e_backup=("Could not open the backup: wrong password, or the file is damaged or not a Shop Till backup.",
              "ব্যাকআপ খোলা যায়নি: পাসওয়ার্ড ভুল, অথবা ফাইলটি নষ্ট বা Shop Till-এর ব্যাকআপ নয়।"),
    sum_stock_staff=("Products: {0}   |   Low or out: {1}", "পণ্য: {0}টি   |   কম বা শেষ: {1}টি"),
    hint_qty_staff=("Change the yellow Qty box with the arrows or by typing (Qty 0 removes the item).",
                    "হলুদ পরিমাণের ঘর তীর চিহ্ন দিয়ে বা লিখে বদলান (পরিমাণ 0 দিলে পণ্যটি বাদ যাবে)।"),
    sec_t=("Security warning", "নিরাপত্তা সতর্কতা"),
    warn_cfg=("config.ini still has the sample database password. Change it as described in README (SECURITY).",
              "config.ini-তে এখনও নমুনা ডাটাবেস পাসওয়ার্ড আছে। README-র (SECURITY) নির্দেশমতো এটি বদলান।"))


def t(key, *args):
    text = T[key][LANG]
    return text.format(*args) if args else text


def toggle():
    global LANG
    LANG = 1 - LANG
    LANG_FILE.write_text("bn" if LANG else "en")
