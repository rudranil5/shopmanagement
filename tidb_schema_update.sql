-- Optional. Run once in the TiDB Cloud SQL Editor (as the owner account, not the reporting user).
-- Without it everything still works: weights are simply not uploaded.
USE dokaan;
ALTER TABLE monthly_sales_summary
  ADD COLUMN total_weight_grams BIGINT NOT NULL DEFAULT 0,
  ADD COLUMN total_stock_in_grams BIGINT NOT NULL DEFAULT 0;
