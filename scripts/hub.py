"""ずっと残るページ: 選手のページ、条件で集計する道具、節のまとめ、場のモーター一覧

build_site.main() から呼ぶ。ページの外枠(page)や艇の色(chip)は build_site のものを受け取る。
どの文章も、そのページの数字の中で目立つものを選んで書く(決まり文句の言い換えはしない)。
"""
import datetime as dt
import html
import json

import pandas as pd

from common import DATA
from parse import VENUES

SLUG = {"01": "kiryu", "02": "toda", "03": "edogawa", "04": "heiwajima", "05": "tamagawa", "06": "hamanako", "07": "gamagori",
        "08": "tokoname", "09": "tsu", "10": "mikuni", "11": "biwako", "12": "suminoe", "13": "amagasaki", "14": "naruto",
        "15": "marugame", "16": "kojima", "17": "miyajima", "18": "tokuyama", "19": "shimonoseki", "20": "wakamatsu",
        "21": "ashiya", "22": "fukuoka", "23": "karatsu", "24": "omura"}
RES_COLS = ["date", "jcd", "race", "rtype", "kimarite", "rank", "waku", "toban", "name", "course", "stv", "motor", "wind",
            "combo3t", "payout3t"]
E = html.escape


def _pct(x):
    return f"{x * 100:.0f}%" if x >= 0.095 else f"{x * 100:.1f}%"


def _st(x):
    return "" if x is None or x != x else f"{x:.2f}"


def _days_ago(date, n):
    return (dt.datetime.strptime(date, "%Y%m%d") - dt.timedelta(days=n)).strftime("%Y%m%d")


def load_results(since):
    fs = [DATA / "results" / f"{y}.parquet" for y in range(int(since[:4]), int(since[:4]) + 3)]
    parts = []
    for f in fs:
        if f.exists():
            have = pd.read_parquet(f).columns
            parts.append(pd.read_parquet(f, columns=[c for c in RES_COLS if c in have]))
    if not parts:
        return pd.DataFrame(columns=RES_COLS)
    r = pd.concat(parts)
    r = r[r.date >= since].copy()
    r["w"] = r["rank"] == "01"
    r["t2"] = r["rank"].isin(["01", "02"])
    r["t3"] = r["rank"].isin(["01", "02", "03"])
    return r


def load_programs(since):
    parts = [pd.read_parquet(DATA / "programs" / f"{y}.parquet") for y in range(int(since[:4]), int(since[:4]) + 3)
             if (DATA / "programs" / f"{y}.parquet").exists()]
    if not parts:
        return pd.DataFrame()
    p = pd.concat(parts)
    return p[p.date >= since]


def racer_url(toban):
    return f"/racer/{toban}"


# ---------------- 選手のページ ----------------

def _racer_text(b, cs, base, st_rank, n_st, last10, venues):
    nm = str(b["name"]).replace("\u3000", "")
    out = [f"{nm}は{b['branch']}支部の{b['grade']}級、{b['age']}歳。全国勝率は{b['nat_win']:.2f}。"]
    good = [(c, x) for c, x in cs.items() if x["n"] >= 8]
    if good:
        c, x = max(good, key=lambda cx: cx[1]["w"] - base[cx[0]])
        if x["w"] - base[c] >= 0.03:
            out.append(f"いちばん得意なのは{c}コースで、1着{_pct(x['w'])}（全選手の平均{_pct(base[c])}）、{x['n']}走。")
        if 1 in cs and cs[1]["n"] >= 8 and c != 1:
            x1 = cs[1]
            out.append(f"1コースからの逃げ切りは{_pct(x1['w'])}" + ("で、平均を上回る。" if x1["w"] > base[1] else "で、平均を下回る。"))
    if st_rank is not None:
        top = st_rank / n_st
        out.append(f"平均スタートは{b['st']:.2f}" + (f"で、全選手の上位{max(1, round(top * 100))}%に入る速さ。" if top <= 0.3 else
                                                   "で、遅めの部類。" if top >= 0.7 else "で、真ん中あたり。"))
    if len(last10):
        w = int(last10.w.sum())
        t3 = int(last10.t3.sum())
        out.append(f"直近{len(last10)}走は1着{w}回、3着以内{t3}回" + ("と好調。" if t3 >= 7 else "。"))
    if venues:
        jcd, p, n = venues
        out.append(f"場別では{VENUES.get(jcd, jcd)}での1着{_pct(p)}（{n}走）がいちばん。")
    return "".join(out)


def racer_pages(out, page, chip, today, prog_today=None):
    """直近180日に番組表に載った選手それぞれのページと、選手の一覧。作ったURLを返す"""
    since = _days_ago(today, 365)
    r = load_results(since)
    prog = load_programs(_days_ago(today, 180))
    if prog.empty or r.empty:
        return []
    latest = prog.sort_values("date").drop_duplicates("toban", keep="last").set_index("toban")
    rv = r[r.course.notna()]
    base = rv.groupby("course").w.mean().to_dict()
    st = rv.groupby("toban").stv.mean()
    st_n = rv.groupby("toban").stv.count()
    st = st[st_n >= 10]
    st_order = st.rank(method="min")
    by_r = {t: g for t, g in rv.groupby("toban")}
    today_rows = {}
    if prog_today is not None and len(prog_today):
        for x in prog_today.itertuples():
            today_rows.setdefault(x.toban, []).append(x)
    d = out / "racer"
    d.mkdir(parents=True, exist_ok=True)
    urls, items = [], []
    for toban, b in latest.iterrows():
        g = by_r.get(toban)
        b = dict(b)
        b["st"] = float(st.get(toban)) if toban in st.index else None
        nm = str(b["name"]).replace("\u3000", " ")
        items.append((toban, nm, b.get("branch", ""), b.get("grade", "")))
        cs = {}
        if g is not None:
            for c, x in g.groupby("course"):
                cs[int(c)] = dict(n=len(x), w=float(x.w.mean()), t2=float(x.t2.mean()), st=float(x.stv.mean()) if x.stv.notna().any() else None)
        last10 = g.sort_values(["date", "race"]).tail(10) if g is not None else pd.DataFrame(columns=["w", "t3"])
        vbest = None
        if g is not None:
            vg = g.groupby("jcd").agg(p=("w", "mean"), n=("w", "size"))
            vg = vg[vg.n >= 10]
            if len(vg):
                j = vg.p.idxmax()
                vbest = (j, float(vg.loc[j, "p"]), int(vg.loc[j, "n"]))
        txt = _racer_text(b, cs, base, int(st_order[toban]) if toban in st_order.index else None, len(st_order), last10, vbest)
        rows = "".join(
            f'<tr><td>{c}</td><td>{x["n"]}</td><td><b>{_pct(x["w"])}</b> <span class="sub">({_pct(base.get(c, 0))})</span></td>'
            f'<td>{_pct(x["t2"])}</td><td>{_st(x["st"])}</td></tr>'
            for c, x in sorted(cs.items()))
        recent = ""
        if g is not None and len(g):
            for x in g.sort_values(["date", "race"], ascending=False).head(10).itertuples():
                rk = int(x.rank) if str(x.rank).isdigit() else x.rank
                recent += (f'<tr><td>{x.date[4:6]}/{x.date[6:]}</td><td>{E(VENUES.get(x.jcd, x.jcd))} {int(x.race)}R</td>'
                           f'<td>{int(x.course)}</td><td><b>{rk}</b></td><td>{E(x.kimarite or "") if rk == 1 else ""}</td></tr>')
        tr = "".join(f'<a href="/{today}/{x.jcd}/{int(x.race):02d}.html"><span class="rno" style="width:80px">{E(VENUES.get(x.jcd, x.jcd))} {int(x.race)}R</span>'
                     f'<span>{chip(int(x.waku))} {E(str(x.deadline))}締切</span></a>'
                     for x in sorted(today_rows.get(toban, []), key=lambda x: str(x.deadline)))
        body = (f'<p class="sub"><a href="/racer/" style="color:var(--ac)">選手</a></p>'
                f'<h1>{E(nm)} <span class="sub">登録番号{E(str(toban))}</span></h1>'
                f'<p class="sub">{E(str(b.get("grade", "")))}・{E(str(b.get("branch", "")))}支部・{b.get("age", "")}歳・全国勝率 {b.get("nat_win", 0):.2f}</p>'
                f'<div class="card"><p style="margin:0;font-size:14px;line-height:1.7">{E(txt)}</p></div>'
                + (f'<h2>今日のレース</h2><div class="card list">{tr}</div>' if tr else "")
                + (f'<h2>コース別の成績 <span class="sub">直近1年・( )は全選手の平均</span></h2><div class="card" style="overflow-x:auto">'
                   f'<table style="width:100%;border-collapse:collapse;font-size:13.5px;text-align:center">'
                   f'<tr class="sub"><th>コース</th><th>出走</th><th>1着</th><th>2着以内</th><th>平均ST</th></tr>{rows}</table></div>' if rows else "")
                + (f'<h2>最近のレース</h2><div class="card" style="overflow-x:auto"><table style="width:100%;border-collapse:collapse;font-size:13.5px;text-align:center">'
                   f'<tr class="sub"><th>日</th><th>場</th><th>進入</th><th>着</th><th>決まり手</th></tr>{recent}</table></div>' if recent else "")
                + '<p class="sub">BOATRACE公式の競走成績から当サイトで集計した数字です。</p>')
        (d / f"{toban}.html").write_text(page(f"{nm}（{toban}）の成績・コース別データ", body,
                                              f"{nm}選手のコース別の1着率・2着以内・平均スタートと最近のレース。", f"/racer/{toban}.html"))
        urls.append(f"/racer/{toban}.html")
    items.sort(key=lambda x: x[0])
    lis = "".join(f'<a href="/racer/{E(str(t))}" data-q="{E(n + " " + str(t) + " " + str(br))}"><span class="rno" style="width:56px">{E(str(t))}</span>'
                  f'<span>{E(n)} <span class="sub">{E(str(gr))}・{E(str(br))}</span></span></a>' for t, n, br, gr in items)
    body = ('<h1>選手</h1><p class="sub">名前・登録番号・支部で探せます。直近180日に出走した選手のページです。</p>'
            '<label class="sub" for="q">選手を探す</label><input id="q" type="search" placeholder="例：選手名・4桁の番号・支部" '
            'style="width:100%;font-size:16px;padding:10px;border:1px solid var(--bd);border-radius:8px;background:var(--card);color:var(--tx);margin:4px 0 8px">'
            f'<div class="card list" id="rl">{lis}</div>'
            '<script>{const q=document.getElementById("q"),a=[...document.querySelectorAll("#rl a")];'
            'q.addEventListener("input",()=>{const v=q.value.trim();for(const e of a)e.style.display=!v||e.dataset.q.includes(v)?"":"none"})}</script>')
    (d / "index.html").write_text(page("選手一覧", body, "ボートレースの選手を名前・登録番号で探して、コース別の成績を見られます。", "/racer/"))
    return ["/racer/"] + urls


# ---------------- 条件で集計する道具 ----------------

def tool_page(out, page, today):
    """場・期間・風速で絞って、コース別の1着率・2着以内と決まり手を出す道具。集計は data.json、絞り込みは画面の中で"""
    r = load_results(_days_ago(today, 730))
    r = r[r.course.notna()]
    if r.empty:
        return []
    r = r.assign(ym=r.date.str[:6], wb=pd.cut(pd.to_numeric(r.wind, errors="coerce").fillna(0), [-1, 2, 4, 6, 99], labels=[0, 1, 2, 3]).astype(int))
    km = ["逃げ", "差し", "まくり", "まくり差し", "抜き", "恵まれ"]
    rows = []
    for (j, ym, wb, c), g in r.groupby(["jcd", "ym", "wb", "course"]):
        w = g[g.w]
        rows.append([j, ym, int(wb), int(c), len(g), int(g.w.sum()), int(g.t2.sum())] + [int((w.kimarite == k).sum()) for k in km])
    d = out / "tool"
    d.mkdir(parents=True, exist_ok=True)
    (d / "data.json").write_text(json.dumps({"km": km, "rows": rows}, ensure_ascii=False, separators=(",", ":")))
    opts = "".join(f'<option value="{j}">{E(v)}</option>' for j, v in VENUES.items())
    body = ('<h1>条件で集計する</h1><p class="sub">場・期間・風速を選ぶと、BOATRACE公式の競走成績（直近2年）から、コース別の1着率・2着以内と、勝った時の決まり手を出します。</p>'
            '<div class="card" style="display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px">'
            f'<label class="sub">場<select id="j" style="width:100%;font-size:16px;min-height:44px"><option value="">全24場</option>{opts}</select></label>'
            '<label class="sub">期間<select id="p" style="width:100%;font-size:16px;min-height:44px"><option value="3">3か月</option><option value="6">6か月</option>'
            '<option value="12" selected>1年</option><option value="24">2年</option></select></label>'
            '<label class="sub">風速<select id="w" style="width:100%;font-size:16px;min-height:44px"><option value="">すべて</option><option value="0">0〜2m</option>'
            '<option value="1">3〜4m</option><option value="2">5〜6m</option><option value="3">7m以上</option></select></label></div>'
            '<p class="sub" id="n">読み込み中…</p><div class="card" id="out"></div><h2>勝った時の決まり手</h2><div class="card" id="km"></div>'
            '<script>{let D=null;const $=i=>document.getElementById(i);'
            'function ymBack(m){const t=new Date();t.setMonth(t.getMonth()-m);return t.getFullYear()+String(t.getMonth()+1).padStart(2,"0")}'
            'function draw(){if(!D)return;const j=$("j").value,lo=ymBack(+$("p").value),w=$("w").value;const c=[0,1,2,3,4,5].map(()=>[0,0,0]),k=D.km.map(()=>0);let races=0;'
            'for(const r of D.rows){if(j&&r[0]!==j)continue;if(r[1]<lo)continue;if(w!==""&&r[2]!==+w)continue;const i=r[3]-1;if(i<0||i>5)continue;c[i][0]+=r[4];c[i][1]+=r[5];c[i][2]+=r[6];'
            'if(i===0)races+=r[4];for(let x=0;x<k.length;x++)k[x]+=r[7+x]}'
            'const tw=k.reduce((a,b)=>a+b,0)||1;$("n").textContent=races?races.toLocaleString()+"レース":"この条件のレースはありません";'
            '$("out").innerHTML=c.map((x,i)=>{const p=x[0]?x[1]/x[0]:0,q=x[0]?x[2]/x[0]:0;return `<div class="boat" style="padding:5px 0"><b style="width:64px;flex:none;white-space:nowrap">${i+1}コース</b>'
            '<span style="flex:1;font-size:13px">1着 <b>${(p*100).toFixed(1)}%</b> <span class="sub">・2着以内 ${(q*100).toFixed(1)}%</span></span>'
            '<span class="bar" style="width:64px;flex:none"><i style="width:${Math.min(100,p*100/0.7)}%"></i></span></div>`}).join("");'
            '$("km").innerHTML=D.km.map((n,i)=>`<div class="boat" style="padding:4px 0"><span style="width:90px;font-size:13px">${n}</span><span style="flex:1;font-size:13px"><b>${(k[i]/tw*100).toFixed(1)}%</b></span>'
            '<span class="bar" style="width:90px"><i style="width:${k[i]/tw*100}%"></i></span></div>`).join("")}'
            'for(const i of["j","p","w"])$(i).addEventListener("change",draw);'
            'fetch("/tool/data.json").then(r=>r.json()).then(d=>{D=d;draw()}).catch(()=>{$("n").textContent="集計を読み込めませんでした"})}</script>')
    (d / "index.html").write_text(page("条件で集計する（コース別1着率・決まり手）", body,
                                       "場・期間・風速を選んで、ボートレースのコース別の1着率・2着以内・決まり手を集計できる道具。", "/tool/"))
    return ["/tool/"]


# ---------------- 節のまとめ ----------------

def _series_list(prog, r):
    """終わった節(優勝戦の結果がある節)の一覧: [{jcd, title, start, end, days, final_race}]"""
    out = []
    if prog.empty or r.empty:
        return out
    p = prog.drop_duplicates(["date", "jcd"])[["date", "jcd", "title", "day"]].sort_values(["jcd", "date"])
    fin = r[r.rtype.astype(str).str.endswith("優勝戦") & ~r.rtype.astype(str).str.contains("準")]
    fin = fin.drop_duplicates(["date", "jcd", "race"])
    for x in fin.itertuples():
        pj = p[(p.jcd == x.jcd) & (p.date <= x.date)]
        if pj.empty or pj.date.iloc[-1] != x.date:
            continue
        title = pj.title.iloc[-1]
        day = int(pj.day.iloc[-1])
        start = (dt.datetime.strptime(x.date, "%Y%m%d") - dt.timedelta(days=day - 1)).strftime("%Y%m%d")
        out.append(dict(jcd=x.jcd, title=title, start=start, end=x.date, days=day, final_race=int(x.race)))
    return sorted(out, key=lambda s: s["end"], reverse=True)


def _series_body(s, r, vstat, chip):
    j = s["jcd"]
    g = r[(r.jcd == j) & (r.date >= s["start"]) & (r.date <= s["end"])]
    races = g.drop_duplicates(["date", "race"])
    fr = g[(g.date == s["end"]) & (g.race == s["final_race"])].sort_values("rank")
    win = fr[fr.w]
    if win.empty:
        return None, None
    w = win.iloc[0]
    wn = str(w["name"]).replace("\u3000", "")
    in_r = float(g[g.course == 1].w.mean()) if (g.course == 1).any() else None
    pay = races.payout3t.dropna()
    man = int((pay >= 10000).sum())
    top = races.loc[races.payout3t.idxmax()] if len(pay) else None
    wins = g[g.w].groupby("toban").agg(n=("w", "size"), name=("name", "first")).sort_values("n", ascending=False)
    txt = [f"{VENUES[j]}の「{s['title']}」（{s['days']}日間）は、{int(w.waku)}号艇の{wn}が"
           f"{int(w.course)}コースから「{w.kimarite}」で優勝した。"]
    if isinstance(w.combo3t, str) and w.payout3t == w.payout3t:
        txt.append(f"優勝戦の3連単は{w.combo3t}で{int(w.payout3t):,}円。")
    if in_r is not None:
        usual = (vstat or {}).get("course", [[None]])[0][0]
        cmp = "" if not usual else ("とほぼ同じだった。" if abs(in_r - usual) < 0.03 else ("より高かった。" if in_r > usual else "より低かった。"))
        txt.append(f"節の間のインの1着は{_pct(in_r)}" + (f"で、この場のいつも（{_pct(usual)}）{cmp}" if usual else "。"))
    txt.append(f"{len(races)}レースのうち万舟は{man}本" + (f"、いちばんの高配当は{top.date[4:6]}/{top.date[6:]}の{int(top.race)}R {top.combo3t}の{int(top.payout3t):,}円。" if top is not None else "。"))
    if len(wins) and wins.n.iloc[0] >= 3:
        txt.append(f"節の間にいちばん多く勝ったのは{str(wins.name.iloc[0]).replace(chr(12288), '')}の{int(wins.n.iloc[0])}勝。")
    rows = "".join(f'<tr><td>{int(x.rank) if str(x.rank).isdigit() else E(str(x.rank))}</td><td>{chip(int(x.waku))}</td>'
                   f'<td style="text-align:left"><a href="{racer_url(x.toban)}" style="color:var(--ac)">{E(str(x.name).replace(chr(12288), " "))}</a></td>'
                   f'<td>{int(x.course)}</td></tr>' for x in fr.itertuples())
    body = (f'<p class="sub"><a href="/series/" style="color:var(--ac)">節のまとめ</a>・<a href="/venue/{SLUG[j]}" style="color:var(--ac)">{VENUES[j]}</a></p>'
            f'<h1>{E(VENUES[j])} {E(s["title"])} のまとめ</h1><p class="sub">{s["start"][:4]}/{s["start"][4:6]}/{s["start"][6:]}〜{s["end"][4:6]}/{s["end"][6:]}・{s["days"]}日間</p>'
            f'<div class="card"><p style="margin:0;font-size:14px;line-height:1.7">{E("".join(txt))}</p></div>'
            f'<h2>優勝戦の着順</h2><div class="card"><table style="width:100%;border-collapse:collapse;font-size:13.5px;text-align:center">'
            f'<tr class="sub"><th>着</th><th>艇</th><th style="text-align:left">選手</th><th>進入</th></tr>{rows}</table></div>'
            '<p class="sub">BOATRACE公式の競走成績から当サイトで集計した数字です。</p>')
    return body, f"{int(w.waku)}号艇 {wn}"


def series_pages(out, page, chip, today, vstats):
    """直近90日に終わった節のまとめのページと一覧。(URL, 場ごとの一覧 {場: [(URL, 見出し)]}) を返す"""
    since = _days_ago(today, 100)
    r = load_results(since)
    prog = load_programs(since)
    d = out / "series"
    d.mkdir(parents=True, exist_ok=True)
    urls, by_v, items = [], {}, []
    for s in _series_list(prog, r):
        if s["end"] < _days_ago(today, 90):
            continue
        body, winner = _series_body(s, r, vstats.get(s["jcd"]), chip)
        if not body:
            continue
        name = f'{s["jcd"]}-{s["start"]}'
        (d / f"{name}.html").write_text(page(f"{VENUES[s['jcd']]} {s['title']} のまとめ・優勝者", body,
                                             f"ボートレース{VENUES[s['jcd']]}「{s['title']}」の優勝者・優勝戦の結果と節の間の傾向。", f"/series/{name}.html"))
        u = f"/series/{name}.html"
        urls.append(u)
        lab = f'{s["end"][4:6]}/{s["end"][6:]} {VENUES[s["jcd"]]} {s["title"]}'
        items.append((u, lab, winner))
        by_v.setdefault(s["jcd"], []).append((u, lab, winner))
    lis = "".join(f'<a href="{u[:-5]}"><span>{E(lab)}<br><span class="sub">優勝 {E(w)}</span></span></a>' for u, lab, w in items)
    (d / "index.html").write_text(page("節のまとめ（優勝者・優勝戦の結果）",
                                       '<h1>節のまとめ</h1><p class="sub">終わった節の優勝者と優勝戦の結果、節の間のインの強さや高配当をまとめています（直近90日）。</p>'
                                       + (f'<div class="card list">{lis}</div>' if lis else '<div class="card">まだありません</div>'),
                                       "ボートレース全24場の終わった節の優勝者・優勝戦の結果・高配当のまとめ。", "/series/"))
    return ["/series/"] + urls, by_v


# ---------------- 場のモーター一覧 ----------------

def motor_block(jcd, prog_day):
    """その日の番組表に載ったモーター(この節の選手が使うもの)を2連率の高い順に"""
    if prog_day is None or not len(prog_day):
        return ""
    g = prog_day[prog_day.jcd == jcd].drop_duplicates("toban")
    if g.empty or "motor" not in g:
        return ""
    g = g.sort_values("motor_2r", ascending=False)
    rows = "".join(f'<tr><td>{int(x.motor)}</td><td><b>{x.motor_2r:.1f}%</b></td>'
                   f'<td style="text-align:left"><a href="{racer_url(x.toban)}" style="color:var(--ac)">{E(str(x.name).replace(chr(12288), " "))}</a></td></tr>'
                   for x in g.itertuples())
    top = g.iloc[0]
    return (f'<h2>今節のモーター <span class="sub">2連率の高い順</span></h2>'
            f'<div class="card"><p class="sub" style="margin:0 0 6px">いちばん数字がいいのは{int(top.motor)}号機（{top.motor_2r:.1f}%）。'
            f'モーターの2連率は、これまでその機を使った選手の成績なので、乗る選手の力も混ざった目安です。</p>'
            f'<details><summary class="sub">全{len(g)}機を見る</summary><table style="width:100%;border-collapse:collapse;font-size:13.5px;text-align:center">'
            f'<tr class="sub"><th>号機</th><th>2連率</th><th style="text-align:left">今節の選手</th></tr>{rows}</table></details></div>')
