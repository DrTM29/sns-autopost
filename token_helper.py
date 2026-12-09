"""Threads / Instagram の鍵（ユーザーIDと長期トークン）を取るための手伝いスクリプト。

ご自身のパソコンで実行します（追加のインストールは不要です）。
    python3 token_helper.py threads            Threadsの長期トークンとユーザーIDを取る
    python3 token_helper.py instagram          Instagramのユーザーを確かめる（トークンはアプリの画面で発行）
    python3 token_helper.py refresh-threads    Threadsのトークンを延長する（60日ごと）
    python3 token_helper.py refresh-instagram  Instagramのトークンを延長する（60日ごと）

表示された値は、GitHub の Secrets にだけ貼り付けてください。チャットやメールには貼らないでください。
"""
import getpass
import json
import sys
import urllib.error
import urllib.parse
import urllib.request

THREADS_AUTH = "https://threads.net/oauth/authorize"
THREADS_API = "https://graph.threads.net"
IG_API = "https://graph.instagram.com"


def call(method, url, params):
    data = None
    if method == "GET":
        url = url + "?" + urllib.parse.urlencode(params)
    else:
        data = urllib.parse.urlencode(params).encode()
    req = urllib.request.Request(url, data=data, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")
        sys.exit(f"\nエラー（{e.code}）: {body}\n入力した値をもう一度確認してください。")


def code_from(pasted):
    """リダイレクト先のURL全体、またはコードだけのどちらを貼っても、コードを取り出す。"""
    pasted = pasted.strip()
    if "code=" in pasted:
        q = urllib.parse.urlparse(pasted).query
        pasted = urllib.parse.parse_qs(q).get("code", [""])[0]
    return pasted.split("#")[0].strip()   # 末尾の #_ を取り除く


def days(sec):
    return f"約{int(sec) // 86400}日"


def show_secret(prefix, kind, user_id, token):
    print("\n========== GitHub の Secrets に入れる値 ==========")
    print(f"{prefix}_USER_ID")
    print(f"  {user_id}")
    print(f"{prefix}_TOKEN")
    print(f"  {token}")
    print("==================================================")
    print("※ 学習者向けなら LEARNER、教師向けなら TEACHER の名前で入れます。")
    print(f"  例：{kind}_LEARNER_USER_ID / {kind}_LEARNER_TOKEN")


def threads():
    print("== Threads の長期トークンを取ります ==\n")
    app_id = input("Threads アプリID: ").strip()
    secret = getpass.getpass("Threads アプリシークレット（入力は表示されません）: ").strip()
    redirect = input("リダイレクトURL（アプリに登録したものと同じ）: ").strip()
    url = THREADS_AUTH + "?" + urllib.parse.urlencode({
        "client_id": app_id,
        "redirect_uri": redirect,
        "scope": "threads_basic,threads_content_publish",
        "response_type": "code",
    })
    print("\n1) 次のURLをブラウザで開き、投稿に使う Threads アカウントで「許可」してください。\n")
    print(url)
    print("\n2) 許可すると、リダイレクトURLのページに移動します（ページが表示されなくても大丈夫です）。")
    pasted = input("   そのときのアドレスバーのURLを、まるごと貼り付けてください: ")
    code = code_from(pasted)
    if not code:
        sys.exit("URLにコード（code=…）が見つかりませんでした。もう一度やり直してください。")

    short = call("POST", f"{THREADS_API}/oauth/access_token", {
        "client_id": app_id, "client_secret": secret, "grant_type": "authorization_code",
        "redirect_uri": redirect, "code": code,
    })
    long_ = call("GET", f"{THREADS_API}/access_token", {
        "grant_type": "th_exchange_token", "client_secret": secret, "access_token": short["access_token"],
    })
    me = call("GET", f"{THREADS_API}/v1.0/me", {"fields": "id,username", "access_token": long_["access_token"]})
    print(f"\nアカウント：@{me.get('username')}　トークンの有効期限：{days(long_.get('expires_in', 0))}")
    show_secret("THREADS_(LEARNER または TEACHER)", "THREADS", me["id"], long_["access_token"])


def instagram():
    print("== Instagram のユーザーIDを確かめます ==")
    print("トークンは、アプリの画面（Instagram ＞ API setup with Instagram login）の")
    print("「Generate token」で発行したものを使います。\n")
    token = getpass.getpass("Instagram のトークン（入力は表示されません）: ").strip()
    me = call("GET", f"{IG_API}/me", {"fields": "user_id,username,account_type", "access_token": token})
    print(f"\nアカウント：@{me.get('username')}（種類：{me.get('account_type')}）")
    show_secret("IG_(LEARNER または TEACHER)", "IG", me.get("user_id") or me.get("id"), token)


def refresh_threads():
    token = getpass.getpass("今の Threads トークン（入力は表示されません）: ").strip()
    r = call("GET", f"{THREADS_API}/refresh_access_token", {"grant_type": "th_refresh_token", "access_token": token})
    print(f"\n新しいトークン（有効期限：{days(r.get('expires_in', 0))}）:\n  {r['access_token']}")
    print("GitHub の Secrets（THREADS_…_TOKEN）をこの値で上書きしてください。")


def refresh_instagram():
    token = getpass.getpass("今の Instagram トークン（入力は表示されません）: ").strip()
    r = call("GET", f"{IG_API}/refresh_access_token", {"grant_type": "ig_refresh_token", "access_token": token})
    print(f"\n新しいトークン（有効期限：{days(r.get('expires_in', 0))}）:\n  {r['access_token']}")
    print("GitHub の Secrets（IG_…_TOKEN）をこの値で上書きしてください。")


COMMANDS = {"threads": threads, "instagram": instagram,
            "refresh-threads": refresh_threads, "refresh-instagram": refresh_instagram}

if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in COMMANDS:
        print(__doc__)
        sys.exit(1)
    COMMANDS[sys.argv[1]]()
