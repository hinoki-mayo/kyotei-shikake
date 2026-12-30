"""レースのページの文章: そのレースの選手・モーター・展示・スタートの数字から、見どころと各艇のひとことを作る

決まり文句を言い換えるのではなく、6艇の中で目立つ材料(数字)を選んで書くので、レースごとに中身が変わる。
pred は predictions の1レース分、vw は race_view.view() の結果、live は entries の1レース分(展示タイムなど)。
"""


def _pct(x):
    return f"{x * 100:.0f}%" if x >= 0.095 else f"{x * 100:.1f}%"


def _rank(vals, k, high=True):
    """6艇の中で k が何番目か(同じ値は同じ順位)。値がないときは None"""
    if vals[k] is None:
        return None
    xs = [v for v in vals if v is not None]
    return 1 + sum(1 for v in xs if (v > vals[k] if high else v < vals[k]))


def _facts(pred, k, live):
    """その艇の材料を(目立ち度, 文の部品)で。目立つものほど先に使う"""
    bs = pred["boats"]
    b = bs[k]
    out = []
    win = [x.get("nat_win") for x in bs]
    r = _rank(win, k)
    if r == 1 and win[k]:
        out.append((3, f"勝率{win[k]:.2f}は6艇でいちばん" + (f"の{b['grade']}" if b.get("grade") else ""), True))
    elif b.get("grade") == "A1":
        out.append((2, f"A1級（勝率{win[k]:.2f}）" if win[k] else "A1級", True))
    elif r == 6 and win[k]:
        out.append((1.5, f"勝率{win[k]:.2f}は6艇でいちばん低い", False))
    mot = [x.get("motor_2r") for x in bs]
    r = _rank(mot, k)
    if r == 1 and mot[k]:
        out.append((2.5, f"モーターの2連率{mot[k]:.0f}%は6艇でいちばん", True))
    elif r == 6 and mot[k] is not None:
        out.append((1.5, f"モーターの2連率{mot[k]:.0f}%は6艇でいちばん低い", False))
    tj = (live or {}).get("tenji")
    if tj and len(tj) == 6 and all(tj):
        t = [tj[x["waku"] - 1] for x in bs]
        r = _rank(t, k, high=False)
        if r == 1:
            out.append((2.8, f"展示タイム{t[k]:.2f}は6艇で一番時計", True))
        elif r == 6:
            out.append((1.8, f"展示タイム{t[k]:.2f}は6艇でいちばん遅い", False))
    st = list(pred["st"])
    r = _rank(st, k, high=False)
    if r == 1:
        out.append((2.2, f"スタートの予想{st[k]:.2f}は6艇で最速", True))
    elif r == 6:
        out.append((1.6, f"スタートの予想{st[k]:.2f}は6艇でいちばん遅い", False))
    if b["course"] != b["waku"]:
        out.append((2.6, f"{b['waku']}枠から{b['course']}コースに" + ("動いて内へ" if b["course"] < b["waku"] else "回って外へ"), b["course"] < b["waku"]))
    if pred["fcnt"][k]:
        out.append((2.4, f"F{pred['fcnt'][k]}持ちでスタートは慎重になりやすい", False))
    out.sort(key=lambda x: -x[0])
    return [(t, g) for _, t, g in out]


def _join(fs):
    """良い材料と悪い材料を「〜、〜だが、〜」の形でつなぐ"""
    good = [t for t, g in fs if g]
    bad = [t for t, g in fs if not g]
    if good and bad:
        return "、".join(good) + "。ただ、" + "、".join(bad) + "。"
    return "、".join(good or bad) + "。" if (good or bad) else ""


def _verdict(vb):
    p1, p2, p3 = vb["p1"], vb["p2"], vb["p3"]
    if p1 >= 0.45:
        return f"1着{_pct(p1)}で、頭から信頼できる。"
    if p1 >= 0.20:
        return f"1着{_pct(p1)}、頭まで狙える。"
    if p2 >= 0.25:
        return f"1着は{_pct(p1)}でも2着が{_pct(p2)}、2着の軸に向く。"
    if p1 + p2 + p3 >= 0.45:
        return f"3着以内{_pct(p1 + p2 + p3)}、押さえに入れたい。"
    return f"3着以内は{_pct(p1 + p2 + p3)}と薄く、今回は軽視でいい。"


def boat_notes(pred, vw, live, lines):
    """各艇のひとこと {k: 文}。lines は scene の動き(「内でじっと差し場を待つ」など)"""
    out = {}
    for k, b in enumerate(pred["boats"]):
        vb = vw["boats"][k] if vw else None
        move = (lines or {}).get(str(k), "")
        fs = _facts(pred, k, live)[:2]
        s = ((move + "。") if move else "") + _join(fs)
        pressed = bool(move) and ("叩かれ" in move or "攻められ" in move)
        if vb and vb["heat"] > 0:
            s += f"2着以内{_pct(vb['p1'] + vb['p2'])}は、本人のいつもの{b['course']}コース（{_pct(vb['base2'])}）よりかなり高い。"
        elif vb and vb["heat"] < 0:
            s += f"2着以内{_pct(vb['p1'] + vb['p2'])}は、本人のいつもの{b['course']}コース（{_pct(vb['base2'])}）より低い。"
        if vb:
            # 展開図では攻められる形でも、確率では逃げが本線のとき
            s += ("それでも" if pressed and vb["p1"] >= 0.45 else "") + _verdict(vb)
        out[k] = s
    return out


def race_story(pred, vw, live):
    """このレースの見どころ(2〜4文)。主役・迎え撃つイン・面白い艇の順に、その艇の材料と数字で書く"""
    if not vw:
        return ""
    bs = pred["boats"]
    vb = vw["boats"]
    fav = max(range(6), key=lambda k: vb[k]["p1"])
    inn = next((k for k in range(6) if bs[k]["course"] == 1), 0)
    out = []
    why = [t for t, g in _facts(pred, fav, live) if g][:2]
    name = f"{bs[fav]['waku']}号艇の{bs[fav]['name']}"
    if fav == inn:
        out.append(f"主役はインの{name}。" + ("、".join(why) + "。" if why else "") + f"逃げ切りは{_pct(vb[fav]['p1'])}"
                   + ("と堅い。" if vb[fav]["p1"] >= 0.6 else "で、ほかの艇にもチャンスがある。" if vb[fav]["p1"] < 0.45 else "。"))
    else:
        out.append(f"主役は{name}（{bs[fav]['course']}コース）。" + ("、".join(why) + "。" if why else "") + f"1着{_pct(vb[fav]['p1'])}で頭の本命。")
        d = vb[inn]["base1"] - vb[inn]["p1"]
        out.append(f"迎え撃つインの{bs[inn]['name']}は1着{_pct(vb[inn]['p1'])}"
                   + (f"と、本人のいつもの1コース（{_pct(vb[inn]['base1'])}）を大きく下回る。" if d >= 0.1 else "。"))
    hot = max((k for k in range(6) if k != fav), key=lambda k: vb[k]["p1"] + vb[k]["p2"] - vb[k]["base2"])
    d = vb[hot]["p1"] + vb[hot]["p2"] - vb[hot]["base2"]
    if d >= 0.08:
        hw = [t for t, g in _facts(pred, hot, live) if g][:1]
        out.append(f"面白いのは{bs[hot]['waku']}号艇の{bs[hot]['name']}。" + (hw[0] + "。" if hw else "")
                   + f"2着以内{_pct(vb[hot]['p1'] + vb[hot]['p2'])}は、本人のいつもの{bs[hot]['course']}コース（{_pct(vb[hot]['base2'])}）よりぐっと高い。")
    if vw.get("top2"):
        c, p = vw["top2"][0]
        out.append(f"2連単でいちばん来そうなのは{c}（{_pct(p)}）。")
    return "".join(out)


def pre_story(info, boats, series=None, n_series=0, vst=None):
    """展示前の見どころ(出走表だけで書く)。boats は出走表の6行(枠順)、series は節間成績、vst は場の傾向"""
    if not boats or len(boats) < 6:
        return ""
    series = series or {}
    bs = sorted(boats, key=lambda b: b["waku"])
    nm = lambda b: f"{b['waku']}号艇の{str(b['name']).replace(chr(12288), '')}"
    win = [float(b.get("nat_win") or 0) for b in bs]
    one = bs[0]
    r1 = 1 + sum(1 for w in win if w > win[0])
    out = []
    a_out = [b for b in bs[1:] if b.get("grade") == "A1"]
    if r1 == 1:
        out.append(f"インの{nm(one)}は{one.get('grade', '')}で勝率{win[0]:.2f}、6艇でいちばん。")
    else:
        top = max(bs, key=lambda b: float(b.get("nat_win") or 0))
        out.append(f"インの{nm(one)}は{one.get('grade', '')}・勝率{win[0]:.2f}で、6艇で{r1}番目。"
                   f"いちばん勝率が高いのは{nm(top)}（{top.get('grade', '')}・{float(top['nat_win']):.2f}）。")
    if a_out:
        out.append("外のA1は" + "・".join(f"{b['waku']}号艇" for b in a_out) + f"の{len(a_out)}人。")
    if vst and vst.get("part"):
        r = int(info.get("race") or 0)
        part = "1〜4R" if r <= 4 else ("5〜8R" if r <= 8 else "9〜12R")
        p = vst["part"].get(part)
        if p is not None:
            out.append(f"この場の{part}は、インの1着が{p:.0%}。")
    mot = [float(b.get("motor_2r") or 0) for b in bs]
    m = max(range(6), key=lambda k: mot[k])
    if mot[m] > 0:
        out.append(f"モーターの2連率は{nm(bs[m])}の{mot[m]:.0f}%が6艇でいちばん。")
    loc = [(float(b.get("loc_win") or 0) - float(b.get("nat_win") or 0), b) for b in bs if b.get("loc_win")]
    if loc:
        d, b = max(loc, key=lambda x: x[0])
        if d >= 0.8:
            out.append(f"{nm(b)}はこの場の勝率{float(b['loc_win']):.2f}が全国（{float(b['nat_win']):.2f}）より高い、当地が得意な選手。")
    hot = [(series.get(b.get("toban"), {}), b) for b in bs]
    hot = [(s, b) for s, b in hot if s and s.get("n", 0) >= 3]
    if hot and n_series:
        s, b = min(hot, key=lambda x: x[0].get("pos", 99))
        if s.get("pos", 99) <= max(3, n_series // 10):
            out.append(f"今節の調子がいいのは{nm(b)}で、節間{s['pt']:.2f}点（{s['pos']}位/{n_series}人）。")
    look = [f"{one['waku']}号艇のスタート"]
    if m != 0:
        look.append(f"{bs[m]['waku']}号艇の展示タイム")
    out.append("展示では、" + "と".join(look) + "に注目。")
    return "".join(out)


def recap(pred, vw, result, judge=None):
    """結果のあとの振り返り。予想(確率)と結果を並べて、何が読みどおりで何が外れたかを書く"""
    if not (pred and vw and result and result.get("by_waku")):
        return ""
    by = result["by_waku"]
    order = sorted(by.items(), key=lambda kv: str(kv[1]))
    w1 = order[0][0]
    bs = {b["waku"]: b for b in pred["boats"]}
    vb = {b["waku"]: b for b in vw["boats"]}
    if w1 not in vb:
        return ""
    out = []
    km = result.get("kimarite") or ""
    out.append(f"勝ったのは{w1}号艇の{bs[w1]['name']}（{bs[w1]['course']}コース）" + (f"、決まり手は「{km}」。" if km else "。"))
    fav = max(vb.values(), key=lambda b: b["p1"])
    if fav["waku"] == w1:
        out.append(f"予想の本命どおりで、1着の確率は{_pct(fav['p1'])}だった。")
    else:
        fr = by.get(fav["waku"])
        fr = f"{int(fr)}着" if str(fr).isdigit() else "着外"
        out.append(f"本命の{fav['waku']}号艇（1着{_pct(fav['p1'])}）は{fr}。勝った{w1}号艇の1着の確率は{_pct(vb[w1]['p1'])}"
                   + ("で、予想でも2番手以内に見ていた。" if sorted(vb.values(), key=lambda b: -b["p1"]).index(vb[w1]) <= 1 else "と低く、読めなかった一着。"))
    sc = pred.get("scene") or {}
    if sc.get("move") and sc.get("shu") is not None:
        exp_w = pred["boats"][sc["shu"]]["waku"] if sc.get("pressed") else pred["boats"][0]["waku"]
        exp_m = sc["move"] if sc.get("pressed") else "逃げ"
        if exp_w == w1 and km and km.replace("捲", "まく") .startswith(exp_m[:2]):
            out.append(f"展開予想の「{exp_w}号艇の{exp_m}」がそのまま決まった。")
        elif km:
            out.append(f"展開予想は「{exp_w}号艇の{exp_m}」で、実際は「{w1}号艇の{km}」。")
    c3, y3 = result.get("combo3t"), result.get("payout3t")
    if isinstance(c3, str):
        p = dict(vw.get("top3_all") or []).get(c3)
        if p is not None and isinstance(y3, (int, float)) and y3 == y3:
            out.append(f"3連単{c3}は{int(y3):,}円で、予想ではこの並びの確率は{_pct(p)}"
                       + ("。万舟の波乱だった。" if y3 >= 10000 else "。"))
    if judge:
        lab, ok = judge
        out.append(f"道場の予想は「{lab}」。" if ok else "道場の予想は外れ。")
    return "".join(out)
