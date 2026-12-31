"""購入係: レースの時間帯だけ常駐して、締切の決まった時刻に買い目を決める(お金は使わない試験運用)
例: python scripts/buyer.py --max-minutes 300

・15秒おきに見回り、締切5分前に「候補」、2分前に「確定」、45秒前にオッズだけ記録する(bet.STAGES)
・結果(30秒おき)とオッズ(2分おき)は、見回りとは別の係が自分の間隔で取りに行く
・決めたら「これから」とそのレースの試験買い目ページだけ作り直してサイトに出す(公開は裏で動かし、見回りは止めない。
  サイト全体は展示反映の5分おきの更新で作り直す)
・買い目は data/bets に書き、こまめにコミットする。展示反映の更新が作る予想を取り込むため、毎回 git pull する
・今日の最後のレースの締切を過ぎたか、max-minutes を過ぎたら終わる
"""
import argparse
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
import time

import threading
import warnings

warnings.filterwarnings("ignore", message="X does not have valid feature names")   # 学習モデルの警告が何十万行も出て、遅れの記録が読めなくなっていた

import bet
import build_site
import entry
import predict
import live_result
import notify
import zure_live
import race_view
from common import DATA, JST, ROOT, now_jst

TICK = 15        # 見回りの間隔(秒)
REBUILD_EVERY = 240   # サイト全体を裏で作り直す間隔(秒)。成績(v1など)を新しく保つ
PUSH_EVERY = 60  # 買い目のコミットをまとめる間隔(秒)
RESULT_EVERY = 30   # 締切を過ぎたレースの結果を見に行く間隔(秒)
ENTRY_EVERY = 15    # 展示が出たかを見に行く間隔(秒)。出ていないレースは ENTRY_RETRY 秒あけて見直す
ENTRY_RETRY = 30
ENTRY_WORKERS = 4   # 展示を同時に見に行くレースの数
ODDS_EVERY = 120    # サイトの「当てる予想」用に、締切前のオッズを取りに行く間隔(秒)


def git(*args, check=False):
    r = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)
    if check and r.returncode:
        print(f"git {args[0]} で失敗:", (r.stdout + r.stderr).strip()[-300:], file=sys.stderr, flush=True)
    return r.returncode == 0


SHARED = ["data/entries", "data/predictions", "data/deadlines"]   # 購入係が展示の見張りで書く(購入係が動いている間は展示反映の係は書かない)
MINE = ["data/bets", "data/live_results_fast", "data/odds_live", "data/odds_live_hist", "data/zure_live"]   # 購入係だけが書くファイル
_sync = {"fail": 0}


def _add_mine():
    git("add", *[d for d in MINE + SHARED if (ROOT / d).exists()], check=True)   # 無いフォルダを混ぜると全部まとめて失敗する


def _merge_shared(ours, theirs, name):
    """ぶつかった時の、展示・予想・締切のファイルの合わせ方。どちらにもある記録は消さない"""
    if name.startswith("data/entries/") or name.startswith("data/deadlines/"):
        return {**theirs, **ours}
    if name.startswith("data/predictions/"):
        out = dict(theirs)
        races = dict(theirs.get("races", {}))
        for k, x in ours.get("races", {}).items():
            t = races.get(k)
            if t is None or (x.get("version") == "final" and t.get("version") != "final"):
                races[k] = x
        out["races"] = races
        return out
    return ours


def _repair():
    """GitHubへの保存が通らなくなった時の立て直し(11/8 12:53〜14:08、保存だけが1時間以上止まった)。
    途中の rebase やぶつかったままのファイルを片付け、mainの最新に合わせてから、購入係のファイルだけ手元の内容で戻す"""
    files, shared = {}, {}
    for d in SHARED:
        for f in (ROOT / d).glob("*.json"):
            r = subprocess.run(["git", "diff", "--quiet", "origin/main", "--", str(f.relative_to(ROOT))], cwd=ROOT)
            if r.returncode:
                try:
                    shared[f] = json.loads(f.read_bytes())
                except (OSError, ValueError):
                    pass
    for d in MINE:
        for f in (ROOT / d).glob("*.json"):
            r = subprocess.run(["git", "diff", "--quiet", "origin/main", "--", str(f.relative_to(ROOT))], cwd=ROOT)
            if r.returncode:   # mainと中身が違う(まだ送れていない)ものだけ取っておく
                try:
                    files[f] = f.read_bytes()
                except OSError:
                    pass
    git("rebase", "--abort")
    git("merge", "--abort")
    if not git("reset", "-q", "--hard", "origin/main", check=True):
        return False
    for f, b in files.items():
        try:
            json.loads(b)   # ぶつかった印の入った壊れたファイルは戻さない
        except ValueError:
            print("壊れたファイルは戻しません:", f.relative_to(ROOT), file=sys.stderr, flush=True)
            continue
        f.write_bytes(b)
    for f, ours in shared.items():   # 展示・予想は、mainの内容と手元の内容を合わせる
        try:
            theirs = json.loads(f.read_bytes()) if f.exists() else {}
        except ValueError:
            theirs = {}
        rel = str(f.relative_to(ROOT))
        f.write_text(json.dumps(_merge_shared(ours, theirs, rel), ensure_ascii=False,
                                indent=0 if rel.startswith("data/predictions/") else None))
    print(f"GitHubへの保存を立て直しました(購入係のファイル{len(files)}件、展示・予想{len(shared)}件を合わせた)", file=sys.stderr, flush=True)
    return True


def sync(commit_msg=None):
    """自分の買い目をコミットして、展示反映の更新が作った予想などを取り込む。
    失敗したら理由をログに出し、3回続いたら立て直す(失敗を黙って続けると、記録が丸ごと送れなくなる)"""
    if commit_msg:
        _add_mine()
        git("commit", "-q", "-m", commit_msg)
    ok = True
    if not git("pull", "-q", "--rebase", "--autostash", check=True):
        git("rebase", "--abort")
        ok = False
        if git("fetch", "-q", "origin", "main", check=True) and _repair():   # 展示・予想が予想更新とぶつかった時は、待たずに合わせる
            _add_mine()
            git("commit", "-q", "-m", commit_msg or "購入係 合わせ直し")
            ok = git("push", "-q", check=True)
    if subprocess.run(["git", "diff", "--name-only", "--diff-filter=U"], cwd=ROOT, capture_output=True, text=True).stdout.strip():
        print("ぶつかったままのファイルがあります", file=sys.stderr, flush=True)   # 取り込み時の自動退避が戻せなかった
        ok = False
    if ok and subprocess.run(["git", "rev-list", "--count", "origin/main..HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip() not in ("", "0"):
        for _ in range(3):
            if git("push", "-q", check=True):
                break
            git("pull", "-q", "--rebase", "--autostash")
        else:
            ok = False
    _sync["fail"] = 0 if ok else _sync["fail"] + 1
    if _sync["fail"] >= 3:
        print(f"GitHubへの保存が{_sync['fail']}回続けて失敗。立て直します", file=sys.stderr, flush=True)
        git("fetch", "-q", "origin", "main", check=True)
        if _repair():
            _add_mine()
            git("commit", "-q", "-m", commit_msg or "購入係 立て直し")
            if git("push", "-q", check=True):
                _sync["fail"] = 0
    return ok


_deploy = {"proc": None, "again": False}


_site = {"ready": False}   # サイト全体を一度作り終えたか。作り終えるまでは出さない(一部のページだけのサイトを出すと、他のページが消える)


def deploy():
    """サイトを出す。時間がかかるので裏で動かし、見回りは止めない。出している最中に呼ばれたら、終わってからもう一度出す"""
    project = os.environ.get("CF_PROJECT")
    if not project or not _site["ready"]:
        return
    p = _deploy["proc"]
    if p is not None and p.poll() is None:
        _deploy["again"] = True
        return
    log = ROOT / "deploy.log"
    if p is not None and p.returncode:
        print("サイトの公開に失敗:", log.read_text()[-500:] if log.exists() else "", file=sys.stderr)
    _deploy["again"] = False
    with open(log, "w") as f:   # 出力はファイルへ(パイプだと溜まって止まることがある)
        _deploy["proc"] = subprocess.Popen(["wrangler", "pages", "deploy", "site", f"--project-name={project}", "--branch=main"],
                                           cwd=ROOT, stdout=f, stderr=subprocess.STDOUT)


def deploy_pending():
    p = _deploy["proc"]
    if _deploy["again"] and (p is None or p.poll() is not None):
        deploy()


_rebuild = {"proc": None, "at": 0.0, "during": []}


def rebuild():
    """サイト全体を裏で site_new に作り、出来たら site と差し替える(見回りは止めない)。差し替えたらTrue"""
    p = _rebuild["proc"]
    if p is not None and p.poll() is None:
        return False
    swapped = False
    if p is not None:
        _rebuild["done_during"] = list(_rebuild["during"])
        new, cur, old = ROOT / "site_new", ROOT / "site", ROOT / "site_old"
        if p.returncode == 0 and new.exists():
            shutil.rmtree(old, ignore_errors=True)
            if cur.exists():
                cur.rename(old)
            new.rename(cur)
            shutil.rmtree(old, ignore_errors=True)
            swapped = True
            _site["ready"] = True
        else:
            print("サイト全体の作り直しに失敗", file=sys.stderr)
        _rebuild["proc"] = None
    if time.time() - _rebuild["at"] >= REBUILD_EVERY:
        _rebuild["at"] = time.time()
        _rebuild["during"] = []   # 作っている間に展示が出たレース(差し替えた後に作り直す)
        _rebuild["proc"] = subprocess.Popen([sys.executable, str(ROOT / "scripts" / "build_site.py")], cwd=ROOT,
                                            env={**os.environ, "SITE_OUT": str(ROOT / "site_new")},
                                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return swapped


_res = {"new": [], "lock": threading.Lock(), "on": False}


def _loop(every, fn, name):
    """見回りとは別に、every秒おきに fn を回し続ける(見回りが重くても結果やオッズの取り込みが遅れないように)"""
    def run():
        while True:
            t0 = time.time()
            try:
                fn(now_jst())
            except Exception as e:
                print(f"{name}で失敗:", repr(e), file=sys.stderr)
            time.sleep(max(1.0, every - (time.time() - t0)))
    threading.Thread(target=run, daemon=True).start()


def _results_once(now):
    p = DATA / "predictions" / f"{now:%Y%m%d}.json"
    if not p.exists():
        return
    races = {k: x.get("deadline") for k, x in json.loads(p.read_text())["races"].items()}
    t0 = time.time()
    new = live_result.run_fast(f"{now:%Y%m%d}", races, now)
    if new:
        print(f"{now:%H:%M:%S} 結果 {' '.join(new)}({time.time() - t0:.0f}秒)", flush=True)
        with _res["lock"]:
            _res["new"] += new


def results_bg(now):
    """締切を過ぎたレースの結果は裏の係が30秒おきに取りに行く。取れたレースを返す"""
    if not _res["on"]:
        _res["on"] = True
        _loop(RESULT_EVERY, _results_once, "結果の取り込み")
    with _res["lock"]:
        got, _res["new"] = _res["new"], []
    return got


def _odds_once(now):
    p = DATA / "predictions" / f"{now:%Y%m%d}.json"
    if p.exists():
        race_view.fetch_live(f"{now:%Y%m%d}", json.loads(p.read_text())["races"], now)


_odds = {"on": False}


def odds_bg(now):
    """サイトの予想用に、展示が出たレースのオッズを裏の係が2分おきに取りに行く"""
    if not _odds["on"]:
        _odds["on"] = True
        _loop(ODDS_EVERY, _odds_once, "オッズの取り込み")


_ent = {"q": [], "deadlines": {}, "lock": threading.Lock(), "on": False, "next": {}, "prog": (None, None)}


def _entry_prog(date):
    d, prog = _ent["prog"]
    if d != date:
        pp = DATA / "programs" / f"{date[:4]}.parquet"
        prog = None
        if pp.exists():
            import pandas as pd
            x = pd.read_parquet(pp, columns=["date", "jcd", "race", "deadline"])
            prog = x[x.date == date].drop_duplicates(["jcd", "race"])
        _ent["prog"] = (date, prog)
    return prog


def _entry_once(now):
    """締切30分前〜2分前のレースの直前情報を見に行き、展示の進入が出たものを渡す(書き込みは見回りの側でやる)"""
    date = f"{now:%Y%m%d}"
    prog0 = _entry_prog(date)
    if prog0 is None or prog0.empty:
        return
    from common import apply_deadlines
    prog = apply_deadlines(prog0, date)
    ep = DATA / "entries" / f"{date}.json"
    try:
        entries = json.loads(ep.read_text()) if ep.exists() else {}
    except ValueError:
        return
    with _ent["lock"]:
        queued = {k for k, _ in _ent["q"]}
    todo = [(key, jcd, race) for key, jcd, race, _ in sorted(entry.due(prog, entries, date, now), key=lambda x: x[3])
            if key not in queued and _ent["next"].get(key, 0) <= time.time()]
    if not todo:
        return

    def one(x):   # 1レースずつ順に見ると、対象が20〜30レースある時に1周1分以上かかり、展示に気づくのが遅れた
        key, jcd, race = x
        t0 = time.time()
        rec, ds = entry.fetch_one(date, jcd, race)
        with _ent["lock"]:
            if ds:
                _ent["deadlines"][jcd] = ds
            if rec:
                _ent["q"].append((key, rec))
        if rec:
            print(f"{now_jst():%H:%M:%S} 展示 {key}({time.time() - t0:.0f}秒)", flush=True)
        else:
            _ent["next"][key] = time.time() + ENTRY_RETRY
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(ENTRY_WORKERS) as ex:   # 同時に見るのは数レースまで(公式サイトに負担をかけない)
        list(ex.map(one, todo))


def entries_bg(now):
    """展示の見張りは裏の係が15秒おきにやる。取れた展示を返す [(レース, 記録)]"""
    if not _ent["on"]:
        _ent["on"] = True
        _loop(ENTRY_EVERY, _entry_once, "展示の見張り")
    with _ent["lock"]:
        got, _ent["q"] = _ent["q"], []
        ds, _ent["deadlines"] = _ent["deadlines"], {}
    return got, ds


_model = {"date": None, "m": None}


def apply_entries(now, got, ds):
    """取れた展示を保存し、そのレースだけ予想を作り直して、ページを作る。作ったレースを返す"""
    date = f"{now:%Y%m%d}"
    keys = []
    if got:
        ep = DATA / "entries" / f"{date}.json"
        ep.parent.mkdir(parents=True, exist_ok=True)
        entries = json.loads(ep.read_text()) if ep.exists() else {}
        for key, rec in got:
            if key not in entries:
                entries[key] = rec
                keys.append(key)
        tmp = ep.with_suffix(".tmp")
        tmp.write_text(json.dumps(entries))
        tmp.replace(ep)
    if ds:
        try:
            prog0 = _entry_prog(date)
            if prog0 is not None:
                entry.fix_deadlines(date, prog0, ds)
        except Exception as e:
            print("締切の変更の反映で失敗:", repr(e), file=sys.stderr)
    if not keys:
        return []
    t0 = time.time()
    if _model["date"] != date:
        _model.update(date=date, m=predict.Model(predict.load_results(date), date))
    predict.run(date, only=set(keys), model=_model["m"])
    build_site.quick_race_pages(now, keys)
    _rebuild["during"] += keys
    print(f"{now_jst():%H:%M:%S} 予想とページ {' '.join(keys)}({time.time() - t0:.0f}秒)", flush=True)
    return keys


_bd = {"th": None, "again": False, "done": False}


def bets_data_bg(now):
    """今日の集計(部屋の成績・採用したレースの一覧)を裏で作り直す(10〜20秒かかるので見回りは止めない)。出来たら次の見回りで出す"""
    th = _bd["th"]
    if th is not None and th.is_alive():
        _bd["again"] = True
        return
    _bd["again"] = False

    def work():
        build_site.quick_bets_data(now)
        _bd["done"] = True
    _bd["th"] = threading.Thread(target=work, daemon=True)
    _bd["th"].start()


def stage_soon(now, within=45):
    """within秒以内に、どこかのレースの判断の時刻(締切5分前・2分前・45秒前)が来るか。来るならGitHubとのやり取りを後回しにする"""
    p = DATA / "predictions" / f"{now:%Y%m%d}.json"
    if not p.exists():
        return False
    for x in json.loads(p.read_text())["races"].values():
        if not x.get("deadline"):
            continue
        t = dt.datetime.strptime(f"{now:%Y%m%d}" + x["deadline"], "%Y%m%d%H:%M").replace(tzinfo=JST)
        for _, m in bet.STAGES:
            left = (t - dt.timedelta(minutes=m) - now).total_seconds()
            if -20 <= left <= within:
                return True
    return False


def code_version():
    """scripts の中身の版(git のツリー)。変わったら購入係を起動し直す"""
    r = subprocess.run(["git", "rev-parse", "HEAD:scripts"], cwd=ROOT, capture_output=True, text=True)
    return r.stdout.strip()


def last_deadline(now):
    p = DATA / "predictions" / f"{now:%Y%m%d}.json"
    if not p.exists():
        return None
    ds = [x["deadline"] for x in json.loads(p.read_text())["races"].values() if x.get("deadline")]
    return dt.datetime.strptime(f"{now:%Y%m%d}" + max(ds), "%Y%m%d%H:%M").replace(tzinfo=JST) if ds else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-minutes", type=float, default=300)
    a = ap.parse_args()
    end = time.time() + a.max_minutes * 60
    sync()
    ld = last_deadline(now_jst())
    if ld is not None and now_jst() > ld + dt.timedelta(minutes=10):
        print("今日の最後のレースの締切を過ぎているので何もしません")
        return
    ver = code_version()
    # サイト全体は最初から裏で作る(作り終えるまで見回りを止めない。以前は起動のたびに10〜20分オッズを取れなかった)。
    # 作り終えるまでは出さない(deploy が待つ)
    try:   # 前に作り終えたサイトが残っていれば(同じ機械で起動し直した時、または前の回から受け取った時)、それを土台にすぐ出す。
        # 作り直しに15分ほどかかり、その間何も出せなかった。3時間より古いもの(前の日など)は出さずに作り終えるのを待つ
        t_all = json.loads((build_site.OUT / "stamp.json").read_text()).get("all", 0)
        _site["ready"] = time.time() - t_all < 3 * 3600
    except (OSError, ValueError):
        _site["ready"] = False
    print(f"前に作り終えたサイト: {'使う' if _site['ready'] else '使わない(作り終えるまで公開を待つ)'}", flush=True)
    _rebuild["at"] = 0.0
    rebuild()
    build_site.OUT.mkdir(parents=True, exist_ok=True)   # 作り終える前に書くページの置き場(作り終えたら差し替わる)
    pending, last_push = [], time.time()
    while time.time() < end:
        t_tick = time.time()
        now = now_jst()
        ld = last_deadline(now)
        if ld is not None and now > ld + dt.timedelta(minutes=10):   # 最後のレースの結果まで取ってから終わる
            print("今日の最後のレースの締切を過ぎたので終わります")
            break
        try:
            done = bet.decide_due(now)
            try:   # 手で買う人向けの通知(決裁者Cのやり方・NTFY_TOPICがある時だけ)
                notify.after_decide(now, done)
            except Exception as e:
                print("通知で失敗:", repr(e), file=sys.stderr)
            try:   # 別会社ズレ屋: 45秒前に決まったレースの買い目をその場で決めて残す(裏で動く)
                zure_live.on_decide(now, done)
            except Exception as e:
                print("ズレ屋で失敗:", repr(e), file=sys.stderr)
        except Exception as e:   # 1回の見回りで失敗しても常駐は続ける
            print("見回りで失敗:", repr(e), file=sys.stderr)
            done = []
        odds_bg(now)
        try:   # 展示が出たら、そのレースの予想とページをすぐ作って出す(以前は5分おきの別の係+サイト全体の作り直しで10分近くかかった)
            eg, eds = entries_bg(now)
            ek = apply_entries(now, eg, eds)
            if ek:
                pending += [f"展示 {k}" for k in ek]
                build_site.quick_upcoming(now)
                deploy()
        except Exception as e:
            print("展示の反映で失敗:", repr(e), file=sys.stderr)
        got = results_bg(now)
        if got:   # 結果が取れたら、そのレースの買い目ページをすぐ作り直し、サイト全体の作り直しも早める
            pending += [f"結果 {k}" for k in got]
            build_site.quick_upcoming(now)   # 結果が出たレースを「これから」から外す
            build_site.quick_bet_pages(now, got)
            build_site.quick_lists(now, sorted({k.split("-")[0] for k in got}))   # 場のレース一覧・トップに結果の印をすぐ出す
            bets_data_bg(now)   # 部屋の成績・採用したレースの一覧にもすぐ出す
            deploy()
            _rebuild["at"] = 0.0   # 結果ページなどサイト全体の作り直しも早める
        if rebuild():   # 裏で作り直したサイト全体に差し替えた(成績が新しくなる)
            if _rebuild.get("done_during"):   # 作っている間に展示が出たレースは、作り直したページで上書きする
                build_site.quick_race_pages(now, sorted(set(_rebuild["done_during"])))
            build_site.quick_upcoming(now)
            bets_data_bg(now)   # 作り始めた後に出た結果も入れ直す
            deploy()
        if done:
            pending += done
            build_site.quick_upcoming(now)
            build_site.quick_bet_pages(now, sorted({x.split(":")[0] for x in done}))
            deploy()
        if _bd["done"]:
            _bd["done"] = False
            deploy()
        if _bd["again"] and not (_bd["th"] and _bd["th"].is_alive()):
            bets_data_bg(now)
        deploy_pending()
        if time.time() - t_tick > 30:
            print(f"{now:%H:%M:%S} 見回りに{time.time() - t_tick:.0f}秒かかった", flush=True)
        late = time.time() - last_push
        if late >= PUSH_EVERY and (late >= 240 or not stage_soon(now_jst())):   # 判断の時刻の直前はやり取りしない(長引くと判断を逃す。三国12R 10/26)
            t_sync = time.time()
            sync(f"購入係 {now:%H:%M} {len(pending)}件" if pending else None)
            if time.time() - t_sync > 20:
                print(f"{now:%H:%M:%S} GitHubとのやり取りに{time.time() - t_sync:.0f}秒かかった", flush=True)
            pending, last_push = [], time.time()
            if code_version() != ver:   # 新しいコードが来たら、残り時間で自分を起動し直す(決めた段階は記録に残っているので続きから)
                left = (end - time.time()) / 60
                print(f"新しいコードが来たので起動し直します(残り{left:.0f}分)", flush=True)
                os.execv(sys.executable, [sys.executable, __file__, "--max-minutes", f"{left:.1f}"])
        time.sleep(max(1, TICK - (time.time() % TICK)))
    if pending:
        sync(f"購入係 {now_jst():%H:%M} {len(pending)}件")


if __name__ == "__main__":
    main()
