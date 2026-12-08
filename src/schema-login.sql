-- ログインの6桁コードとパスキーのテーブル。schema-billing.sql の後に実行する。
--
--   npx wrangler d1 execute minnanoslot --remote --file=src/schema-login.sql

-- メールに付ける6桁コード。コードそのものは残さずハッシュを持つ
CREATE TABLE IF NOT EXISTS login_codes (
  token      TEXT PRIMARY KEY,       -- 同じメールの login_tokens.token
  email      TEXT NOT NULL COLLATE NOCASE,
  code_hash  TEXT NOT NULL,
  created_at TEXT NOT NULL,
  expires_at TEXT NOT NULL,
  attempts   INTEGER NOT NULL DEFAULT 0,
  used_at    TEXT
);
CREATE INDEX IF NOT EXISTS idx_login_codes_email ON login_codes(email, created_at);

-- パスキー。持つのは公開鍵だけ（指紋や顔の情報は端末から出ない）
CREATE TABLE IF NOT EXISTS passkeys (
  id           TEXT PRIMARY KEY,     -- credential id (base64url)
  user_id      TEXT NOT NULL,
  rp_id        TEXT NOT NULL,        -- 登録したホスト名。試用と本番を分ける
  public_key   TEXT NOT NULL,        -- SPKI (base64url)
  alg          INTEGER NOT NULL,     -- -7: ES256, -257: RS256
  created_at   TEXT NOT NULL,
  last_used_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_passkeys_user ON passkeys(user_id);

-- パスキーの手続きで使う1回限りの値
CREATE TABLE IF NOT EXISTS passkey_challenges (
  challenge  TEXT PRIMARY KEY,
  kind       TEXT NOT NULL,          -- register | login
  user_id    TEXT,
  expires_at TEXT NOT NULL
);
