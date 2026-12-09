"""例文の各単語に米音（一般米語）のIPAを付けます。

発音辞書 CMUdict を使い、強く読まない機能語（a, the, to, of など）は弱形にします。
スプレッドシートの「例文NのIPA」列が空のときだけ使われます。手で直したIPAが入っていれば、そちらが優先です。
"""
import re

ARPA = {
    "AA": "ɑː", "AE": "æ", "AO": "ɔː", "AW": "aʊ", "AY": "aɪ", "EH": "e", "EY": "eɪ",
    "IH": "ɪ", "IY": "iː", "OW": "oʊ", "OY": "ɔɪ", "UH": "ʊ", "UW": "uː",
    "B": "b", "CH": "tʃ", "D": "d", "DH": "ð", "F": "f", "G": "ɡ", "HH": "h", "JH": "dʒ",
    "K": "k", "L": "l", "M": "m", "N": "n", "NG": "ŋ", "P": "p", "R": "r", "S": "s",
    "SH": "ʃ", "T": "t", "TH": "θ", "V": "v", "W": "w", "Y": "j", "Z": "z", "ZH": "ʒ",
}
# 英語の語頭に来られる子音の並び（強勢記号を音節の頭に置くため）
ONSETS = {
    "", "p", "b", "t", "d", "k", "ɡ", "f", "v", "θ", "ð", "s", "z", "ʃ", "ʒ", "h", "tʃ", "dʒ",
    "m", "n", "l", "r", "w", "j",
    "pl", "pr", "bl", "br", "tr", "dr", "kl", "kr", "ɡl", "ɡr", "fl", "fr", "θr", "ʃr",
    "sp", "st", "sk", "sm", "sn", "sl", "sw", "tw", "dw", "kw", "pj", "bj", "kj", "fj", "mj", "vj", "hj",
    "spl", "spr", "str", "skr", "skw", "spj", "skj",
}
# 強く読まないときの弱形
WEAK = {
    "a": "ə", "an": "ən", "the": "ðə", "to": "tə", "for": "fɚ", "of": "əv", "and": "ənd",
    "at": "ət", "from": "frəm", "was": "wəz", "were": "wɚ", "are": "ɚ", "has": "həz",
    "could": "kəd", "should": "ʃəd", "can": "kən", "your": "jɚ", "but": "bət", "as": "əz",
    "some": "səm", "than": "ðən", "her": "hɚ",
}
# 辞書にない語や、辞書の発音が例文の意味・品詞と合わない語
EXTRA = {
    "read": "riːd",                 # 現在形（過去形 /red/ ではない）
    "increase": "ˈɪnkriːs",         # 名詞
    "elaborate": "ɪˈlæbəreɪt",      # 動詞
    "elaborated": "ɪˈlæbəreɪtɪd",
    "updated": "ˈʌpdeɪtɪd",         # 形容詞（the updated schedule）
    "significant": "sɪɡˈnɪfɪkənt",
    "practice": "ˈpræktɪs",
    "difference": "ˈdɪfrəns",
    "every": "ˈevri",
    "schedule": "ˈskedʒuːl",
    "email": "ˈiːmeɪl",
    "online": "ɑːnˈlaɪn",           # 副詞（study online）
}
AUX_HAVE = {"have": "həv", "has": "həz", "had": "həd"}
PARTICIPLES = {"been", "made", "become", "paid", "done", "had", "got", "gotten", "come", "gone",
               "seen", "taken", "given", "known", "found", "left", "kept", "told", "said", "heard"}

_cmu = None


def cmu():
    global _cmu
    if _cmu is None:
        import cmudict
        _cmu = cmudict.dict()
    return _cmu


def arpa_to_ipa(phones):
    """ARPAbet の並びを IPA にする。主強勢 ˈ だけを付ける（2音節以上の語）。"""
    syl = []           # [(子音の並び, 母音, 強勢)]
    cons = []
    tail = []
    for p in phones:
        m = re.match(r"([A-Z]+)(\d?)$", p)
        base, st = m.group(1), m.group(2)
        if st:  # 母音
            if base == "ER":
                v = "ɝː" if st == "1" else "ɚ"
            elif base == "AH":
                v = "ʌ" if st == "1" else "ə"
            elif base == "UW" and st == "0":
                v = "u"
            elif base == "IY" and st == "0":
                v = "IY0"            # 語末なら i、それ以外は ɪ（下で決める）
            else:
                v = ARPA[base]
            syl.append((cons, v, st == "1"))
            cons = []
        else:
            cons.append(ARPA[base])
    tail = cons
    def happy(i):  # 語末、または次の母音の直前なら i、それ以外は ɪ
        if i == len(syl) - 1:
            return not tail
        return not syl[i + 1][0]
    syl = [(c, ("i" if (v == "IY0" and happy(i)) else ("ɪ" if v == "IY0" else v)), st)
           for i, (c, v, st) in enumerate(syl)]
    multi = len(syl) > 1
    out = ""
    for i, (c, v, stressed) in enumerate(syl):
        if multi and stressed:
            # 子音の並びのうち、音節の頭になれる最長の部分の前に ˈ を置く
            k = 0
            while k < len(c) and "".join(c[k:]) not in ONSETS:
                k += 1
            out += "".join(c[:k]) + "ˈ" + "".join(c[k:]) + v
        else:
            out += "".join(c) + v
    return out + "".join(tail)


def word_ipa(word, stressed, next_word=""):
    """1語のIPA。word は記号を除いた語。"""
    w = word.lower().replace("’", "'")
    if not stressed and w in AUX_HAVE:          # 助動詞の have（後ろが過去分詞）だけ弱形
        n = next_word.lower()
        if n.endswith(("ed", "en")) or n in PARTICIPLES:
            return AUX_HAVE[w]
    if not stressed and w in WEAK:
        if w == "the" and next_word and next_word[0].lower() in "aeiou":
            return "ði"
        return WEAK[w]
    if w in EXTRA:
        return EXTRA[w]
    prons = cmu().get(w)
    if not prons:
        return "?"
    return arpa_to_ipa(prons[0])


def sentence_ipa(markup):
    """{…} と *…* の付いた例文から、単語ごとのIPAを空白区切りで返す。"""
    words = markup.split()
    plain = [re.sub(r"[{}*]", "", w) for w in words]
    core = [re.sub(r"[^A-Za-z']", "", p) for p in plain]
    out = []
    for i, (w, c) in enumerate(zip(words, core)):
        stressed = "*" in w
        nxt = core[i + 1] if i + 1 < len(core) else ""
        out.append(word_ipa(c, stressed, nxt) if c else "")
    return " ".join(out)
