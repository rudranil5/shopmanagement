SHOP TILL - SETUP GUIDE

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

  CREATE USER 'shop'@'localhost' IDENTIFIED BY 'change-me';
  CREATE USER 'shop'@'127.0.0.1' IDENTIFIED BY 'change-me';
  GRANT ALL PRIVILEGES ON shopdb.* TO 'shop'@'localhost';
  GRANT ALL PRIVILEGES ON shopdb.* TO 'shop'@'127.0.0.1';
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
  pyinstaller --noconsole --name ShopTill --add-data "fonts;fonts" app.py
  (on Linux write "fonts:fonts" instead of "fonts;fonts")
  copy config.ini dist\ShopTill\
  Copy the dist\ShopTill folder to the shop computer. Python is not needed there,
  but the database server must be installed and steps 1 to 3 done.

MORE THAN ONE COUNTER
  Install the database on one computer only. On the other computers set host in
  config.ini to that computer's address and create the 'shop' user for those addresses.

BACKUP (do this often)
  mysqldump -u shop -p --no-tablespaces --result-file=backup.sql shopdb
  (MariaDB may name it mariadb-dump)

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
