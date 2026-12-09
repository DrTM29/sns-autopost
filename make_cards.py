"""Instagram用のカード画像（1080x1350 PNG）を投稿カレンダーから作ります。

使い方:  python make_cards.py
出力:    cards/<日付>_<learner|teacher>.png

「今日の単語」のカードには例文を3つ載せます。例文の書き方:
    {…}  今日の単語（青でハイライト）
    *…*  強く読む音節（太字にし、下の波形で赤い山になる）
    例:  I {de*cid*ed to} *join* the *brass* band.
「例文Nの動詞」には述語動詞と、自動詞か他動詞かを書きます。例: decided（他動詞）
"""
import csv
import datetime
import os
import sys
from PIL import Image, ImageDraw, ImageFont

CSV_PATH = "posting_calendar.csv"
OUT_DIR = "cards"
W, H = 1080, 1350
M = 84                      # 左右の余白
BRAND = "Dr. M"

FONT_DIRS = ["/usr/share/fonts/opentype/noto", "/usr/share/fonts/noto-cjk"]
IPA_FONTS = ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]   # IPA記号が入っているフォント
IPA_INK = (70, 82, 80)

THEMES = {
    "学習者向け": {"slug": "learner", "accent": (13, 128, 120), "bg": (240, 248, 247), "sub": "Practical English for Everyone",
              "cta": "英語の個別指導・家庭教師 受付中（オンライン／対面）｜初回相談はプロフィールのリンクから"},
    "教師向け":   {"slug": "teacher", "accent": (96, 64, 160),  "bg": (245, 242, 251), "sub": "For All English Language Teachers"},
}
INK = (34, 34, 34)
GRAY = (100, 100, 100)
BLUE = (22, 92, 210)        # 今日の単語の文字色
BLUE_BG = (214, 230, 255)   # 今日の単語の背景
STRESS = (214, 72, 40)      # 強勢の山
WAVE_WEAK = (150, 170, 168) # 弱い音節の山
FOCUS = (168, 28, 20)       # 句の焦点（いちばん高い山）
ARTICLE = (196, 92, 0)      # 冠詞の注意（目立たせる）
TENSE_BG = (255, 236, 200)  # 時制の札の背景
TENSE_INK = (150, 80, 0)    # 時制の札の文字

_font_cache = {}


def font(weight, size):
    size = max(10, int(size))
    key = (weight, size)
    if key not in _font_cache:
        # 環境によっては Medium などの太さが入っていないので、近い太さで代用する
        fallbacks = {"Medium": ["Medium", "Bold", "Regular"], "Black": ["Black", "Bold"],
                     "Light": ["Light", "DemiLight", "Regular"], "DemiLight": ["DemiLight", "Regular"]}
        cands = [os.path.join(d, f"NotoSansCJK-{w}.ttc")
                 for w in fallbacks.get(weight, [weight, "Regular"]) for d in FONT_DIRS]
        for p in cands:
            if os.path.exists(p):
                _font_cache[key] = ImageFont.truetype(p, size, index=0)  # index 0 = JP
                break
        else:
            sys.exit("Noto Sans CJK が見つかりません（sudo apt-get install fonts-noto-cjk）")
    return _font_cache[key]


def ipa_font(size):
    size = max(10, int(size))
    key = ("IPA", size)
    if key not in _font_cache:
        for p in IPA_FONTS:
            if os.path.exists(p):
                _font_cache[key] = ImageFont.truetype(p, size)
                break
        else:
            sys.exit("DejaVu Sans が見つかりません（sudo apt-get install fonts-dejavu-core）")
    return _font_cache[key]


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


# ---------- 普通の文字の折り返し ----------

def tokens(text):
    """英語は単語ごと、日本語は1文字ごとに区切る。"""
    out, buf = [], ""
    for ch in text:
        if ch.isascii() and ch != " ":
            buf += ch
        else:
            if buf:
                out.append(buf); buf = ""
            out.append(ch)
    if buf:
        out.append(buf)
    return out


def wrap(draw, text, f, max_w):
    lines = []
    for para in text.split("\n"):
        line = ""
        for t in tokens(para):
            trial = line + t
            if draw.textlength(trial, font=f) <= max_w or not line:
                line = trial
            else:
                lines.append(line.rstrip())
                line = t.lstrip()
        lines.append(line.rstrip())
    return lines


def fit_lines(draw, text, weight, size, max_w, max_lines, min_size=30):
    """max_lines 行に収まり、最後の行が1〜3文字だけにならない大きさを探す。"""
    size = int(size)
    while True:
        f = font(weight, size)
        lines = wrap(draw, text, f, max_w)
        orphan = len(lines) > 1 and len(lines[-1]) <= 3 and not lines[-1].isascii()
        if (len(lines) <= max_lines and not orphan) or size <= min_size:
            return f, lines
        size -= 2


# ---------- 例文（青のハイライトと強勢の ●） ----------

def parse_markup(s):
    """{…} と *…* を読み取り、[(文字, 青か, 強勢か)] にする。"""
    out, blue, stress = [], False, False
    for ch in s:
        if ch == "{":
            blue = True
        elif ch == "}":
            blue = False
        elif ch == "*":
            stress = not stress
        else:
            out.append((ch, blue, stress))
    return out


def rich_words(chars):
    """空白で単語に分け、単語ごとに同じ見た目の文字のまとまり（run）を作る。"""
    words, cur = [], []
    for c in chars + [(" ", False, False)]:
        if c[0] == " ":
            if cur:
                words.append(cur); cur = []
        else:
            cur.append(c)
    result = []
    for w in words:
        runs = []
        for ch, b, s in w:
            if runs and runs[-1][1] == b and runs[-1][2] == s:
                runs[-1][0] += ch
            else:
                runs.append([ch, b, s])
        result.append(runs)
    return result


def run_font(stress, size):
    return font("Bold" if stress else "Medium", size)


def word_width(draw, runs, size):
    return sum(draw.textlength(t, font=run_font(s, size)) for t, _, s in runs)


def ipa_list(ipa_text, n):
    """「例文NのIPA」を単語ごとに分ける（数が合わなければ空にする）。"""
    parts = ipa_text.split() if ipa_text else []
    return parts if len(parts) == n else [""] * n


def word_slots(draw, words, ipas, size, x):
    """単語ごとの置き場所。単語とIPAのうち幅の広い方に合わせ、両方を中央にそろえる。
    戻り値: [(文字の左端, 文字の幅, IPAの左端)], 全体の幅"""
    gap = draw.textlength(" ", font=font("Medium", size)) * 1.15
    fi = ipa_font(size * 0.62)
    out, cx = [], x
    for wd, ip in zip(words, ipas):
        tw = word_width(draw, wd, size)
        iw = draw.textlength(ip, font=fi) if ip else 0
        sw = max(tw, iw)
        out.append((cx + (sw - tw) / 2, tw, cx + (sw - iw) / 2))
        cx += sw + gap
    return out, cx - gap - x


def sentence_layout(draw, s, ipa_text, size):
    words = rich_words(parse_markup(s))
    ipas = ipa_list(ipa_text, len(words))
    return words, ipas


def sentence_width(draw, s, ipa_text, size):
    words, ipas = sentence_layout(draw, s, ipa_text, size)
    return word_slots(draw, words, ipas, size, 0)[1]


def draw_rich_line(draw, x, y, words, ipas, size, ipa_y):
    """例文1行を描く。青の背景 → 文字 → 単語の下にIPA。"""
    slots, _ = word_slots(draw, words, ipas, size, x)
    # 青の背景（となりの単語も青なら、あいだもつなげる）
    for i, wd in enumerate(words):
        sx = slots[i][0]
        for j, (t, b, st) in enumerate(wd):
            tw = draw.textlength(t, font=run_font(st, size))
            if b:
                left, right = sx, sx + tw
                if j == len(wd) - 1 and i + 1 < len(words) and words[i + 1][0][1]:
                    right = slots[i + 1][0]
                draw.rounded_rectangle([left - 4, y + size * 0.12, right + 4, y + size * 1.32],
                                       radius=8, fill=BLUE_BG)
            sx += tw
    # 文字
    for i, wd in enumerate(words):
        sx = slots[i][0]
        for t, b, st in wd:
            f = run_font(st, size)
            draw.text((sx, y), t, font=f, fill=BLUE if b else INK)
            sx += draw.textlength(t, font=f)
    # IPA
    fi = ipa_font(size * 0.62)
    for (tx, tw, ix), ip in zip(slots, ipas):
        if ip:
            draw.text((ix, ipa_y), ip, font=fi, fill=IPA_INK)
    return slots


# ---------- 強勢の波形 ----------

VOWELS = set("aeiouyAEIOUY")


def syllable_count(t):
    """つづりから音節の数をおおまかに数える（母音のかたまりの数）。"""
    letters = "".join(c for c in t if c.isalpha())
    if not letters:
        return 0
    n, prev = 0, False
    for c in letters:
        v = c in VOWELS
        if v and not prev:
            n += 1
        prev = v
    low = letters.lower()
    if n > 1 and low.endswith("e") and not low.endswith(("le", "ee", "ye")):
        n -= 1                                   # 語末の e は読まない（-e）
    if n > 1 and low.endswith("ed") and low[-3:-2] not in ("t", "d"):
        n -= 1                                   # walked, pushed の -ed
    if n == 0 and "n" in low:
        n = 1                                    # n't
    return n


def syllable_spans(draw, line, slots, size):
    """1行の各音節の (左端, 右端, 強勢か) を返す。強勢の音節は印のとおり、
    それ以外はつづりから数えて、文字幅を等分する。句読点の位置も返す。"""
    spans, breaks = [], []
    for wd, slot in zip(line, slots):
        cx = slot[0]
        for t, b, s in wd:
            f = run_font(s, size)
            core = t.rstrip(",.?!")
            tail = t[len(core):]
            cw = draw.textlength(core, font=f)
            n = 1 if s else syllable_count(core)
            for k in range(n):
                spans.append([cx + cw * k / n, cx + cw * (k + 1) / n, s])
            cx += cw
            if tail:
                breaks.append(len(spans))        # ここで句が切れる
                cx += draw.textlength(tail, font=f)
    return spans, breaks


def draw_wave(draw, line, slots, y, size, band_h, color_strong, color_weak):
    """強勢の波形を描く。句の最後の強勢（焦点）が最も高い山、ほかの強勢が中くらい、
    弱い音節が低い山。"""
    import math
    spans, breaks = syllable_spans(draw, line, slots, size)
    if not spans:
        return
    # 句ごとに最後の強勢を焦点にする
    level = [0.16] * len(spans)
    start = 0
    for end in breaks + [len(spans)]:
        stressed = [i for i in range(start, end) if spans[i][2]]
        for i in stressed:
            level[i] = 0.48
        if stressed:
            level[stressed[-1]] = 1.0
        start = end
    mid = y + band_h / 2
    half = band_h / 2
    x0, x1 = spans[0][0], spans[-1][1]
    step, bar = 6, 4                                  # 棒の間隔と太さ（文字の大きさによらず一定）
    xx = x0
    while xx <= x1:
        amp, lvl = 0.0, 0.0
        for (a, b, _), lv in zip(spans, level):
            if a <= xx <= b:
                ph = (xx - a) / max(1, b - a)
                env = math.sin(math.pi * ph) ** 0.8          # 音節ごとの山
                if lv * env > amp:
                    amp, lvl = lv * env, lv
        jitter = 0.78 + 0.22 * abs(math.sin(xx * 0.9) * math.cos(xx * 0.37))
        h = max(1.5, half * amp * jitter)
        col = FOCUS if lvl >= 1.0 else (color_strong if lvl > 0.3 else color_weak)
        draw.rounded_rectangle([xx, mid - h, xx + bar, mid + h], radius=bar / 2, fill=col)
        xx += step

# ---------- カード ----------

def examples_of(row):
    ex = []
    for n in (1, 2, 3):
        s = row.get(f"例文{n}", "").strip()
        if s:
            ip = row.get(f"例文{n}のIPA", "").strip()
            if not ip:
                try:
                    import ipa as ipa_mod           # IPAの列が空なら発音辞書から作る
                    ip = ipa_mod.sentence_ipa(s)
                except Exception:
                    ip = ""
            ex.append((s, row.get(f"例文{n}の訳", "").strip(), row.get(f"例文{n}の動詞", "").strip(), ip))
    return ex


def build(d, row, th, k):
    """大きさの倍率 k で本文を組み、描く手順（ops）と全体の高さを返す。"""
    inner = W - 2 * M
    ops, y = [], 0

    fh, lines = fit_lines(d, row["見出し"], "Bold", 86 * k, inner, 2, min_size=int(52 * k))
    for ln in lines:
        ops.append(("text", y, M, ln, fh, INK)); y += int(fh.size * 1.22)
    us, uk = row.get("発音（米）", "").strip(), row.get("発音（英）", "").strip()
    if us or uk:
        y += int(fh.size * 0.16)                      # 見出しの p, g などの下の部分と重ならないように
        hs = int(30 * k)
        two = us != uk and hipa_width(d, us, uk, hs) > inner      # 1行に入らなければ米・英を2行に
        ops.append(("hipa", y, us, uk, hs, two)); y += int(hs * 1.5) * (2 if two else 1)
    y += int(10 * k)
    fm, lines = fit_lines(d, row["意味・要点"], "Medium", 46 * k, inner, 2)
    for ln in lines:
        ops.append(("text", y, M, ln, fm, th["accent"])); y += int(fm.size * 1.35)
    for label, key, color in (("活用", "活用", th["accent"]), ("名詞", "可算・不可算", th["accent"]),
                              ("冠詞", "冠詞の注意", ARTICLE)):
        v = row.get(key, "").strip()
        if v:
            y += int(8 * k)
            size = 26 * k                                  # 1行に入るまで小さくする
            while size > 18 and d.textlength(label, font=font("Medium", size)) + 34 + \
                    d.textlength(v, font=font("Medium", size)) > inner:
                size -= 1
            fv = font("Medium", size)
            ops.append(("info", y, label, v, fv, color)); y += int(fv.size * 1.6)

    ex = examples_of(row)
    if not ex:
        y += int(44 * k)
        ops.append(("rule", y)); y += int(60 * k)
        f = font("Regular", 44 * k)
        ops.append(("text", y, M, "くわしくはキャプションで →", f, GRAY)); y += int(f.size * 1.4)
        return ops, y

    y += int(22 * k)
    ops.append(("rule", y)); y += int(30 * k)
    num_w = int(52 * k)
    text_x, text_w = M + num_w, inner - num_w
    es = int(42 * k)                                 # 例文の文字の大きさ
    # 3つの例文をそろえて同じ大きさにする：いちばん長い文が1行に入る大きさ
    size = es
    while size > 18 and any(sentence_width(d, s_, ip_, size) > text_w for s_, _, _, ip_ in ex):
        size -= 1
    for i, (s, ja, verb, ip) in enumerate(ex, 1):
        ops.append(("num", y, i, size))
        words, ipas = sentence_layout(d, s, ip, size)  # 例文は必ず1行
        ipa_dy = int(size * 1.36)
        ops.append(("rich", y, text_x, words, ipas, size, ipa_dy))
        y += ipa_dy + int(size * 0.62 * 1.5)
        band = int(es * 1.0)
        ops.append(("wave", y, text_x, words, ipas, size, band)); y += band + int(8 * k)
        if verb:
            vtext, _, tense = verb.partition("｜")
            vs = 25 * k                                  # 1行に入るまで小さくする
            while vs > 16 and verb_width(d, "述語動詞  " + vtext.strip(), tense.strip(), font("Medium", vs)) > text_w:
                vs -= 1
            fv = font("Medium", vs)
            ops.append(("verb", y, text_x, "述語動詞  " + vtext.strip(), tense.strip(), fv, th)); y += int(fv.size * 1.75)
        if ja:
            fj, lines = fit_lines(d, ja, "Regular", 29 * k, text_w, 2, min_size=int(24 * k))
            for ln in lines:
                ops.append(("text", y, text_x, ln, fj, GRAY)); y += int(fj.size * 1.4)
        y += int(18 * k)

    # 凡例
    y += int(6 * k)
    ops.append(("legend", y, int(26 * k))); y += int(26 * k * 1.4)
    return ops, y


def verb_width(d, vtext, tense, f):
    w = d.textlength(vtext, font=f) + 24
    if tense:
        w += 34 + d.textlength(tense, font=f) + 24
    return w


def hipa_width(d, us, uk, size):
    fl, fi = font("Bold", size * 0.8), ipa_font(size)
    w = 0
    for lab, ip in (("米", us), ("英", uk)):
        w += d.textlength(lab, font=fl) + 26 + d.textlength(f"/{ip}/", font=fi) + 34
    return w


def render(d, ops, off, th):
    for op in ops:
        kind, y = op[0], op[1] + off
        if kind == "text":
            _, _, x, ln, f, fill = op
            d.text((x, y), ln, font=f, fill=fill)
        elif kind == "rule":
            d.line([M, y, M + 160, y], fill=th["accent"], width=6)
        elif kind == "num":
            _, _, n, es = op
            r = es * 0.48
            cx, cy = M + r, y + es * 0.72
            d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=th["accent"])
            f = font("Bold", es * 0.6)
            t = str(n)
            d.text((cx - d.textlength(t, font=f) / 2, cy - f.size * 0.68), t, font=f, fill="white")
        elif kind == "rich":
            _, _, x, words, ipas, size, ipa_dy = op
            draw_rich_line(d, x, y, words, ipas, size, y + ipa_dy)
        elif kind == "wave":
            _, _, x, words, ipas, size, band = op
            slots, _ = word_slots(d, words, ipas, size, x)
            draw_wave(d, words, slots, y, size, band, STRESS, WAVE_WEAK)
        elif kind == "hipa":
            _, _, us, uk, size, two = op
            fl, fi = font("Bold", size * 0.8), ipa_font(size)
            x = M
            pairs = [("米・英", us)] if us == uk else [("米", us), ("英", uk)]
            for n, (lab, ip) in enumerate(pairs):
                if not ip:
                    continue
                if two and n == 1:
                    x, y = M, y + int(size * 1.5)
                lw = d.textlength(lab, font=fl)
                d.rounded_rectangle([x, y + size * 0.15, x + lw + 16, y + size * 1.25], radius=6, fill=(225, 232, 231))
                d.text((x + 8, y + size * 0.12), lab, font=fl, fill=GRAY)
                x += lw + 26
                t = f"/{ip}/"
                d.text((x, y), t, font=fi, fill=IPA_INK)
                x += d.textlength(t, font=fi) + 34
        elif kind == "info":
            _, _, label, v, f, color = op
            lw = d.textlength(label, font=f)
            d.rounded_rectangle([M, y + f.size * 0.05, M + lw + 20, y + f.size * 1.45], radius=int(f.size * 0.7), fill=color)
            d.text((M + 10, y), label, font=f, fill="white")
            d.text((M + lw + 34, y), v, font=f, fill=color if color == ARTICLE else INK)
        elif kind == "verb":
            _, _, x, t, tense, f, th_ = op
            tw = d.textlength(t, font=f)
            d.rounded_rectangle([x - 2, y + f.size * 0.05, x + tw + 22, y + f.size * 1.5],
                                radius=int(f.size * 0.7), outline=th_["accent"], width=2)
            d.text((x + 10, y), t, font=f, fill=th_["accent"])
            if tense:                                    # 時制の札（塗りつぶし）
                x2 = x + tw + 34
                t2w = d.textlength(tense, font=f)
                d.rounded_rectangle([x2, y + f.size * 0.05, x2 + t2w + 24, y + f.size * 1.5],
                                    radius=int(f.size * 0.7), fill=TENSE_BG)
                d.text((x2 + 12, y), tense, font=f, fill=TENSE_INK)
        elif kind == "legend":
            size = op[2]
            f = font("Regular", size)
            x = M
            for i, hh in enumerate((0.25, 0.6, 0.35, 0.15)):   # 小さな波形のアイコン
                bx = x + i * 9
                h2 = size * hh
                col = STRESS if hh > 0.5 else WAVE_WEAK
                d.rounded_rectangle([bx, y + size * 0.72 - h2, bx + 5, y + size * 0.72 + h2], radius=2, fill=col)
            x += 4 * 9 + 8
            t = "赤い山＝強く読む音節（いちばん高い山＝句の焦点）"
            d.text((x, y), t, font=f, fill=GRAY); x += d.textlength(t, font=f) + 36
            t2 = "今日の単語"
            tw = d.textlength(t2, font=f)
            d.rounded_rectangle([x - 4, y + size * 0.1, x + tw + 4, y + size * 1.35], radius=6, fill=BLUE_BG)
            d.text((x, y), t2, font=f, fill=BLUE)


def make_card(row):
    th = THEMES[row["アカウント"]]
    img = Image.new("RGB", (W, H), th["bg"])
    d = ImageDraw.Draw(img)

    # 上の帯とラベル
    d.rectangle([0, 0, W, 18], fill=th["accent"])
    label = row["種類"] if row["対象"] in ("全員", "英語教師") else f'{row["種類"]}｜{row["対象"]}'
    fl = font("Bold", 38)
    tw = d.textlength(label, font=fl)
    d.rounded_rectangle([M, 76, M + tw + 52, 142], radius=33, fill=th["accent"])
    d.text((M + 26, 83), label, font=fl, fill="white")

    # 本文：入りきるまで少しずつ小さくする
    top, bottom = 168, H - (186 if th.get("cta") else 136)
    for k in (1.12, 1.06, 1.0, 0.96, 0.92, 0.88, 0.84, 0.8, 0.76, 0.72):
        ops, h = build(d, row, th, k)
        if h <= bottom - top:
            break
    off = top + max(0, (bottom - top - h) // 2)
    render(d, ops, off, th)

    # 個別指導の案内（学習者向けだけ）
    if th.get("cta"):
        size = 27
        while size > 18 and d.textlength(th["cta"], font=font("Bold", size)) > W - 2 * M - 40:
            size -= 1
        fc = font("Bold", size)
        d.rounded_rectangle([M, H - 176, W - M, H - 132], radius=22, fill=th["accent"])
        tw = d.textlength(th["cta"], font=fc)
        d.text(((W - tw) / 2, H - 154 - size * 0.62), th["cta"], font=fc, fill="white")

    # フッター
    d.line([M, H - 118, W - M, H - 118], fill=(210, 210, 210), width=2)
    d.text((M, H - 98), BRAND, font=font("Bold", 50), fill=th["accent"])
    fs = font("Regular", 32)
    d.text((W - M - d.textlength(th["sub"], font=fs), H - 86), th["sub"], font=fs, fill=GRAY)

    os.makedirs(OUT_DIR, exist_ok=True)
    path = os.path.join(OUT_DIR, f'{row["日付"]}_{th["slug"]}.png')
    img.save(path, optimize=True)
    return path, h <= bottom - top


def main():
    with open(CSV_PATH, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    n, tight = 0, []
    for r in rows:
        r["日付"] = norm_date(r["日付"])
        if r["アカウント"] in THEMES:
            _, ok = make_card(r)
            n += 1
            if not ok:
                tight.append(r["日付"])
    print(f"{n} 枚のカードを {OUT_DIR}/ に作りました")
    if tight:
        print("文字が多くて入りきらない可能性があるカード:", ", ".join(tight))


if __name__ == "__main__":
    main()
