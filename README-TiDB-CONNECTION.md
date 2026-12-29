# Dokaan automatic direct TiDB connection

This build connects directly from every Dokaan installation to the same TiDB Cloud database. There is no customer-side connection setup, no dashboard and no reporting API. The shared restricted account is injected at build time from a GitHub Actions secret. Each installation creates a persistent UUID `app_id`; the existing TiDB schema stores that identifier in its `client_id` columns.

## Connection values used by the build

- Host: `gateway01.ap-northeast-1.prod.aws.tidbcloud.com`
- Port: `4000`
- Database: `dokaan`
- Username: `PiuSHSgeYj6dgnb.a.dokaan_report`
- TLS: required and verified using the OS CA trust store

The password previously shared in chat is weak and exposed. **Change it immediately** and use a new long random password for this restricted reporting account. Do not use the root account in customer software.

## One-time TiDB setup (developer only)

1. In TiDB Cloud SQL Editor, run `tidb_reporting_schema.sql`. It creates only `monthly_sales_summary` and `application_logs` inside your existing `dokaan` database.
2. Run `tidb_reporting_user.sql.template` after replacing its password placeholder with a new, unique password. This creates a restricted account with only INSERT/UPDATE on the summary table and INSERT on logs.
3. In the GitHub repository, open Settings → Secrets and variables → Actions → New repository secret. Name it `TIDB_PASSWORD` and paste the new restricted user's password. Never commit the password to Git.
4. Run the Windows and Kali GitHub Actions workflows. They inject the secret during packaging. Customers receive an installer/package that connects automatically; they do not edit `config.ini` or enter TiDB credentials.

For a local build, set environment variable `TIDB_PASSWORD` before building and generate `cloud_settings.py` using the same build step shown in the workflows. Do not distribute an artifact built with an empty password.

## Firewall / network

The TiDB public endpoint must allow the source IP addresses of the shop computers. If the instance firewall is configured to allow any IP, no per-customer IP setup is required, but this increases exposure to password-guessing and abuse. Keep TLS enabled.

## What is uploaded

Only numeric monthly aggregates (bill count, sales, estimated gross profit and combined unit/stock totals) and a capped, scrubbed diagnostic log tail. Individual bills, customer data, product names, barcodes, employee accounts and the local database are not uploaded. Uploads run in a background thread and failure does not interrupt local billing.

## Important security limitation

A password embedded in a desktop package can be extracted by a determined user. A restricted SQL account limits damage but does not make the credential secret. Since this version intentionally connects directly without an API, all installations share the same database credential and `app_id` is an identifier, not cryptographic authentication. A user with the shared credential could spoof another `app_id`.

## Verify

Run `python test_tidb_connection.py` from the source project built with `cloud_settings.py` populated. It verifies TLS and checks that both reporting tables and `app_id` columns exist; it does not insert test rows.


## Schema compatibility note

This build matches the tables described by the SQL you ran: it writes the persistent installation UUID to `client_id`, and maps quantity plus gram totals into the legacy `total_units` and `total_stock_in` integer columns. Because those columns combine pieces and grams, they are aggregate counters rather than a physically comparable single unit.
