# Dr. M SNS 自動投稿

投稿カレンダー（`posting_calendar.csv`）の「今日の分」を、毎朝7:30（日本時間）に X・Threads・Instagram へ自動で投稿する仕組みです。GitHub の無料機能（Actions と Pages）だけで動きます。

## 安全のための決まり

- **「状態」が「確認済み」か「予約済み」の行だけを投稿します。** 「下書き」は投稿しません。
- **最初はテストモード（投稿しない）で動きます。** 本番にするには、手順7で `DRY_RUN` を `false` に変えます。
- 投稿した記録は `posted_log.csv` に残ります。同じ日に何度実行しても、二重投稿はしません。
- APIキーは GitHub の **Secrets**（暗号化された保管場所）に入れます。ファイルには書きません。誰にも（Claudeにも）送らないでください。
- 鍵を入れていないSNSは、エラーにせず飛ばします。たとえば Threads だけで始めることもできます。

## ファイル

| ファイル | 役割 |
|---|---|
| `posting_calendar.csv` | 投稿カレンダー（スプレッドシートからダウンロードしたもの） |
| `post.py` | 今日の分を各SNSに投稿する |
| `make_cards.py` | Instagram 用のカード画像（1080×1350）を作る |
| `ipa.py` | 例文の単語ごとのIPA（米音）を作る |
| `token_helper.py` | Threads / Instagram の鍵を取る・延長する（ご自身のパソコンで実行） |
| `.github/workflows/daily-post.yml` | 毎朝 `post.py` を実行する |
| `.github/workflows/make-cards.yml` | CSV を更新すると、カード画像を作って公開する |

---

## 設定手順

### 1. リポジトリを作る

1. GitHub で新しいリポジトリを作ります。例：`sns-autopost`
   - **Public** を選んでください。無料プランで GitHub Pages（カード画像の公開）を使うには Public が必要です。公開されるのは、もともと SNS に出す予定の投稿文と画像だけです。鍵は Secrets に入るので公開されません。
2. このフォルダの中身をすべてアップロードします（「Add file → Upload files」）。
   - `.github` フォルダは Mac の Finder では隠れています。`Cmd + Shift + .` で表示してから、ドラッグしてください。

### 2. カード画像の公開（GitHub Pages）

1. リポジトリの **Settings → Pages** を開き、「Source」を **GitHub Actions** にします。
2. **Actions** タブ →「カード画像を作って公開する」→ **Run workflow** を押します。
3. 数分後、次のURLで画像が見えれば成功です。
   `https://drtm29.github.io/sns-autopost/cards/2026-12-11_learner.png`
   （リポジトリ名を変えた場合は、URLの `sns-autopost` の部分も変わります）

### 3. 変数（Variables）を入れる

**Settings → Secrets and variables → Actions → 「Variables」タブ → New repository variable**

| 名前 | 値 |
|---|---|
| `PAGES_BASE_URL` | `https://drtm29.github.io/sns-autopost` |
| `DRY_RUN` | `true`（最初はテストモード。本番にするときに `false`） |
| `FORM_URL` | （任意）申し込みフォームのURL。空なら `https://forms.gle/xjX1qKXrLbKNLM6T7` を使います。Threads の案内はこのリンク、Instagram は「プロフィールのリンクから」になります |
| `CTA_LEARNER` | （任意）学習者向けの Threads / Instagram の本文に毎回付ける案内文。空なら標準の文（Dr. M の個別指導・家庭教師の案内）を使います。文中の `{申込先}` は、SNS に合わせて自動で差し替わります |

### 4. 各SNSの鍵を取る

**おすすめは Threads から始めることです。** 無料で、設定もいちばん簡単です。

#### Threads（無料）
1. [Meta for Developers](https://developers.facebook.com/) でアプリを作り、ユースケースで「Threads API にアクセス」を選びます。
2. 権限 `threads_basic` と `threads_content_publish` を追加します。
3. 自分の Threads アカウントをテスターに追加し、Threads アプリ側で招待を承認します。
4. アクセストークンを発行し、**長期トークン（有効期限60日）** に交換します。あわせて **ユーザーID** も控えます。

#### Instagram（無料）
1. Instagram アカウントを **プロアカウント**（クリエイターでも可）に切り替えます。
2. Meta for Developers のアプリに「Instagram API（Instagram ログイン）」を追加します。
3. 権限 `instagram_business_basic` と `instagram_business_content_publish` を追加します。
4. **長期トークン（60日）** と **Instagram のユーザーID** を控えます。

#### X（有料：従量課金）
1. [X の開発者コンソール](https://console.x.com/) でクレジットを購入し、アプリを作ります。
2. アプリの権限を **Read and write** にします。
3. **API Key / API Key Secret / Access Token / Access Token Secret** の4つを発行します。権限を変えたあとに発行し直したものを使ってください。
4. 費用の目安は、リンクなしの投稿が1件約0.015ドル、リンク付きが約0.20ドルです。

> 教師向けアカウントが別アカウントの場合は、そのアカウントでも同じ手順で鍵を取ります。最初は学習者向けだけで始めても大丈夫です。

### 5. 鍵（Secrets）を入れる

**Settings → Secrets and variables → Actions → 「Secrets」タブ → New repository secret**

使うものだけ入れてください。入れていないものは自動で飛ばします。

| SNS | 学習者向けアカウント | 教師向けアカウント |
|---|---|---|
| X | `X_LEARNER_API_KEY`<br>`X_LEARNER_API_SECRET`<br>`X_LEARNER_ACCESS_TOKEN`<br>`X_LEARNER_ACCESS_SECRET` | `X_TEACHER_API_KEY`<br>`X_TEACHER_API_SECRET`<br>`X_TEACHER_ACCESS_TOKEN`<br>`X_TEACHER_ACCESS_SECRET` |
| Threads | `THREADS_LEARNER_USER_ID`<br>`THREADS_LEARNER_TOKEN` | `THREADS_TEACHER_USER_ID`<br>`THREADS_TEACHER_TOKEN` |
| Instagram | `IG_LEARNER_USER_ID`<br>`IG_LEARNER_TOKEN` | `IG_TEACHER_USER_ID`<br>`IG_TEACHER_TOKEN` |

### 6. テストする

1. **Actions** タブ →「毎朝の自動投稿」→ **Run workflow** を押します。
2. `date` に `2026-12-11`、`dry_run` に `true` を入れて実行します。
3. 実行結果のログに「投稿予定の内容」が表示されれば、鍵の読み込みまで成功です。
4. 本番の確認として、スプレッドシートで1件を「確認済み」にし、CSV を入れ替えます（手順8）。そのうえで `dry_run` を `false` にして手動で実行し、実際に投稿されるか確かめます。

### 7. 本番にする

Variables の `DRY_RUN` を `false` に変えます。以後は毎朝7:30ごろに自動で投稿されます。

---

## 毎月の運用

### 8. カレンダーを更新する

1. スプレッドシートで投稿文を確認し、「状態」を **確認済み** にします。
2. スプレッドシートを **CSV でダウンロード** します。
3. ファイル名を `posting_calendar.csv` にして、リポジトリに上書きアップロードします。
   → カード画像が自動で作り直され、公開されます。

列の名前（日付・アカウント・状態・X投稿文 など）は変えないでください。列の順番は変わっても大丈夫です。
日付は `2026-12-11` の形にしてください（スプレッドシートは設定済みです）。

### カード画像の例文の書き方

「今日の単語」のカードには、「例文1〜3」「例文Nの訳」「例文Nの動詞」の列が使われます。
例文は必ず1行で表示され、その下に強勢の波形が付きます。各句の最後の強勢（句の焦点）がいちばん高い山になります。長い文は文字が小さくなるので、1文は10語程度までがおすすめです。

| 記号 | 意味 | 例 |
|---|---|---|
| `{…}` | 今日の単語（青でハイライト） | `I {de*cid*ed to} *join* the *brass* band.` |
| `*…*` | 強く読む音節（太字になり、下の波形で赤い山になる） | `de*cid*ed` → cid の下が赤い山 |

「例文Nの動詞」には、述語動詞と、自動詞か他動詞かを書きます。`｜` のあとに時制・形を書くと、カードに時制の札が付きます。例：`had decided（他動詞）｜過去完了`

#### 発音記号（IPA）・活用・可算／不可算

| 列 | カードでの表示 |
|---|---|
| `発音（米）` `発音（英）` | 見出し語の下に /…/ で表示。同じなら「米・英」と1つにまとめます |
| `活用` | 動詞の過去形・過去分詞・現在分詞（例：`decided – decided – deciding`） |
| `可算・不可算` | 名詞の可算・不可算（例：`opinion：可算（an opinion / opinions）`） |
| `冠詞の注意` | 必ず the が必要な名詞などの注意。オレンジで目立たせます（例：`「自然環境」の意味では必ず the が必要（the environment・単数扱い）`） |
| `例文NのIPA` | 例文の各単語の下に表示（米音）。単語と同じ数を空白で区切って並べます |

`例文NのIPA` が空のときは、発音辞書（CMUdict）から自動で作ります。強く読まない機能語（a, the, to, of など）は弱形になります。
自動で作ったIPAは、品詞や意味によって違うことがあります（例：read の現在形と過去形）。気になる語は、この列を手で直してください。直したものが優先されます。

### 9. 定期的にやること

- **Threads と Instagram のトークンは60日で切れます。** 50日ごとを目安に更新し、Secrets を上書きしてください。カレンダーに予定を入れておくと安心です。
- **X のクレジット残高** をときどき確認してください。残高がなくなると、X だけが失敗します。
- 失敗したときは、GitHub からメールで通知が来ます。Actions のログで原因を確認できます。

## よくある質問

- **投稿時刻を変えたい**：`daily-post.yml` の `cron: "30 22 * * *"` を変えます。時刻は世界標準時（日本時間の −9時間）で書きます。例：朝8時なら `"0 23 * * *"`、夜9時なら `"0 12 * * *"` です。GitHub が混んでいると、数分〜数十分遅れることがあります。
- **しばらく何も起きない**：GitHub は、60日間更新のないリポジトリの定期実行を止めることがあります。そのときは Actions タブで再開してください。
- **Instagram だけ失敗する**：多くの場合、カード画像のURLが開けないことが原因です。手順2のURLがブラウザで開けるか確認してください。
