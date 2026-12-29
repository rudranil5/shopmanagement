## SHOP TILL - SETUP GUIDE

WHAT THE APP NEEDS
  - Python 3.9 or newer (only to run from source; not needed on a computer using the built .exe)
  - A database server: MariaDB 10.3+ or MySQL 5.7+/8 (both work; tested on MariaDB 10.11)
  - A database user with full rights on one database (default: user "shop", database "shopdb")
  - Port 3306 on the same computer (or a shop server on your network)
  - The app creates the database tables itself on first start. Do not create tables by hand.
  - No internet is needed while the shop is working, only to download the installers once.

STEP 1  Install MariaDB (or MySQL) and note the root password you choose.
        Make sure the service is running (Windows: Services -> MariaDB).

STEP 2  Open "MariaDB Command Prompt" (Start menu) or "MySQL Command Line Client", log in as root
        and run these lines, using your own password in place of change-me:

  CREATE DATABASE shopdb CHARACTER SET utf8mb4;
  CREATE USER 'shop'@'localhost' IDENTIFIED BY 'use-a-unique-long-password';
  CREATE USER 'shop'@'127.0.0.1' IDENTIFIED BY 'use-a-unique-long-password';
  GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, DROP, INDEX, CREATE VIEW, SHOW VIEW
    ON shopdb.* TO 'shop'@'localhost';
  GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, DROP, INDEX, CREATE VIEW, SHOW VIEW
    ON shopdb.* TO 'shop'@'127.0.0.1';
  FLUSH PRIVILEGES;

STEP 3  Open config.ini and put the same password. Leave host = 127.0.0.1 and port = 3306
        unless your database runs on another computer or port.

STEP 4  Install Python 3, tick "Add Python to PATH". In this folder run:
          pip install -r requirements.txt
          python app.py
        If you ran an earlier version, set a new database name in config.ini.

LINUX (Ubuntu)
  sudo apt install python3-venv mariadb-server libxcb-cursor0
  sudo mariadb      (then run the lines from step 2)
  python3 -m venv venv && venv/bin/pip install -r requirements.txt && venv/bin/python app.py

IF THE APP SAYS IT CANNOT OPEN THE DATABASE (the message shows the error number)
  1045  Wrong password, or the user was not created. Redo steps 2 and 3.
  2003  The server is not running, or host/port in config.ini is wrong. Start the MariaDB service.
  1044  The user has no rights. Run the two GRANT lines again.
  Anything else: send the full message to your developer.

MAKE THE .EXE (Windows)
  pyinstaller --noconsole --name Dokaan --add-data "fonts;fonts" app.py
  (on Linux write "fonts:fonts" instead of "fonts;fonts")
  copy config.ini dist\Dokaan\
  Copy the dist\Dokaan folder to the shop computer. Python is not needed there,
  but the database server must be installed and steps 1 to 3 done.

MORE THAN ONE COUNTER
  Install the database on one computer only. On the other computers set host in
  config.ini to that computer's address and create the 'shop' user for those addresses.

BACKUP (do this often)
  Use the administrator-only Backup database button in Dokaan. It creates an
  encrypted .stbak file. Choose any backup encryption password and keep it separately; it cannot be recovered.
  Restore using the administrator-only Restore database button. Make a fresh backup first.

KEYS
  F1 Billing, F2 Stock in, F3 Current stock, F4 Batches and prices, F5 Transactions, F9 Complete sale
  Language button (bottom left) switches English and Bengali.
  Screen size: change ZOOM near the top of app.py (1.0 small, 1.3 default, 1.5 large).
  A Bengali font is bundled in the fonts folder, so keep that folder with the app.

BILLING
  The seller scans an item, or types its barcode, product ID or name and presses Enter.
  The small box on the right sets how many pieces. The list is the bill being made.

PRINTING
  Billing -> Print last bill, or Transactions -> select a sale row -> Print bill.
  A preview opens; choose your printer and press Print (or print to PDF).
  Put your shop name, address and phone in the [shop] part of config.ini.

BILLING DETAILS
  Typing in the scan box lists items whose name, seller, company, product ID, serial or barcode STARTS with the letters.
  Click a quantity or a price in the bill to change it (the price change applies to that bill only).
  The Stock left column shows what remains after this bill; red means below the warning level.
  Selling below the warning level asks for confirmation. Items with no stock left cannot be sold.

DATABASE LAYOUT (tables the app creates by itself)
  products    one row per item; PRIMARY KEY product_id (automatic, shown as P00001, P00002 ...);
              barcode (optional, unique), name, category, company, weight, unit, warning level
  batches     one row per purchase, linked to its product by product_id: seller, bill no., batch number,
              serial, quantity bought and left, buying price, MRP, selling price, expiry, remarks, date and time
  bills, sale_items   every sale, with the prices actually charged
  batch_view  a read-only view joining products and batches (used by the app; you can use it for reports)
  If your database was made by an earlier version, it is converted automatically on the next start.
  A copy of the old table is kept as batches_backup. Delete it later with: DROP TABLE batches_backup;

STOCK IN
  New item: fill the details; the Product ID is created when you save.
  Existing item: type a barcode, product ID or name, pick the item from the list; its details fill in
  and lock. Enter the quantity and the new batch details, then save.

BILLING (updated)
  Typing lists one entry per product (not per batch). Typing a serial number lists that exact batch.
  Choose with the mouse or Enter: one piece is added and the cursor jumps into that line's yellow Qty box.
  Type the number and press Enter, or use the arrows. The yellow Price box changes the price for this bill only.
  An exact barcode or product ID that stays typed for a moment is chosen by itself.
  A scanner (barcode then Enter) adds one piece and stays ready for the next scan; change Qty afterwards if needed.

CSV
  Current stock and Batches tabs: Export saves what is shown as a CSV file.
  Stock in: CSV template saves a sample file; Import CSV adds many purchases at once. All rows are checked first;
  if any row is wrong nothing is imported and the wrong rows are listed. Rows whose product_id, barcode (or name
  and company) match an existing item are added to it; others create new items.


SECURITY AND ACCOUNTS
  On first launch, create the first administrator account. There is no default password.
  Administrators can create employee accounts, reset passwords, enable/disable accounts,
  view the audit log, and make/restore encrypted manual database backups. All users can
  change their own password and log out. Employees can bill, view
  stock and transaction history, but cannot use stock-in or batch/price management.
  Passwords are stored as salted PBKDF2-HMAC-SHA256 hashes, not plaintext. There is no
  minimum-length or character-complexity rule: users may choose any password.
  The active config file remains %APPDATA%\ShopTill\config.ini on Windows, or
  ~/ShopTill/config.ini on Linux (kept this way to preserve existing installations). Keep its permissions restricted; it contains the DB password.
  Backups contain sensitive business data. Store them encrypted and restrict access.
  The audit log is an application-level record, not tamper-proof against a database administrator.
  Do not expose the MySQL/MariaDB server to the public internet.


## Recent interface and diagnostics updates
- The sign-in screen lets staff select an active account from a dropdown.
- First administrator setup explains that usernames must contain at least 3 characters.
- Administrator tools are grouped under **Admin Control**.
- The application icon is in `assets/ShopTill.ico`; the splash image is `assets/ShopTill.png`.
- Application errors are recorded in `log.txt` inside the Dokaan application data folder:
  - Windows: `%APPDATA%\\Dokaan\\log.txt`
  - Linux: `~/Dokaan/log.txt`
- Keep the `assets` and `fonts` folders beside the application source, or include them in the packaged build.

### Build with PyInstaller
Windows:
```powershell
pyinstaller --clean --noconfirm --windowed --onedir --name Dokaan --collect-all PySide6 --add-data "config.ini;." --add-data "fonts;fonts" --add-data "assets;assets" --icon "assets\\Dokaan.ico" app.py
```
Linux:
```bash
pyinstaller --clean --noconfirm --windowed --onedir --name Dokaan --collect-all PySide6 --add-data "config.ini:." --add-data "fonts:fonts" --add-data "assets:assets" --icon "assets/ShopTill.ico" app.py
```


UI UPDATE (v4)
  - The sign-in window opens maximized and uses a two-panel layout.
  - The Dokaan loading GIF is shown during startup and on the sign-in screen.
  - Administrator actions are grouped under one collapsible Admin Control option.
  - Admin Control, Change password, Logout and the language toggle are at the bottom of the sidebar.
  - Login and sidebar labels support English and Bengali.
  - Active users are selected from a readable account dropdown.
