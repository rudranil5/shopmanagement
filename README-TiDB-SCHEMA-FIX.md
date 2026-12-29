# Match Dokaan to the TiDB schema already created

This update is aligned to the SQL supplied by the owner:

- Database: `dokaan`
- Monthly table: `monthly_sales_summary`
- Log table: `application_logs`
- Installation UUID is sent in the `client_id` columns (the app still stores it locally as `app_id.txt`).
- Monthly summary fields: `total_bills`, `total_sales`, `total_units`, `estimated_profit`, `total_stock_in`.

## Important correction to the SQL grants

The original grant statements targeted `dokaan_reports.monthly_sales_summary` and `dokaan_reports.application_logs`, but the tables were created after `USE dokaan;`. Therefore, grant permissions on `dokaan.*` instead.

Because the reporting user was already created, run `tidb_fix_grants.sql` in TiDB SQL Editor. Do not run the `CREATE USER` statement again. If the user creation failed too, create the user once with a fresh strong password, then run the grants script.

## Password

The password `123` is not suitable for a shared database account and has been disclosed in chat. Change it to a long random password before distributing a build. Save the new password as the GitHub Actions repository secret `TIDB_PASSWORD`. Never commit it to source control or put it in `config.ini`.

## Build

After setting `TIDB_PASSWORD`, run the Windows and Kali build workflows. Customer installations do not need to edit connection settings. The app connects directly over verified TLS, and local billing continues if TiDB is unavailable.

## Measurement caveat

Your existing table has one `total_units` and one `total_stock_in` column. This code maps pieces plus grams into those legacy counters to match your exact schema. These combined counters are not a meaningful physical unit comparison; sales, profit and bill totals remain numeric aggregates. If you later want piece and weight totals separately, add separate columns to TiDB and update the app together.
