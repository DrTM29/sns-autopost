"""投稿カレンダーから「今日の分」を X / Threads / Instagram に投稿します。

GitHub Actions から毎朝実行される想定です。手元で試すときは:
    DRY_RUN=true POST_DATE=2026-12-01 python post.py

安全のための決まり
- DRY_RUN が "false" でない限り、実際には投稿しません（内容を表示するだけ）。
- 「状態」が「確認済み」または「予約済み」の行だけを投稿します。「下書き」は投稿しません。
- 一度投稿したものは posted_log.csv に記録し、同じ日に再実行しても二重投稿しません。
- 鍵（Secrets）が設定されていないSNSは、エラーにせず飛ばします。
"""
import csv
import datetime
import os
import sys
import time

import requests
from requests_oauthlib import OAuth1

CSV_PATH = "posting_calendar.csv"
LOG_PATH = "posted_log.csv"
JST = datetime.timezone(datetime.timedelta(hours=9))
READY = {"確認済み", "予約済み"}
ACCOUNTS = {"学習者向け": "LEARNER", "教師向け": "TEACHER"}
SLUG = {"学習者向け": "learner", "教師向け": "teacher"}

DRY_RUN = os.getenv("DRY_RUN", "true").lower() != "false"
PAGES_BASE_URL = os.getenv("PAGES_BASE_URL", "").rstrip("/")
IG_API_VERSION = os.getenv("IG_API_VERSION", "v23.0")
TIMEOUT = 30


def norm_date(s):
    """2026-12-01 / 2026/12/01 を 2026-12-01 にそろえる。
    12/1/2026 のような形は月と日の順が国によって逆になるので受け付けません。"""
    s = s.strip()
    for fmt in ("%Y-%m-%d", "%Y/%m/%d"):
        try:
            return datetime.datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            pass
    return s


def env(name):
    v = os.getenv(name, "").strip()
    return v or None


# 申し込みフォーム（GitHub の変数 FORM_URL で変えられます）
FORM_URL = os.getenv("FORM_URL") or "https://forms.gle/xjX1qKXrLbKNLM6T7"

# 学習者向けの Threads / Instagram の本文に毎回付ける案内（GitHub の変数 CTA_LEARNER で変えられます）
# 「{申込先}」の部分は、Threads ではフォームのリンク、Instagram では「プロフィールのリンク」になります。
CTA_LEARNER = os.getenv("CTA_LEARNER") or (
    "▶ 博士（心理言語学）Dr. M の英語個別指導・家庭教師（オンライン／対面）受付中。"
    "初回相談はオンラインで。お申し込みは{申込先}"
)
PROFILE_TEXT = "プロフィールのリンク（Googleフォーム）から"


def where_to_apply(platform):
    """Threads は本文のリンクを押せるのでURL、Instagram は押せないのでプロフィールへ。"""
    return f"こちら → {FORM_URL}" if platform == "Threads" else PROFILE_TEXT


def with_cta(row, text, platform):
    """学習者向けの投稿に案内を付ける。ハッシュタグの行の前に入れる。
    すでに案内が入っている投稿（日曜の案内つきコラムなど）には付けず、
    申込先だけを SNS に合わせて差し替える。"""
    if row.get("アカウント") != "学習者向け":
        return text
    if "個別指導" in text:
        return text.replace(PROFILE_TEXT, where_to_apply(platform))
    if not CTA_LEARNER:
        return text
    cta = CTA_LEARNER.replace("{申込先}", where_to_apply(platform))
    lines = text.rstrip().split("\n")
    if lines and lines[-1].lstrip().startswith("#"):
        return "\n".join(lines[:-1]).rstrip() + "\n\n" + cta + "\n\n" + lines[-1]
    return text.rstrip() + "\n\n" + cta


def link_of(row):
    v = row.get("リンク", "").strip()
    return v if v.startswith("http") else None


# ---------- 各SNS ----------

def post_x(row, prefix):
    keys = [env(f"X_{prefix}_{k}") for k in ("API_KEY", "API_SECRET", "ACCESS_TOKEN", "ACCESS_SECRET")]
    if not all(keys):
        return "skip", "Xの鍵が未設定"
    text = row["X投稿文"]
    if link_of(row):
        text += "\n" + link_of(row)   # リンク付きは1件0.20ドル（リンクなしは0.015ドル）
    if DRY_RUN:
        return "dry", text
    r = requests.post("https://api.x.com/2/tweets", json={"text": text},
                      auth=OAuth1(*keys), timeout=TIMEOUT)
    r.raise_for_status()
    return "ok", r.json()["data"]["id"]


def post_threads(row, prefix):
    uid, token = env(f"THREADS_{prefix}_USER_ID"), env(f"THREADS_{prefix}_TOKEN")
    if not (uid and token):
        return "skip", "Threadsの鍵が未設定"
    text = with_cta(row, row["Threads・Instagram投稿文"], "Threads")
    if link_of(row):
        text += "\n\n" + link_of(row)
    if DRY_RUN:
        return "dry", text
    base = f"https://graph.threads.net/v1.0/{uid}"
    r = requests.post(f"{base}/threads", timeout=TIMEOUT,
                      params={"media_type": "TEXT", "text": text, "access_token": token})
    r.raise_for_status()
    creation_id = r.json()["id"]
    time.sleep(5)  # Metaは作成と公開の間に少し待つことを推奨
    r = requests.post(f"{base}/threads_publish", timeout=TIMEOUT,
                      params={"creation_id": creation_id, "access_token": token})
    r.raise_for_status()
    return "ok", r.json()["id"]


def post_instagram(row, prefix):
    uid, token = env(f"IG_{prefix}_USER_ID"), env(f"IG_{prefix}_TOKEN")
    if not (uid and token):
        return "skip", "Instagramの鍵が未設定"
    if not PAGES_BASE_URL:
        return "skip", "PAGES_BASE_URL（カード画像の公開URL）が未設定"
    image_url = f"{PAGES_BASE_URL}/cards/{row['日付']}_{SLUG[row['アカウント']]}.png"
    caption = with_cta(row, row["Threads・Instagram投稿文"], "Instagram")
    if link_of(row):
        caption += "\n\n▶ リンクはプロフィールから"  # Instagramの本文のURLは押せないため
    if DRY_RUN:
        return "dry", f"[画像] {image_url}\n{caption}"
    # IGAA… は Instagram ログインのトークン、EAA… はシステムユーザーなど Facebook 系のトークン
    host = "graph.facebook.com" if token.startswith("EAA") else "graph.instagram.com"
    base = f"https://{host}/{IG_API_VERSION}/{uid}"
    r = requests.post(f"{base}/media", timeout=TIMEOUT,
                      params={"image_url": image_url, "caption": caption, "access_token": token})
    r.raise_for_status()
    creation_id = r.json()["id"]
    for _ in range(10):  # 画像の取り込みが終わるのを待つ
        s = requests.get(f"https://{host}/{IG_API_VERSION}/{creation_id}", timeout=TIMEOUT,
                         params={"fields": "status_code", "access_token": token}).json()
        if s.get("status_code") == "FINISHED":
            break
        if s.get("status_code") == "ERROR":
            raise RuntimeError(f"Instagramが画像を読み込めません: {image_url}")
        time.sleep(3)
    r = requests.post(f"{base}/media_publish", timeout=TIMEOUT,
                      params={"creation_id": creation_id, "access_token": token})
    r.raise_for_status()
    return "ok", r.json()["id"]


PLATFORMS = {"X": post_x, "Threads": post_threads, "Instagram": post_instagram}


# ---------- 実行 ----------

def load_log():
    if not os.path.exists(LOG_PATH):
        return set()
    with open(LOG_PATH, encoding="utf-8", newline="") as f:
        return {(r["日付"], r["アカウント"], r["SNS"]) for r in csv.DictReader(f)}


def append_log(date, account, platform, post_id):
    new = not os.path.exists(LOG_PATH)
    with open(LOG_PATH, "a", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["日付", "アカウント", "SNS", "投稿ID", "投稿時刻"])
        w.writerow([date, account, platform, post_id, datetime.datetime.now(JST).isoformat(timespec="seconds")])


def main():
    today = os.getenv("POST_DATE") or datetime.datetime.now(JST).date().isoformat()
    with open(CSV_PATH, encoding="utf-8-sig", newline="") as f:
        rows = []
        for r in csv.DictReader(f):
            r["日付"] = norm_date(r["日付"])
            if r["日付"] == today:
                rows.append(r)

    print(f"== {today}  {'【テスト実行：投稿しません】' if DRY_RUN else '【本番：投稿します】'} ==")
    if not rows:
        print("今日の投稿はカレンダーにありません。")
        return

    done, failed = load_log(), 0
    for row in rows:
        acct = row["アカウント"]
        prefix = ACCOUNTS.get(acct)
        print(f"\n--- {acct}｜{row['種類']}｜{row['見出し']}（状態：{row['状態']}）")
        if not prefix:
            print("  アカウント名が不明なので飛ばします")
            continue
        if row["状態"] not in READY and not DRY_RUN:
            print("  「確認済み」「予約済み」ではないので投稿しません")
            continue
        for name, fn in PLATFORMS.items():
            if (today, acct, name) in done:
                print(f"  {name}: 投稿済み（記録あり）")
                continue
            try:
                status, info = fn(row, prefix)
            except Exception as e:  # 1つのSNSが失敗しても他は続ける
                failed += 1
                detail = getattr(getattr(e, "response", None), "text", "")
                print(f"  {name}: 失敗 {e} {detail[:300]}")
                continue
            if status == "ok":
                append_log(today, acct, name, info)
                print(f"  {name}: 投稿しました（ID {info}）")
            elif status == "dry":
                print(f"  {name}: 投稿予定の内容 ↓\n    " + info.replace("\n", "\n    "))
            else:
                print(f"  {name}: 飛ばします（{info}）")

    if failed:
        sys.exit(f"\n{failed} 件の投稿に失敗しました。ログを確認してください。")


if __name__ == "__main__":
    main()
