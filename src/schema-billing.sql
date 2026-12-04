-- まつわるの有料会員で足すテーブル。schema-auth.sql を流した後に実行する。
--
--   npx wrangler d1 execute minnanoslot --remote --file=src/schema-billing.sql
--
-- カード番号は持たない（Stripe の画面で入力され、Stripe だけが持つ）。

-- Google / X でログインしたときの、相手側のアカウントとの対応
CREATE TABLE IF NOT EXISTS identities (
  provider   TEXT NOT NULL,          -- google | x
  subject    TEXT NOT NULL,          -- 相手側の変わらないID
  user_id    TEXT NOT NULL,
  label      TEXT,                   -- 画面に出す名前（メールアドレスや @ユーザー名）
  created_at TEXT NOT NULL,
  PRIMARY KEY (provider, subject)
);
CREATE INDEX IF NOT EXISTS idx_identities_user ON identities(user_id);

-- X からメールアドレスが取れなかった人の、確認が済むまでの一時置き場
CREATE TABLE IF NOT EXISTS pending_identities (
  token      TEXT PRIMARY KEY,       -- 同じブラウザの Cookie にだけ入れる
  provider   TEXT NOT NULL,
  subject    TEXT NOT NULL,
  label      TEXT,
  created_at TEXT NOT NULL,
  expires_at TEXT NOT NULL
);

-- 契約の状態。正本は Stripe で、ここはその写し。
-- mode を分けるのは、試用URL（テストキー）と本番が同じDBを使うため
CREATE TABLE IF NOT EXISTS subscriptions (
  user_id            TEXT NOT NULL,
  mode               TEXT NOT NULL,  -- test | live
  customer_id        TEXT NOT NULL,
  subscription_id    TEXT,
  status             TEXT,           -- Stripe の status そのまま
  plan               TEXT,           -- 未使用（プランは月額だけ）
  current_period_end TEXT,
  cancel_at          TEXT,           -- 解約予約があれば、終わる日時
  updated_at         TEXT NOT NULL,
  PRIMARY KEY (user_id, mode)
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_subs_customer ON subscriptions(customer_id);

-- お試しを使った印。アカウントを消して作り直しても2回目が無いように、
-- メールアドレスそのものではなくハッシュだけを残す
CREATE TABLE IF NOT EXISTS used_trials (
  email_hash TEXT NOT NULL,
  mode       TEXT NOT NULL,
  used_at    TEXT NOT NULL,
  PRIMARY KEY (email_hash, mode)
);
