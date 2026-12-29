# Dokaan – Unit-aware Stock Entry and Billing Update

This package contains the complete Dokaan desktop application project, including the application modules, Bengali translations, assets, database code, stock CSV template, and Windows / Kali Linux build workflows.

## What changed in this update

### 1. Clear stock-measurement choices
The Stock in screen now has three visible choices:

- **Regular item (with MRP):** stock is counted as units / pieces and MRP is required.
- **Loose item – units / pieces:** enter the number bought (for example, 200 eggs); buying and selling prices are per piece. MRP is not used.
- **Loose item – by weight:** enter the total weight bought in kilograms (for example, 200 kg masoor dal); buying and selling prices are per 100 g. MRP is not used.

The screen keeps both input panels visible. The selected panel is active and the other panel is disabled and visually dimmed. The product **Unit** field is separate and is never changed when switching between pieces and weight.

### 2. Billing shows the unit explicitly
The editable quantity control displays `pcs` for piece-counted products. For weight-counted products it displays grams and shows the equivalent kilograms beside it, for example `250 g (0.25 kg)`. Stock remaining, suggestions, transactions, batch view, and printed receipts use the same unit-aware labels.

For weight-counted items, type the weight in grams during billing. The application stores stock internally in grams. Buying and selling prices are per 100 g.

Example: 250 g at ₹15 per 100 g = ₹37.50.

### 3. Bengali interface
All new stock-mode buttons, panel headings, help text, billing units, price bases, tooltips, and quantity errors have Bengali translations. Use the language toggle to switch between English and Bengali.

### 4. Price editing and calculations
The batch price editor no longer compares a loose item's price against an MRP of zero. Loose-piece prices remain per piece; loose-weight prices remain per 100 g. Decimal arithmetic uses the standard-library `decimal` module and `Decimal` import.

## Files included

- `app.py` – main desktop application, stock-entry panels, billing, receipt and print preview
- `db.py` – MySQL access, migrations, stock and billing calculations
- `strings.py` – English and Bengali translations
- `auth.py` – login, users, roles and admin actions
- `backup.py` – local database backup / restore support
- `sales_summary.py` – optional monthly reporting
- `config.ini` – initial local MySQL and shop configuration template
- `requirements.txt` – Python dependencies
- `stock_template.csv` – CSV stock import template
- `assets/` – Dokaan logo, icon and loading animation
- `.github/workflows/` – Windows build, Kali Linux build and Python syntax-check workflows

## Update / installation

1. Close Dokaan completely.
2. **Back up the local MySQL database** before replacing files or allowing migrations.
3. Extract the ZIP, preserving the `assets` and `.github` folders.
4. Install dependencies in your project virtual environment:

   ```bash
   python -m pip install -r requirements.txt
   ```

5. The TiDB reporting connection is already packaged into release builds. Customers do not edit `config.ini` or enter TiDB credentials. The local shop database configuration remains in the normal per-user `config.ini`.
6. Run the app:

   ```bash
   python app.py
   ```

The app's existing one-column `item_mode` migration remains in `db.py`; this UI update does not add a new database column. For CSV imports, select the matching measurement mode before importing; use separate CSV imports for pieces and weight products. Test with a database backup before using it in a live shop.

## Printing

Bills use A4 portrait with 5 mm margins and Qt's print-preview dialog. Long receipts can continue onto additional A4 pages. Select the printer in the preview and use its Print button.

## Verification notes

The Python files were syntax-compiled, translation keys were checked, and stock conversion / billing arithmetic were exercised with deterministic tests. PySide6 and PyMySQL were not installed in this execution environment, so a live desktop UI run, MySQL integration test, and physical-printer test could not be performed here. Test on a copy of the database first.


## TiDB Cloud monthly reporting (optional)

See `README-TiDB-CONNECTION.md` for the complete setup. Each installation receives a persistent UUID `app_id`; all installations can use one restricted TiDB reporting account. This is a direct desktop-to-TiDB connection (no dashboard/API). Dokaan can send aggregate previous-month totals and a short scrubbed diagnostic log tail to TiDB Cloud over verified TLS. The local shop database remains local; bill-level/customer/product data is not uploaded. The connection settings are injected at build time from the GitHub Actions secret `TIDB_PASSWORD`; customers do not configure `config.ini`.

New TiDB tables are created by `tidb_reporting_schema.sql`. Use `test_tidb_connection.py` to verify host, credentials, TLS and table presence without writing any rows.
