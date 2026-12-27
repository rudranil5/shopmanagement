"""Shop Till: stock and billing, English and Bengali. Run: python app.py"""
import csv
import html
import sys
import webbrowser
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

import customtkinter as ctk

import db

GREEN, GOLD = "#0f5c43", "#f2b01e"
FAMILY = "Nirmala UI" if sys.platform == "win32" else "Noto Sans"  # has Bengali letters and ₹
KEYS = ["billing", "stockin", "stock", "batches", "trans"]
FIELDS = ["barcode", "name", "category", "supplier", "invoice_no", "batch_code", "serial_no",
          "weight", "unit", "qty", "buy", "mrp", "sell", "expiry", "reorder"]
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
    "sale_ok": ("Bill {0} saved. Open the receipt to print?", "বিল {0} সংরক্ষিত হয়েছে। রসিদ খুলবেন?"),
    "r_bill": ("Bill", "বিল"), "r_total": ("Total", "মোট"), "r_saved": ("You saved", "আপনি সাশ্রয় করেছেন"),
    "r_cust": ("Customer", "ক্রেতা"),
    "dberr": ("Cannot open the database", "ডাটাবেস খোলা যায়নি"),
    "dbhelp": ("Check that MySQL is running and config.ini is correct.",
               "MySQL চালু আছে কিনা এবং config.ini ঠিক আছে কিনা দেখুন।"),
}


def t(key, *args):
    text = T[key][LANG]
    return text.format(*args) if args else text


def fn(size, bold=False):
    return (FAMILY, size, "bold") if bold else (FAMILY, size)


def money(v):
    return f"₹{v:,.2f}"


def num(text, places="0.01", empty_ok=False):
    text = text.strip()
    if empty_ok and not text:
        return None
    try:
        v = Decimal(text)
        if not v.is_finite() or v < 0:
            raise InvalidOperation
    except InvalidOperation:
        raise ValueError(t("e_num", text))
    return v.quantize(Decimal(places))


def button(parent, text, command, **kw):
    style = dict(fg_color=GREEN, hover_color="#0a4432", height=40, font=fn(15, True))
    style.update(kw)
    return ctk.CTkButton(parent, text=text, command=command, **style)


def table(parent, heads, widths=None):
    box = ctk.CTkFrame(parent)
    tree = ttk.Treeview(box, columns=list(range(len(heads))), show="headings")
    for i, h in enumerate(heads):
        tree.heading(i, text=h)
        tree.column(i, width=(widths or {}).get(i, 110), anchor="w")
    bar = ttk.Scrollbar(box, command=tree.yview)
    tree.configure(yscrollcommand=bar.set)
    bar.pack(side="right", fill="y")
    tree.pack(fill="both", expand=True)
    box.pack(fill="both", expand=True, pady=8)
    tree.tag_configure("low", background="#ffe3b0")
    tree.tag_configure("out", background="#ffc9c4")
    return tree


def fill(tree, rows):
    tree.delete(*tree.get_children())
    for iid, values, *tag in rows:
        tree.insert("", "end", iid=str(iid), values=values, tags=tag)


def when(dt):
    return f"{dt:%d-%m-%Y %H:%M}"


def wt(row):
    return f"{row['weight']:g} {row['unit']}" if row["weight"] is not None else ""


class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("Shop Till")
        self.geometry("1280x740")
        self.minsize(1000, 620)
        self.bill = {}  # lines of the bill being made: batch id -> [batch row, qty]
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("Treeview", rowheight=32, font=fn(11))
        style.configure("Treeview.Heading", font=fn(11, True))
        style.map("Treeview", background=[("selected", GREEN)])
        for n, key in enumerate(KEYS, 1):
            self.bind(f"<F{n}>", lambda _e, k=key: self.show(k))
        self.bind("<F9>", lambda _e: self.complete_sale())
        self.build_ui("billing")

    def report_callback_exception(self, exc, value, trace):
        messagebox.showerror("Shop Till", str(value))

    def build_ui(self, start):
        for w in self.winfo_children():
            w.destroy()
        side = ctk.CTkFrame(self, width=220, corner_radius=0, fg_color=GREEN)
        side.pack(side="left", fill="y")
        ctk.CTkLabel(side, text="Shop Till", font=fn(26, True), text_color="white").pack(pady=24)
        self.main = ctk.CTkFrame(self, fg_color="transparent")
        self.main.pack(side="left", fill="both", expand=True, padx=20, pady=16)
        build = dict(billing=self.build_billing, stockin=self.build_stock_in, stock=self.build_stock,
                     batches=self.build_batches, trans=self.build_trans)
        self.pages, self.nav = {}, {}
        for n, key in enumerate(KEYS, 1):
            self.nav[key] = button(side, f"{t(key)}   F{n}", lambda k=key: self.show(k))
            self.nav[key].pack(fill="x", padx=14, pady=5)
            self.pages[key] = ctk.CTkFrame(self.main, fg_color="transparent")
            ctk.CTkLabel(self.pages[key], text=t(key), font=fn(26, True)).pack(anchor="w")
            build[key](self.pages[key])
        button(side, "বাংলা" if LANG == 0 else "English",
               lambda: self.after(150, self.toggle_lang), fg_color=GOLD,
               text_color="black").pack(side="bottom", fill="x", padx=14, pady=16)
        self.show(start)

    def toggle_lang(self):
        global LANG
        LANG = 1 - LANG
        LANG_FILE.write_text("bn" if LANG else "en")
        self.build_ui(self.current)

    def show(self, key):
        for k, page in self.pages.items():
            page.pack_forget()
            on = k == key
            self.nav[k].configure(fg_color=GOLD if on else GREEN, text_color="black" if on else "white")
        self.current = key
        self.pages[key].pack(fill="both", expand=True)
        {"billing": lambda: self.scan.focus_set(), "stockin": lambda: self.fields["barcode"].focus_set(),
         "stock": self.load_stock, "batches": self.load_batches, "trans": self.load_trans}[key]()

    # ---------- Billing ----------
    def build_billing(self, page):
        top = ctk.CTkFrame(page, fg_color="transparent")
        top.pack(fill="x", pady=6)
        self.qty_box = ctk.CTkEntry(top, height=52, width=90, font=fn(20), placeholder_text=t("qty"))
        self.qty_box.pack(side="right", padx=(8, 0))
        self.scan = ctk.CTkEntry(top, height=52, font=fn(20), placeholder_text=t("scan"))
        self.scan.pack(side="left", fill="x", expand=True)
        self.scan.bind("<Return>", self.add_item)
        row = ctk.CTkFrame(page, fg_color="transparent")
        row.pack(fill="x")
        self.customer = ctk.CTkEntry(row, height=36, width=320, placeholder_text=t("customer"))
        self.customer.pack(side="left")
        self.modes = [t(m) for m in ("Cash", "Card", "UPI")]
        self.pay = ctk.CTkOptionMenu(row, values=self.modes, height=36, fg_color=GREEN)
        self.pay.pack(side="left", padx=10)
        foot = ctk.CTkFrame(page)
        foot.pack(side="bottom", fill="x")
        self.saving = ctk.CTkLabel(foot, text="", font=fn(16), justify="left")
        self.saving.pack(side="left", padx=20, pady=12)
        button(foot, t("complete"), self.complete_sale, fg_color=GOLD, text_color="black").pack(side="right", padx=10)
        button(foot, t("clear"), self.clear_bill, width=90).pack(side="right")
        button(foot, t("remove"), self.remove_one).pack(side="right", padx=10)
        self.payable = ctk.CTkLabel(foot, text="", font=fn(36, True))
        self.payable.pack(side="right", padx=20)
        self.bill_tree = table(page, [t(k) for k in ("item", "batch", "qty", "mrp", "price", "amount")],
                               {0: 260})
        self.draw_bill()

    def add_item(self, _event=None):
        code = self.scan.get().strip()
        count = self.qty_box.get().strip() or "1"
        self.scan.delete(0, "end")
        self.qty_box.delete(0, "end")
        if not code:
            return
        if not count.isdecimal() or int(count) < 1:
            raise ValueError(t("e_qty"))
        count = int(count)
        rows = db.sellable(code)
        if not rows:  # not a barcode or ID: try the product name
            rows = db.sellable_by_name(code)
            found = {r["product_id"]: r["name"] for r in rows}
            if len(found) > 1:
                raise ValueError(t("e_many", "\n".join(f"{p}  {n}" for p, n in list(found.items())[:8])))
        have = lambda b: self.bill[b["id"]][1] if b["id"] in self.bill else 0
        if not rows or sum(b["qty_left"] - have(b) for b in rows) < count:
            raise ValueError(t("e_nostock", code))
        for b in rows:  # oldest batch first
            take = min(count, b["qty_left"] - have(b))
            if take > 0:
                self.bill.setdefault(b["id"], [b, 0])[1] += take
                count -= take
        self.draw_bill()

    def remove_one(self):
        for iid in self.bill_tree.selection():
            line = self.bill[int(iid)]
            line[1] -= 1
            if line[1] == 0:
                del self.bill[int(iid)]
        self.draw_bill()

    def clear_bill(self):
        self.bill.clear()
        self.draw_bill()

    def draw_bill(self):
        fill(self.bill_tree, [(i, (b["name"], b["batch_code"], q, money(b["mrp"]), money(b["sell"]),
                                   money(b["sell"] * q))) for i, (b, q) in self.bill.items()])
        mrp = sum((b["mrp"] * q for b, q in self.bill.values()), Decimal(0))
        total = sum((b["sell"] * q for b, q in self.bill.values()), Decimal(0))
        pct = (mrp - total) / mrp * 100 if mrp else 0
        self.saving.configure(text=f"{t('mrp_total')}: {money(mrp)}\n"
                                   f"{t('discount')}: {money(mrp - total)} ({pct:.1f}%)")
        self.payable.configure(text=money(total))

    def complete_sale(self):
        if self.current != "billing" or not self.bill:
            return
        lines = [tuple(v) for v in self.bill.values()]
        mode = ("Cash", "Card", "UPI")[self.modes.index(self.pay.get())]
        customer = self.customer.get().strip()
        try:
            bill = db.checkout(lines, customer, mode)
        except LookupError as e:
            raise ValueError(t("e_notenough", e.args[0]))
        self.clear_bill()
        self.customer.delete(0, "end")
        if messagebox.askyesno(t("sale_t"), t("sale_ok", bill)):
            self.receipt(bill, lines, customer)
        self.scan.focus_set()

    def receipt(self, bill, lines, customer):
        rows = "".join(f"<tr><td>{html.escape(b['name'])}</td><td>{q}</td><td>{money(b['mrp'])}</td>"
                       f"<td>{money(b['sell'])}</td><td>{money(b['sell'] * q)}</td></tr>" for b, q in lines)
        total = sum(b["sell"] * q for b, q in lines)
        saved = sum(b["mrp"] * q for b, q in lines) - total
        who = f"<p>{t('r_cust')}: {html.escape(customer)}</p>" if customer else ""
        folder = Path.home() / "ShopTillReceipts"
        folder.mkdir(exist_ok=True)
        path = folder / f"bill_{bill}.html"
        path.write_text(
            f"<meta charset='utf-8'><body style='font-family:sans-serif'><h2>{t('r_bill')} {bill}</h2>"
            f"<p>{when(datetime.now())}</p>{who}<table cellpadding='4'><tr>"
            + "".join(f"<th>{t(k)}</th>" for k in ("item", "qty", "mrp", "price", "amount"))
            + f"</tr>{rows}</table><h3>{t('r_total')} {money(total)}<br>{t('r_saved')} {money(saved)}</h3>",
            encoding="utf-8")
        webbrowser.open(path.as_uri())

    # ---------- Stock in ----------
    def build_stock_in(self, page):
        ctk.CTkLabel(page, text=t("autonote"), font=fn(13)).pack(anchor="w")
        form = ctk.CTkFrame(page)
        form.pack(fill="x", pady=8)
        self.fields = {}
        for n, key in enumerate(FIELDS):
            r, c = divmod(n, 3)
            form.grid_columnconfigure(c, weight=1)
            ctk.CTkLabel(form, text=t("f_" + key)).grid(row=r * 2, column=c, sticky="w", padx=14, pady=(6, 0))
            if key == "unit":
                w = ctk.CTkOptionMenu(form, values=["g", "kg", "ml", "L", "pcs"], height=38, fg_color=GREEN)
            else:
                w = ctk.CTkEntry(form, height=38, font=fn(14))
            w.grid(row=r * 2 + 1, column=c, sticky="ew", padx=14)
            self.fields[key] = w
        self.fields["unit"].set("g")
        self.fields["barcode"].bind("<Return>", self.prefill)
        button(page, t("save"), self.save_stock).pack(anchor="e", pady=10)

    def set_field(self, key, value):
        w = self.fields[key]
        if key == "unit":
            w.set(value or "g")
        else:
            w.delete(0, "end")
            w.insert(0, "" if value is None else f"{value:g}" if isinstance(value, Decimal) else str(value))

    def prefill(self, _event=None):
        code = self.fields["barcode"].get().strip()
        found = db.query("SELECT * FROM batches WHERE barcode=%s OR product_id=%s ORDER BY id DESC LIMIT 1",
                         (code, code))
        if found:
            for k in ("name", "category", "supplier", "weight", "unit", "reorder", "buy", "mrp", "sell"):
                self.set_field(k, found[0][k])
            self.fields["qty"].focus_set()
        else:
            self.fields["name"].focus_set()

    def save_stock(self):
        d = {k: (w.get() if k == "unit" else w.get().strip()) for k, w in self.fields.items()}
        if not d["name"]:
            raise ValueError(t("e_name"))
        if not d["qty"].isdecimal() or int(d["qty"]) < 1:
            raise ValueError(t("e_qty"))
        if d["reorder"] and not d["reorder"].isdecimal():
            raise ValueError(t("e_num", d["reorder"]))
        d["qty"] = d["qty_left"] = int(d["qty"])
        d["reorder"] = int(d["reorder"] or 5)
        d["weight"] = num(d["weight"], "0.001", True)
        for k in ("buy", "mrp", "sell"):
            d[k] = num(d[k])
        if d["sell"] > d["mrp"]:
            raise ValueError(t("e_mrp"))
        try:
            d["expiry"] = date.fromisoformat(d["expiry"]) if d["expiry"] else None
        except ValueError:
            raise ValueError(t("e_date"))
        d["batch_code"] = d["batch_code"] or f"B{datetime.now():%y%m%d%H%M%S}"
        pid = db.add_batch(d)
        for k in FIELDS:
            self.set_field(k, "")
        self.fields["barcode"].focus_set()
        messagebox.showinfo(t("saved"), t("added", d["qty"], d["name"], pid))

    # ---------- Current stock ----------
    def build_stock(self, page):
        self.sum_label = ctk.CTkLabel(page, text="", font=fn(15, True))
        self.sum_label.pack(anchor="w")
        self.s_search = ctk.CTkEntry(page, height=40, font=fn(14), placeholder_text=t("search"))
        self.s_search.pack(fill="x", pady=6)
        self.s_search.bind("<KeyRelease>", lambda _e: self.load_stock())
        self.stock_tree = table(page, [t(k) for k in ("pid", "item", "category", "weight", "instock",
                                                      "costval", "sellval", "status")], {1: 240})

    def load_stock(self):
        q = self.s_search.get().strip().lower()
        rows, cost, flagged = [], Decimal(0), 0
        for r in db.stock_summary():
            if q not in f"{r['name']} {r['product_id']} {r['barcode']} {r['category'] or ''}".lower():
                continue
            left = int(r["left_qty"])
            state = "out" if left == 0 else "low" if left < r["reorder"] else "ok"
            flagged += state != "ok"
            cost += r["cost_value"]
            rows.append((r["product_id"], (r["product_id"], r["name"], r["category"] or "", wt(r), left,
                                           money(r["cost_value"]), money(r["sell_value"]), t(state)), state))
        fill(self.stock_tree, rows)
        self.sum_label.configure(text=t("sum_stock", len(rows), money(cost), flagged))

    # ---------- Batches ----------
    def build_batches(self, page):
        self.b_search = ctk.CTkEntry(page, height=40, font=fn(14), placeholder_text=t("search"))
        self.b_search.pack(fill="x", pady=6)
        self.b_search.bind("<KeyRelease>", lambda _e: self.load_batches())
        button(page, t("setprice"), self.set_price).pack(side="bottom", anchor="e")
        self.batch_tree = table(page, [t(k) for k in ("pid", "item", "batch", "serial", "bought_on", "seller",
                                                      "invoice", "expiry", "bought", "left", "buy", "mrp", "price")],
                                {1: 200})
        self.batch_tree.bind("<Double-1>", lambda _e: self.set_price())

    def load_batches(self):
        self.batch_rows = {r["id"]: r for r in db.stock(self.b_search.get().strip())}
        fill(self.batch_tree, [(i, (r["product_id"], r["name"], r["batch_code"], r["serial_no"] or "",
                                    when(r["created"]), r["supplier"] or "", r["invoice_no"] or "",
                                    r["expiry"] or "", r["qty"], r["qty_left"], money(r["buy"]),
                                    money(r["mrp"]), money(r["sell"])),
                                "out" if r["qty_left"] == 0 else "low" if r["qty_left"] < r["reorder"] else "")
                               for i, r in self.batch_rows.items()])

    def set_price(self):
        chosen = self.batch_tree.selection()
        if not chosen:
            return
        row = self.batch_rows[int(chosen[0])]
        text = simpledialog.askstring(t("setprice"), t("askprice", row["name"], money(row["mrp"])))
        if text is None:
            return
        price = num(text)
        if price > row["mrp"]:
            raise ValueError(t("e_mrp"))
        db.execute("UPDATE batches SET sell=%s WHERE id=%s", (price, row["id"]))
        if row["id"] in self.bill:
            self.bill[row["id"]][0]["sell"] = price
            self.draw_bill()
        self.load_batches()

    # ---------- Transactions ----------
    def build_trans(self, page):
        self.t_summary = ctk.CTkLabel(page, text="", font=fn(15, True))
        self.t_summary.pack(anchor="w", pady=4)
        self.filters = [t("all"), t("fbought"), t("fsold")]
        self.seg = ctk.CTkSegmentedButton(page, values=self.filters, command=lambda _v: self.load_trans(),
                                          selected_color=GREEN)
        self.seg.set(self.filters[0])
        self.seg.pack(anchor="w")
        button(page, t("export"), self.export).pack(side="bottom", anchor="e")
        self.trans_tree = table(page, [t(k) for k in ("datetime", "type", "ref", "item", "qty", "price",
                                                      "amount", "profit")], {3: 240})

    def load_trans(self):
        d = db.today()
        self.t_summary.configure(text=t("today", d["bills"], money(d["total"]), money(d["profit"])))
        want = (None, "in", "out")[self.filters.index(self.seg.get())]
        self.trans_rows = [r for r in db.transactions() if want in (None, r["kind"])]
        fill(self.trans_tree, [(n, (when(r["created"]), t("in" if r["kind"] == "in" else "out_t"), r["ref"],
                                    r["name"], r["qty"], money(r["price"]), money(r["amount"]),
                                    "" if r["profit"] is None else money(r["profit"])))
                               for n, r in enumerate(self.trans_rows)])

    def export(self):
        path = filedialog.asksaveasfilename(defaultextension=".csv", initialfile="transactions.csv")
        if self.trans_rows and path:
            with open(path, "w", newline="", encoding="utf-8-sig") as f:
                out = csv.DictWriter(f, fieldnames=self.trans_rows[0].keys())
                out.writeheader()
                out.writerows(self.trans_rows)


if __name__ == "__main__":
    ctk.set_appearance_mode("light")
    try:
        db.init()
    except Exception as error:
        messagebox.showerror(t("dberr"), f"{error}\n\n{t('dbhelp')}")
    else:
        App().mainloop()
