-- Run in MySQL Workbench against the SAME database your Flask app uses.
--
-- Default in code (config.py) is: MYSQL_DB = virtualgems
-- If you run USE jewelry_db; but your table was created by the app, you get:
--   Error 1146: Table 'jewelry_db.jewelry_items' doesn't exist
-- because jewelry_items lives under virtualgems (see Navigator → virtualgems → Tables).
--
-- Always pick the correct schema first:

USE virtualgems;

-- Delete one jewelry row by id
DELETE FROM jewelry_items WHERE id = 1;

-- Delete several ids
-- DELETE FROM jewelry_items WHERE id IN (2, 3, 4);

-- Remove every jewelry row (keeps table structure)
-- DELETE FROM jewelry_items;

-- Nuclear option: empty table and reset auto-increment (optional)
-- TRUNCATE TABLE jewelry_items;
