-- Comments and verdicts from the review page (/review/), served by src/review_api.js. Applied with
--   npx wrangler d1 migrations apply frc-review-notes --remote     (--local for wrangler dev)
-- Rows are never deleted: DELETE sets deleted_at, and every save and delete is also appended to history.

CREATE TABLE notes (
  id          TEXT PRIMARY KEY,   -- the page's own record id
  record      TEXT NOT NULL,      -- the record as JSON, exactly as checked and stored
  match_key   TEXT NOT NULL,
  kind        TEXT NOT NULL,      -- comment | verdict
  created_at  TEXT NOT NULL,      -- server time of the first save
  updated_at  TEXT NOT NULL,      -- server time of the last save
  deleted_at  TEXT                -- server time of DELETE; NULL while the record is live
);
CREATE INDEX notes_match ON notes (match_key);

CREATE TABLE history (
  seq     INTEGER PRIMARY KEY AUTOINCREMENT,
  at      TEXT NOT NULL,
  op      TEXT NOT NULL,          -- save | delete
  id      TEXT NOT NULL,
  record  TEXT                    -- the record saved; NULL for delete
);
