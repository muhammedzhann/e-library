USE elibrary;

-- Existing publication dates are unknown. Preserve those reviews with NULL dates.
ALTER TABLE reviews
  ADD COLUMN IF NOT EXISTS created_at DATETIME NULL DEFAULT NULL;
