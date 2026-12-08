# まつわるチェッカー 有料会員の設定手順

秘密の値（シークレットキーなど）は、チャットやファイルに書かない。下の `secret put` で本人が登録する。

## 仕組み

| 場所 | 役割 |
|---|---|
| `functions/api/_gate.js` | 会員でない人を会員ページへ送る。データは 401。元データ（raw.json など）は常に配らない |
| `functions/api/auth/` | メールリンク・Google・X のログイン |
| `functions/api/billing/` | 申し込み（Stripe Checkout）、支払いと解約の管理、Webhook |
| `matsuwaru/member.html` | 会員ページ |
| `src/schema-billing.sql` | D1 のテーブル |
| `wrangler.toml` の `MATSUWARU_PAYWALL` | `on` で会員制。本番は準備が済むまで `off` |

プランは月額300円だけ（年額は、利用の様子を見てから考える）。

使える状態は Stripe の `active` と `trialing` だけ。支払いに失敗すると（`past_due`）閲覧は止まる。

## A. テスト（試用URL）

試用URLは `https://matsuwaru-subscription.kabaneri-counter.pages.dev`（ブランチを push するとできる想定。push 後に確認する）。

### 1. データベース

試用と本番は同じ D1 を使う。テーブルを足すだけで、今あるデータは変えない。

```bash
npx wrangler d1 execute minnanoslot --remote --file=src/schema-billing.sql
```

続けて、6桁コードとパスキーのテーブルを足す。

```bash
npx wrangler d1 execute minnanoslot --remote --file=src/schema-login.sql
```

パスキーはホスト名ごとなので、試用URLで登録したものは本番では使えない。

### 2. Stripe（テストモード）

1. 商品を1つ作り、料金を付ける：300円／月（税込）。料金ID（`price_...`）を控える
2. カスタマーポータルを有効にする：支払い方法の変更、解約（期間の終わりに解約）、請求履歴
3. Webhook を追加する。URL は `<試用URL>/api/billing/webhook`。イベントは
   `checkout.session.completed`、`customer.subscription.created`、`customer.subscription.updated`、
   `customer.subscription.deleted`、`customer.subscription.paused`、`customer.subscription.resumed`、
   `invoice.paid`、`invoice.payment_failed`
4. メールの設定で、領収書と「お試し終了前のお知らせ」を送るようにする

> **最初の公開はメールでのログインだけ**（2026-12-08 に決定）。下の 3 と 4 は、後で足すときの手順。
> 足すときは、`privacy.html` の「受け取る情報」と「利用する事業者」にも Google / X を書き足す。

### 3. Google ログイン

Google Cloud Console で OAuth クライアント（ウェブアプリケーション）を作る。承認済みのリダイレクト URI：

- `https://matsuwaru-subscription.kabaneri-counter.pages.dev/api/auth/oauth/google/callback`
- `https://minnanoslot.com/api/auth/oauth/google/callback`

### 4. X ログイン

X の開発者画面でアプリを作り、利用料の支払いを設定する。OAuth 2.0 の種類は「Web App」（秘密鍵あり）。
メールアドレスの要求を有効にする（利用規約とプライバシーポリシーの URL を聞かれる）。コールバック URL：

- `https://matsuwaru-subscription.kabaneri-counter.pages.dev/api/auth/oauth/x/callback`
- `https://minnanoslot.com/api/auth/oauth/x/callback`

ログイン1回あたりの利用料も、開発者画面で確かめる。

### 5. 値を登録する（試用環境）

1つずつ実行し、聞かれたら値を貼る。

```bash
npx wrangler pages secret put STRIPE_SECRET_KEY --project-name=kabaneri-counter --env=preview
```

同じ形で次の名前も登録する：`STRIPE_WEBHOOK_SECRET`、`STRIPE_PRICE_MONTHLY`、
`GOOGLE_CLIENT_ID`、`GOOGLE_CLIENT_SECRET`、`X_CLIENT_ID`、`X_CLIENT_SECRET`、`RESEND_API_KEY`

登録した後は、もう一度デプロイすると反映される。Google と X は、値を登録したものだけボタンが出る。

### 6. 確かめること

- テストカード `4242 4242 4242 4242` で申し込み、お試し中になって閲覧できる
- 「支払いと解約の管理」で解約すると、期限が表示される
- Stripe の画面で契約をすぐに終了すると、閲覧できなくなる
- テストカード `4000 0000 0000 0341` は登録できて請求が失敗する。お試し終了後に閲覧が止まる
- メールのリンク、6桁コード、Face ID・指紋でのログイン。iPhone のホーム画面に置いたアプリからのログイン（実機でしか確かめられない）

## B. 本番公開

1. 特定商取引法に基づく表記（`tokushoho.html`）の内容を確認する
2. GitHub のリポジトリを非公開にする
3. Stripe を本番モードにして、商品・料金・ポータル・Webhook（`https://minnanoslot.com/api/billing/webhook`）を作り直す
4. 上の 5 を `--env=production` で、本番の値を使って登録する。`DEV_LOGIN` は本番に絶対に置かない
5. 利用者へのお知らせを出す
6. `wrangler.toml` の本番の `MATSUWARU_PAYWALL` を `"on"` にして main に入れる

### 知っておくこと

- Cloudflare の Functions の無料枠（1日10万回）を使い切ると、既定の「fail open」では会員の確認を飛ばして静的ファイルが配られる。
  「fail closed」にすると漏れないが、その間はサイト全体がエラーになる。アクセスが増えたら有料プランを検討する
- ホーム画面アプリは圏外用に控えを持つので、解約した人の端末には、前に見たデータが圏外でだけ残る
