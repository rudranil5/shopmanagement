"""Texts in English and Bengali."""
from pathlib import Path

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
    "f_barcode": ("Barcode (scan; blank = generate)", "বারকোড (স্ক্যান করুন; ফাঁকা = নিজে তৈরি)"),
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
         hint_qty=("Click a quantity or a price to change it (quantity 0 removes the item).",
                   "পরিমাণ বা দাম বদলাতে ঘরে ক্লিক করুন (পরিমাণ 0 দিলে পণ্যটি বাদ যাবে)।"),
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


def t(key, *args):
    text = T[key][LANG]
    return text.format(*args) if args else text


def toggle():
    global LANG
    LANG = 1 - LANG
    LANG_FILE.write_text("bn" if LANG else "en")
