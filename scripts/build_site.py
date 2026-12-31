"""予想データからサイト(静的HTML)を作る。出力先は site/

構成
・トップ / 日付ページ : 24場のマス目。展開予想が出た場は色付き「展開予想！」
・場ページ           : 1R〜12Rの一覧。展開予想が出たレースを強調
・レースページ       : 出走表 ／ スタートスリット ／ 1マーク の3タブ(それぞれ別ページ)
広告は ads/ フォルダのタグを決まった位置に差し込む(図の上や途中には置かない)
"""
import copy
import datetime as dt
import functools
import html
import inspect
import json
import time
import os
import pathlib
import shutil

import pandas as pd

import bet as bet_mod
import flex
import org_tree
import race_view
import story
import hub
import yoso
import shadow_staff
import live_result
import share
import articles
from common import DATA, JST, ROOT, apply_deadlines, now_jst
from draw import slit_svg, turn_svg
from parse import VENUES

CFG = json.loads((ROOT / "site_config.json").read_text())
for _key, _file in (("ad_head", "head.html"), ("ad_slot", "slot.html"), ("ads_txt", "ads.txt")):
    _p = ROOT / "ads" / _file
    if _p.exists() and _p.read_text().strip():
        CFG[_key] = _p.read_text().strip()

OUT = pathlib.Path(os.environ.get("SITE_OUT") or ROOT / "site")   # 購入係は裏で別の場所に作ってから差し替える
BC = ["#FFFFFF", "#222222", "#D9453F", "#3A7FD5", "#E8A83A", "#4E9A3E"]
TC = ["#222", "#fff", "#fff", "#fff", "#222", "#fff"]
WD = "月火水木金土日"
PTS = {"01": 10, "02": 8, "03": 6, "04": 4, "05": 2, "06": 1}
DAYS_BACK = 0

CSS = """
:root{--shadow:0 1px 2px rgba(16,24,40,.05);--herobd:transparent;--bg:#f4f5f7;--card:#fff;--tx:#1f2328;--sub:#6b7079;--bd:#e3e5e9;--navy:#1B2A4A;--ac:#185FA5;--hot:#E8742E;--red:#A32D2D;--green:#0F6E56;--off:#eceef1;--gain:#2A6FDB;--loss:#C7443A;--mark:#FFF1C9}
@media (prefers-color-scheme:dark){:root:not([data-theme=light]){--bg:#0f1114;--card:#191c21;--tx:#eceef1;--sub:#a1a7b0;--bd:#2a2f37;--ac:#8EC0F2;--off:#22262d;--gain:#5B95EC;--loss:#E8705F;--mark:#4A3D14;--navy:#151f33;--shadow:none;--herobd:#2c3d63;--red:#EE7B7B;--green:#2FA57F}}
:root[data-theme=dark]{--bg:#0f1114;--card:#191c21;--tx:#eceef1;--sub:#a1a7b0;--bd:#2a2f37;--ac:#8EC0F2;--off:#22262d;--gain:#5B95EC;--loss:#E8705F;--mark:#4A3D14;--navy:#151f33;--shadow:none;--herobd:#2c3d63;--red:#EE7B7B;--green:#2FA57F}
*{box-sizing:border-box}html{color-scheme:light dark}:root[data-theme=light]{color-scheme:light}:root[data-theme=dark]{color-scheme:dark}
body{margin:0;background:var(--bg);color:var(--tx);font-family:-apple-system,BlinkMacSystemFont,'Hiragino Sans','Hiragino Kaku Gothic ProN','Yu Gothic',Meiryo,sans-serif;line-height:1.5;
-webkit-text-size-adjust:100%}
a{color:inherit;text-decoration:none}
header{position:sticky;top:0;z-index:20;display:flex;align-items:center;justify-content:space-between;background:var(--navy);color:#fff;padding:0 16px;height:48px;font-weight:700;font-size:16px}
.thm{background:rgba(255,255,255,.12);color:#fff;border:0;border-radius:16px;padding:5px 12px;font:inherit;font-size:12px;font-weight:700;letter-spacing:.02em;cursor:pointer}
main{max-width:760px;margin:0 auto;padding:6px 12px}body{padding-bottom:calc(64px + env(safe-area-inset-bottom))}
.tabbar{position:fixed;left:0;right:0;bottom:0;z-index:30;display:flex;justify-content:center;background:var(--card);border-top:1px solid var(--bd);padding-bottom:env(safe-area-inset-bottom)}
.tabbar a{flex:1;max-width:150px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:2px;min-height:56px;font-size:11px;font-weight:700;color:var(--sub)}
.tabbar a.on{color:var(--hot)}.tabbar svg{width:22px;height:22px;fill:none;stroke:currentColor;stroke-width:2;stroke-linecap:round;stroke-linejoin:round}h1{font-size:18px;font-weight:700;line-height:1.35;margin:8px 0 4px}
h2{font-size:15px;font-weight:700;margin:14px 0 6px}
.sub{color:var(--sub);font-size:13px}.card{background:var(--card);border:1px solid var(--bd);border-radius:10px;padding:9px 12px;margin:8px 0;box-shadow:var(--shadow)}
.pc,.dl,.tot-num,.pc-roi,.rno,.nums,.org-stat,.res .sub{font-variant-numeric:tabular-nums}
.dnav{display:flex;justify-content:space-between;align-items:center;margin:8px 0}.dnav a,.dnav span.x{background:var(--card);border:1px solid var(--bd);border-radius:20px;padding:4px 14px;font-size:14px}
.dnav span.x{opacity:.35}
.grid{display:grid;grid-template-columns:repeat(4,1fr);border:1px solid var(--bd);border-radius:6px;overflow:hidden;background:var(--bd);gap:1px}
.tile{position:relative;background:var(--card);min-height:92px;padding:6px 4px;text-align:center;display:flex;flex-direction:column;justify-content:center}
.headb{position:absolute;top:-8px;right:-6px;width:22px;height:22px;border-radius:50%;display:flex;align-items:center;justify-content:center;font-weight:700;font-size:12px;border:2px solid var(--card);box-shadow:0 1px 3px rgba(0,0,0,.3)}
.tile b{font-size:16px}.tile .d{font-size:12px;color:var(--sub)}.tile .st{font-size:12px;font-weight:700;color:var(--sub)}
.tile.none{background:var(--off);color:var(--sub);opacity:.55}.tile.none b{font-weight:500}
.tile.hot{background:var(--hot);color:#fff}.tile.hot .d,.tile.hot .st{color:#fff}
.tile.done{opacity:.6}.tag{display:inline-block;font-size:11px;padding:1px 6px;border-radius:4px;margin:1px;color:#fff;background:#6b7a90}
.hotb{display:inline-block;background:#fff;color:var(--hot);font-size:11px;font-weight:700;border-radius:10px;padding:0 8px;margin-top:2px}
.list a{display:flex;gap:10px;align-items:center;padding:7px 4px;border-bottom:1px solid var(--bd)}.list a:last-child{border:0}
.rno{width:46px;font-weight:700;font-size:16px}.rst{margin-left:auto;font-size:12px;font-weight:700;border-radius:12px;padding:2px 10px;white-space:nowrap}
.s-hot{background:var(--hot);color:#fff}.s-wait{background:var(--off);color:var(--sub)}.s-done{color:var(--sub)}
.tabs{display:flex;border-bottom:2px solid var(--bd);margin:8px -14px;padding:0 14px;position:sticky;top:48px;z-index:10;background:var(--bg)}.tabs a{flex:1 1 auto;min-width:0;text-align:center;padding:8px 0;font-size:12.5px;font-weight:700;color:var(--sub);white-space:nowrap}
.tabs a.on{color:var(--tx);border-bottom:3px solid var(--hot);margin-bottom:-2px}.tabs a .lk{font-size:10px;font-weight:500;white-space:normal;display:block;line-height:1.3}
.viewrow{display:flex;gap:6px;margin:10px 0}.viewbtn{flex:1;text-align:center;padding:9px 0;border:1px solid var(--bd);background:var(--card);border-radius:10px;font-size:13px;font-weight:700;color:var(--sub);cursor:pointer}
.viewbtn.on{background:var(--hot);color:#fff;border-color:var(--hot)}
.total-card{padding:16px 16px 10px}.tot-num{font-size:30px;font-weight:800;margin:2px 0}.tot-chart{margin-top:6px}
.plan-grid{display:grid;grid-template-columns:1fr;gap:10px;margin:10px 0}
.plan-card{display:block;background:var(--card);border:1px solid var(--bd);border-radius:10px;padding:12px 14px;text-decoration:none;color:var(--tx)}
.pc-head{display:flex;justify-content:space-between;align-items:baseline}.pc-head b{font-size:14.5px}
.pc-roi{font-size:18px;font-weight:800}.pc-chart{margin:6px 0 2px}.pc-foot{display:flex;justify-content:space-between}
.pc-split{margin-top:8px;border-top:1px solid var(--bd);padding-top:4px}.pc-srow{display:grid;grid-template-columns:1fr auto 3.2em;gap:8px;font-size:13px;padding:2px 0;align-items:baseline}.pc-srow b{text-align:right}
.back-lk{display:inline-block;margin:6px 0 2px;color:var(--ac);font-size:13px}
.room-head{display:flex;gap:14px;align-items:center;margin:8px 0 12px}
.org-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:8px}
.org-tile{display:flex;gap:10px;align-items:center;background:var(--card);border:1px solid var(--bd);border-radius:12px;padding:10px 12px;margin:0}
.org-tile>div{min-width:0}.org-tile b{display:block;font-size:14.5px}.org-tile .sub{display:block;font-size:12px;line-height:1.45}
.org-stat{display:block;font-size:12.5px;margin-top:2px}.org-stat b,.org-stat .sub{display:inline!important;font-size:inherit!important}
.lvn{display:inline-block;color:var(--sub);font-weight:700;margin-right:4px}
.org-grid2{display:grid;grid-template-columns:1fr 1fr;gap:6px}.org-grid2 .org-mini .sub{font-size:11px}
.org-fold>summary{list-style:none;cursor:pointer;position:relative}.org-fold>summary::-webkit-details-marker{display:none}
.fold-n{position:absolute;right:10px;top:6px;font-size:11px}.org-fold[open] .fold-n{opacity:.4}
.tree .org-mini{padding:5px 8px}.tree li{padding-top:6px}.org-boss{border:2px solid #7A5AE0;margin-top:6px}
.lv{font-weight:800;font-size:14px;margin:4px 0}.lv .sub{font-weight:500;font-size:12px}
.tree,.tree ul{list-style:none;margin:0;padding:0 0 0 16px;position:relative}.tree{margin-left:22px}
.tree li{position:relative;padding:8px 0 0 16px}
.tree li::before{content:'';position:absolute;left:0;top:0;bottom:0;border-left:2px solid var(--bd)}
.tree li:last-child::before{bottom:auto;height:34px}
.tree li::after{content:'';position:absolute;left:0;top:34px;width:14px;border-top:2px solid var(--bd)}
.tree>li>.lv{margin-top:6px}
.org-mini{display:flex;gap:8px;align-items:center;background:var(--card);border:1px solid var(--bd);border-radius:10px;padding:6px 10px}
.org-mini>div{min-width:0}.org-mini b{display:block;font-size:13px}.org-mini .sub{display:block;font-size:11.5px;line-height:1.4}.org-mini .org-stat{font-size:12px;margin:0}
.boat{display:flex;gap:10px;padding:7px 0;border-bottom:1px solid var(--bd)}.boat:last-child{border:0}
.chip{width:30px;height:30px;border-radius:5px;display:flex;align-items:center;justify-content:center;font-weight:700;flex:none;border:1px solid var(--bd)}
.face{width:32px;height:44px;object-fit:cover;border-radius:4px;flex:none;background:var(--off)}
.trifecta{background:linear-gradient(135deg,var(--hot),#B8511E);color:#fff;text-align:center;padding:16px 12px}
.trifecta .sub{color:rgba(255,255,255,.85)}
.tri-main{display:flex;align-items:center;justify-content:center;gap:6px;font-size:26px;font-weight:800;margin-bottom:8px}
.tri-chip{background:#fff;color:var(--hot);border-radius:8px;padding:2px 10px;min-width:36px}
.tri-ar{font-size:18px;opacity:.8}
.tri-pct{font-size:15px;font-weight:700;margin-left:8px;background:rgba(0,0,0,.2);border-radius:12px;padding:2px 10px}
.tri-subrow{font-size:13px;opacity:.9;margin-top:2px}
.nums{display:grid;grid-template-columns:repeat(3,1fr);gap:2px 8px;font-size:13px;margin-top:4px}.nums span{color:var(--sub);font-size:11px;display:block}
.lab{display:inline-block;font-size:12px;padding:2px 8px;border-radius:6px;color:#fff;margin:2px 4px 2px 0}
.lock{text-align:center;padding:36px 12px}.rnav{display:flex;justify-content:space-between;margin:14px 0}.rnav a{color:var(--ac)}
.ad{margin:16px 0;text-align:center;overflow:hidden}
.sum{padding:10px 12px}.rank{display:inline-flex;align-items:center;justify-content:center;width:34px;height:34px;border-radius:8px;font-weight:800;font-size:19px;color:#fff;margin-right:8px;flex:none}
.rank-S{background:#C0392B}.rank-A{background:#E8742E}.rank-B{background:#6b7a90}.rank-C{background:#444441}
.sumhead{display:flex;align-items:center}.sumhead b{font-size:17px}.big5{display:flex;flex-wrap:wrap;gap:6px;margin:8px 0 2px}
.big5 span{background:var(--off);border:1px solid var(--bd);border-radius:8px;padding:4px 9px;font-weight:700;font-size:15px}
.big5 small{font-weight:500;color:var(--sub);font-size:11px;margin-left:3px}
.brow>summary{list-style:none;cursor:pointer;display:flex;gap:8px;align-items:center;padding:8px 0;border-bottom:1px solid var(--bd)}
.brow>summary::-webkit-details-marker{display:none}.brow[open]>summary{border-bottom:0}
.brow .nm{flex:1;min-width:0;font-weight:700;font-size:14px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.bar{width:72px;height:8px;border-radius:4px;background:var(--off);flex:none;position:relative}.bar i{display:block;height:100%;background:var(--hot);border-radius:4px}.bar u{position:absolute;top:-3px;bottom:-3px;width:2px;background:var(--tx);opacity:.55}.pc small{display:block;font-weight:500;font-size:10px;color:var(--sub);white-space:nowrap}.hero{background:var(--navy);color:#fff;border:1px solid var(--herobd);border-radius:12px;padding:11px 12px 9px;margin:8px 0}.hero .hl{font-size:21px;font-weight:700;line-height:1.3}.hero .hs{font-size:13px;opacity:.85;margin-top:4px}.stack{display:flex;height:30px;border-radius:8px;overflow:hidden;margin:12px 0 4px;background:#fff2}.stack span{display:flex;align-items:center;justify-content:center;font-weight:800;font-size:13px;min-width:0;overflow:hidden}.hero .cap{font-size:11px;opacity:.7}.res{display:flex;gap:8px;align-items:center;padding:6px 2px;border-bottom:1px solid var(--bd)}.res:last-child{border:0}.res .t{flex:1;min-width:0}.res .t b{font-size:14px}.ok{background:var(--green);color:#fff;border-radius:6px;padding:2px 7px;font-size:12px;font-weight:700;white-space:nowrap}.ng{color:var(--sub);font-size:12px;white-space:nowrap}
.pc{width:38px;text-align:right;font-weight:800;font-size:14px;flex:none}.bdet{padding:0 0 8px 38px;border-bottom:1px solid var(--bd);font-size:12.5px}
.rl{display:inline-block;font-size:10.5px;padding:0 5px;border-radius:5px;color:#fff;margin-left:3px;vertical-align:1px}
.btnrow{display:flex;gap:8px;margin:10px 0}.btnrow a{flex:1;text-align:center;padding:9px 0;border-radius:12px;box-shadow:var(--shadow);background:var(--card);border:1px solid var(--bd);font-weight:700;font-size:13.5px}
.nx{display:flex;gap:10px;align-items:center;padding:7px 2px;border-bottom:1px solid var(--bd)}.nx:last-child{border:0}
.nx .rank{width:30px;height:30px;font-size:16px;margin:0}.nx .rank-w{background:var(--off);color:var(--sub);font-size:11px}
.nx .t{flex:1;min-width:0}.nx .t b{font-size:15px}.nx .t .sub{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.nx .dl{font-weight:800;font-size:15px;text-align:right}.nx .dl small{display:block;font-weight:500;font-size:11px;color:var(--sub)}
.help>summary{cursor:pointer;color:var(--sub);font-size:12.5px;margin:6px 0}.help p{font-size:12.5px;color:var(--sub);margin:4px 0}
.ogrid{display:grid;grid-template-columns:repeat(6,1fr);gap:4px}.ocol{min-width:0}
.ohead{text-align:center;font-weight:700;border-radius:4px;padding:2px 0;font-size:14px;border:1px solid var(--bd)}
.orow{display:flex;align-items:center;gap:3px;padding:3px 0;border-bottom:1px solid var(--bd)}.orow:last-child{border:0}
.oc{width:17px;height:17px;border-radius:3px;display:inline-flex;align-items:center;justify-content:center;font-size:11px;font-weight:700;flex:none;border:1px solid var(--bd)}
.ov{flex:1;text-align:right;font-weight:700;font-size:13px;font-variant-numeric:tabular-nums;padding-right:2px}.ov.hot{background:rgba(15,110,86,.18);border-radius:3px}
.otabs>input{display:none}.otabs>label{display:inline-block;padding:7px 18px;margin:10px 6px 0 0;border:1px solid var(--bd);border-radius:18px;font-weight:700;font-size:14px;color:var(--sub);background:var(--card);cursor:pointer}
.otabs>input:checked+label{background:var(--hot);border-color:var(--hot);color:#fff}.op{display:none}#ot3:checked~.op3,#ot2:checked~.op2{display:block}
.shihan{display:none}.scbar,.pbar{display:none}.o3{border-bottom:1px solid var(--bd);padding:4px 0}.o3:last-child{border:0}.o3>summary{cursor:pointer;padding:6px 0;font-weight:700;list-style:none}.o3>summary::-webkit-details-marker{display:none}
.g2{display:grid;grid-template-columns:1fr 1fr;gap:0 12px}@media(min-width:600px){.g3{grid-template-columns:repeat(3,1fr)}}
.cell{display:block;padding:5px 2px;border-bottom:1px solid var(--bd);min-width:0}.cell b{font-size:14px}.cell .sub{display:block;font-size:11px;line-height:1.35}
.krow{display:flex;align-items:center;gap:8px;padding:5px 0;border-bottom:1px solid var(--bd)}.krow:last-child{border:0}.krow .kl{flex:1;min-width:0;font-size:13.5px;font-weight:700;line-height:1.35}.krow small{display:block;color:var(--sub);font-size:11px;font-weight:500}.krow>b{font-size:17px}
.ptabs>input{display:none}.ptabs>label{display:inline-block;padding:5px 14px;margin:4px 6px 0 0;border:1px solid var(--bd);border-radius:16px;font-weight:700;font-size:13px;color:var(--sub);background:var(--card);cursor:pointer}
.ptabs>input:checked+label{background:var(--hot);border-color:var(--hot);color:#fff}.pp{display:none}#pt1:checked~.pp1,#pt2:checked~.pp2,#pt3:checked~.pp3{display:block}
.tt td,.tt th{padding:3px 2px;border-bottom:1px solid var(--bd);line-height:1.3}.tt tr:last-child td{border:0}
.fold>summary{cursor:pointer;font-weight:700;list-style:none}.fold>summary::-webkit-details-marker{display:none}.fold>summary::after{content:' ▾';color:var(--sub);font-weight:500}.fold[open]>summary::after{content:' ▴'}
footer{max-width:760px;margin:12px auto;padding:12px;font-size:12px;color:var(--sub)}footer a{color:var(--ac)}svg{display:block;color:var(--tx)}
"""


ENT = os.environ.get("SITE_THEME") == "ent"   # お試し: 見た目をエンタメ寄りにする(並び・中身は同じ)
ENT_HEAD = ""
ENT_CSS = """
:root{--nv:#13235b;--rd:#d0021b;--ln:#d5d9e2;--gd:#b8861e}
body{background:#eef0f4}
header{background:var(--nv);border-bottom:3px solid var(--rd)}
header a{font-weight:900;letter-spacing:.03em}
header a::before{content:'予想';display:inline-block;background:var(--rd);color:#fff;font-size:11px;line-height:1;padding:4px 5px;margin-right:8px;vertical-align:2px;border-radius:2px}
.gnav{display:flex;background:#fff;border-bottom:1px solid var(--ln)}
.gnav a{flex:1;text-align:center;padding:7px 2px;font-size:12px;font-weight:700;color:var(--nv);border-right:1px solid #e6e8ee;white-space:nowrap}.gnav a:last-child{border-right:0}
.ticker{overflow-x:auto;white-space:nowrap;background:#fff;border-bottom:1px solid var(--ln);font-size:12.5px;color:var(--tx);padding:6px 12px;scrollbar-width:none}
.ticker::-webkit-scrollbar{display:none}.ticker b{background:var(--rd);color:#fff;font-size:11px;padding:2px 6px;margin-right:8px;border-radius:2px}
.ticker .tk span:not(:last-child)::after{content:'／';color:var(--sub);margin:0 6px}
h2{background:var(--nv);color:#fff;padding:7px 10px;margin:16px 0 0;font-size:14.5px;border-left:6px solid var(--rd)}
h2 .sub{color:#c3c9de}h2 a{color:#ffd45c!important}
h2+.card,h2+p+.card{margin-top:0;border-top:0;border-radius:0 0 4px 4px}
.card{border-radius:4px;border:1px solid var(--ln);box-shadow:none}
.hero{background:#fff;color:var(--tx);border:1px solid var(--ln);border-top:4px solid var(--rd);border-radius:4px}
.hero .hl{font-size:19px;font-weight:900}.hero .hs,.hero .cap{color:var(--sub);opacity:1}
.stack{background:#eceef3;border-radius:2px;height:28px;box-shadow:inset 0 0 0 1px #c9ccd3}.stack span:first-child{box-shadow:inset 0 0 0 1px #c9ccd3}
.sh-row{display:flex;gap:10px;align-items:flex-start}.sh-row svg{flex:none;width:44px;height:44px}
.bubble{flex:1;min-width:0}.bubble .hl::before{content:'師範の一言';display:block;font-size:11px;color:var(--rd);font-weight:700;letter-spacing:.05em}
.rank{border-radius:3px;box-shadow:none}
.rank-S{background:var(--gd)}.rank-A{background:#e2452b}.rank-B{background:#2c6f8e}.rank-C{background:#5b3aa8}
.sumhead .rank+div b::after{display:inline-block;margin-left:8px;padding:1px 6px;border:1px solid currentColor;border-radius:2px;font-size:12px;font-weight:700;vertical-align:2px;background:#fff}
.sumhead .rank-S+div b::after{content:'鉄板';color:var(--gd)}.sumhead .rank-A+div b::after{content:'本命';color:#e2452b}
.sumhead .rank-B+div b::after{content:'混戦';color:#2c6f8e}.sumhead .rank-C+div b::after{content:'波乱';color:#5b3aa8}
.stars{display:inline-block;margin-left:6px;font-size:12px;letter-spacing:1px;color:var(--gd);vertical-align:2px}
.gauge{display:flex;align-items:center;gap:10px;margin:8px 0 2px;padding:6px 8px;background:#f6f7fa;border:1px solid #e6e8ee;border-radius:3px}
.gauge .gl{font-size:12px;color:var(--sub)}.gauge .gl b{display:block;font-size:20px;color:var(--tx)}
.big5 span{border:1px solid var(--ln);border-radius:3px;background:#fff}.big5 span:first-child{border-color:var(--rd);background:#fff4f4;color:var(--rd)}
.lab{border-radius:2px}
.ok{background:var(--rd);color:#fff;border-radius:2px;padding:2px 6px;font-size:11px;font-weight:700}
.btnrow a{background:var(--nv);color:#fff;border:0;border-radius:3px;box-shadow:none}
.tile.hot{background:var(--rd)}.grid{border-radius:2px}
.tabs a.on{border-bottom-color:var(--rd)}
.ent-best{display:block;background:#fff;border:2px solid var(--rd);border-radius:4px;margin:10px 0;color:var(--tx)}
.ent-best .eb-h{background:var(--rd);color:#fff;font-weight:900;font-size:13px;padding:4px 10px}
.ent-best .eb-b{display:flex;align-items:center;gap:10px;padding:8px 10px}.ent-best .eb-b b{font-size:18px;display:block}.ent-best .s{font-size:12px;color:var(--sub)}
.ent-best .pay{margin-left:auto;text-align:right;font-weight:900;font-size:24px;color:var(--rd)}.ent-best .pay small{display:block;font-size:10.5px;color:var(--sub);font-weight:500}
.ent-score{display:grid;grid-template-columns:repeat(3,1fr);background:#fff;border:1px solid var(--ln);border-radius:4px;margin:8px 0;overflow:hidden}
.ent-score .sh{grid-column:1/-1;background:#f3f4f8;border-bottom:1px solid var(--ln);font-size:12px;font-weight:700;padding:4px 10px;color:var(--nv)}
.ent-score div{text-align:center;padding:6px 4px;border-right:1px solid #e6e8ee}.ent-score div:last-child{border-right:0}
.ent-score b{display:block;font-size:22px;font-weight:900;color:var(--rd)}.ent-score span{font-size:11px;color:var(--sub)}
.scn{border-left:4px solid var(--rd);background:#fff8f6;padding:8px;margin:4px 0;border-bottom:0}
.scbar,.pbar{display:block;height:6px;background:#eceef3;margin:4px 0 2px;overflow:hidden}.scbar i,.pbar i{display:block;height:100%;background:#e2452b}
.t3r{align-items:center}.t3r .pbar{flex:1;margin:0 8px;min-width:30px}.t3r:nth-child(-n+3){background:#fff8e1}
.rk3{display:inline-block;width:18px;height:18px;line-height:18px;text-align:center;font-size:11px;color:#fff;background:var(--gd);border-radius:2px;margin-right:4px;vertical-align:1px}
.boat.erow{border:1px solid #e6e8ee;border-left:5px solid var(--bc);border-radius:3px;padding:7px 8px;margin:4px 0}
.boat.pod{border-radius:3px;padding:8px;margin:4px 0;border:1px solid #e6e8ee}.boat.pod1{background:#fff6dc;border-left:5px solid var(--gd)}.boat.pod2{background:#f4f5f8;border-left:5px solid #9aa0ad}.boat.pod3{background:#fbf0e7;border-left:5px solid #b07040}
.manshu{margin-left:8px;background:var(--rd);color:#fff;border-radius:2px;padding:1px 6px;font-weight:700;font-size:11px}
.boat.vrow{padding:7px 8px;margin:4px 0;border:1px solid #e6e8ee;border-radius:3px}
.vok b::after{content:'当たり';margin-left:6px;font-size:10.5px;background:var(--green);color:#fff;padding:1px 5px;border-radius:2px;vertical-align:2px}
.vng b::after{content:'外れ';margin-left:6px;font-size:10.5px;background:#9aa0ad;color:#fff;padding:1px 5px;border-radius:2px;vertical-align:2px}
.win{background:#fff;border:2px solid var(--rd);border-radius:4px;margin:10px 0}
.win .wh{background:var(--rd);color:#fff;font-weight:900;padding:5px 10px;font-size:14px}
.win .wb{display:flex;align-items:baseline;gap:10px;padding:10px}.win .wb .s{color:var(--sub);font-size:12.5px}
.win .wb b{margin-left:auto;font-size:26px;font-weight:900;color:var(--rd)}.win .wb b small{font-size:11px;color:var(--sub);font-weight:500;margin-right:4px}
.lose{border:1px solid var(--ln);background:#fff;border-radius:4px;padding:8px 10px;margin:10px 0;font-size:13px;color:var(--sub)}
.brow .bar{height:10px;border-radius:2px}.brow .bar i{border-radius:2px;background:#e2452b}
.nx .dl small{color:var(--rd);font-weight:700}
.res{padding:8px 2px}
h1{border-bottom:2px solid var(--nv);padding-bottom:6px}
.tg{display:inline-block;font-size:10.5px;font-weight:700;color:#fff;padding:0 5px;border-radius:2px;margin-left:3px;vertical-align:1px;line-height:1.6}
.tg.up{background:var(--rd)}.tg.dn{background:#6b84b0}.tg.kk{background:var(--nv)}
.card table th,.tt th{background:#f3f4f8;color:var(--nv);font-weight:700}
.tt tr:nth-child(even) td{background:#fafbfc}
.ptabs>label{border-radius:3px}.ptabs>input:checked+label{background:var(--nv);border-color:var(--nv)}
.otabs>label{border-radius:3px}.otabs>input:checked+label{background:var(--nv);border-color:var(--nv)}
"""


ENT_NAV = ('<nav class="gnav"><a href="/">本日のレース</a><a href="/today.html">今日の注目</a>'
           '<a href="/record">的中実績</a><a href="/venue/">場の特徴</a><a href="/guide/">読み物</a></nav>')
_TICKER = [""]   # お試し: 画面上に流す今日の当たり
ENT_JS = """<script>
(function(){const els=[...document.querySelectorAll('[data-dl]')];if(!els.length)return;
function t(){const now=Date.now();for(const e of els){const s=Math.floor((new Date(e.dataset.dl)-now)/1000);
if(s<=0){e.textContent='締切';e.classList.add('soon');continue}
const m=Math.floor(s/60),x=String(s%60).padStart(2,'0');e.textContent='あと '+m+':'+x;e.classList.toggle('soon',s<300)}}
t();setInterval(t,1000)})();</script>"""


def _ticker_html(date, prog_day, preds):
    """お試し: 今日の当たり・万舟を画面上に流すテロップ"""
    live = live_result.load(date)
    hits, man = [], []
    for r in prog_day.drop_duplicates(["jcd", "race"]).itertuples():
        key = f"{r.jcd}-{int(r.race):02d}"
        res = live.get(key)
        if not res or not isinstance(res.get("combo3t"), str) or dl_dt(date, r.deadline) > now_jst():
            continue
        pay = float(res.get("payout3t") or 0)
        x = _rank_of(date, r.jcd, int(r.race), preds.get(key))
        if x:
            lab, ok = _judge(x[2], res)
            if ok and lab.startswith("3連単"):
                hits.append((pay, f"{VENUES[r.jcd]}{int(r.race)}R 的中 {res['combo3t']} {int(pay):,}円"))
        if pay >= 10000:
            man.append((pay, f"{VENUES[r.jcd]}{int(r.race)}R 万舟 {res['combo3t']} {int(pay):,}円"))
    items = [t for _, t in sorted(hits, reverse=True)[:6]] + [t for _, t in sorted(man, reverse=True)[:3]]
    if not items:
        return ""
    sp = "<b>速報</b>" + "".join(f"<span>{html.escape(t)}</span>" for t in items)
    return f'<div class="ticker"><div class="tk">{sp}</div></div>'


SHIHAN_SVG = ('<svg width="52" height="52" viewBox="0 0 52 52" aria-hidden="true"><circle cx="26" cy="26" r="25" fill="#FFE0B8"/>'
              '<path d="M3 20 Q26 6 49 20 L49 16 Q26 0 3 16Z" fill="#1b1f3b"/><rect x="2" y="17" width="48" height="6" rx="3" fill="#E2452B"/>'
              '<path d="M47 20 l6 -4 l-2 8z" fill="#E2452B"/><circle cx="18" cy="28" r="2.6" fill="#1b1f3b"/><circle cx="34" cy="28" r="2.6" fill="#1b1f3b"/>'
              '<path d="M13 23 l9 2 M39 23 l-9 2" stroke="#1b1f3b" stroke-width="2.4" stroke-linecap="round"/>'
              '<path d="M16 37 Q26 46 36 37 Q26 41 16 37Z" fill="#fff" stroke="#1b1f3b" stroke-width="1.5"/>'
              '<path d="M14 36 Q26 30 38 36" stroke="#8a8a8a" stroke-width="3" fill="none" stroke-linecap="round"/></svg>')


def _gauge(p):
    """お試し: 堅さメーター(半円)。p=おすすめ5点のどれかが来る見込み"""
    import math
    a = math.pi * (1 - min(max(p, 0), 1))
    x, y = 40 + 32 * math.cos(a), 40 - 32 * math.sin(a)
    col = "#E0A526" if p >= 0.5 else "#FF8A3D" if p >= 0.4 else "#3FD0C9" if p >= 0.3 else "#C08BFF"
    return (f'<svg width="80" height="46" viewBox="0 0 80 46"><path d="M8 40 A32 32 0 0 1 72 40" stroke="rgba(120,120,150,.18)" stroke-width="9" fill="none" stroke-linecap="round"/>'
            f'<path d="M8 40 A32 32 0 0 1 {x:.1f} {y:.1f}" stroke="{col}" stroke-width="9" fill="none" stroke-linecap="round"/>'
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="5" fill="#fff" stroke="{col}" stroke-width="2"/></svg>')


def clean_url(u):
    """Cloudflare Pages は /a.html を /a に 308 で飛ばすので、canonical とサイトマップは飛ばされない形で書く"""
    if u.endswith("/index.html"):
        return u[:-len("index.html")]
    return u[:-5] if u.endswith(".html") else u


def page(title, body, desc="", path="", noindex=False):
    if path[1:2].isdigit():   # 日付のページ(/20261106/...)は翌日に消えるので検索には出さない
        noindex = True
    robots = '<meta name="robots" content="noindex">' if noindex else ""
    gsc = f'<meta name="google-site-verification" content="{html.escape(CFG["gsc_verify"])}">' if CFG.get("gsc_verify") else ""
    return f"""<!doctype html><html lang="ja"><head><meta charset="utf-8">{robots}
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(title)}｜{CFG['site_name']}</title><meta name="description" content="{html.escape(desc)}">
<link rel="canonical" href="{CFG['base_url']}{clean_url(path)}"><meta property="og:title" content="{html.escape(title)}">
<meta property="og:site_name" content="{CFG['site_name']}">{gsc}<meta name="theme-color" content="#1B2A4A">
{ENT_HEAD if ENT else ""}<style>{CSS}{ENT_CSS if ENT else ""}</style>{CFG.get('ad_head', '')}</head><body>
<header><a href="/">{CFG['site_name']}</a></header>{ENT_NAV if ENT else ""}{_TICKER[0] if ENT else ""}<main>{body}</main>
<footer>{CFG['site_name']}は、展示の進入をもとにデータから見た1マークの展開の傾向を掲載しています。着順を保証するものではありません。舟券の購入は20歳から。<br>
<a href="/record">的中実績</a>・<a href="/venue/">全24場の特徴</a>・<a href="/racer/">選手</a>・<a href="/tool/">条件で集計</a>・<a href="/series/">節のまとめ</a>・<a href="/guide/">読み物</a>・<a href="/about">運営者情報</a>・<a href="/privacy">プライバシーポリシー</a>・<a href="/disclaimer">免責事項</a>・<a href="/contact">お問い合わせ</a></footer>
{tabbar(path)}{live_reload(path)}</body></html>"""


def live_reload(path):
    """ホーム・今日の注目・場のレース一覧は、開いたままでも新しくなったら自分で読み込み直す。
    作った時刻をページに入れておき、1分おきに stamp.json(作り直すたびに更新)と比べる"""
    p = clean_url(path or "")
    if p in ("/", "/today"):
        key = "home"
    elif p[1:2].isdigit() and p.count("/") == 3 and p.endswith("/"):
        key = p.split("/")[2]   # 場のレース一覧は、その場の分だけを見る
    else:
        return ""
    return ("<script>{const t0=%d,k='%s';let busy=false;async function chk(){if(busy||document.hidden)return;busy=true;"
            "try{const r=await fetch('/stamp.json',{cache:'no-store'});const j=await r.json();if((j[k]||j.all||0)>t0)location.reload()}catch(e){}busy=false}"
            "setInterval(chk,60000);document.addEventListener('visibilitychange',chk)}</script>") % (_BUILD_T[0], key)


_BUILD_T = [int(time.time())]   # ページに入れる時刻と stamp.json の時刻を同じにする(違うと開いたページが読み込み直しを繰り返す)


def new_build_time():
    _BUILD_T[0] = max(int(time.time()), _BUILD_T[0] + 1)


def write_stamp(keys=None):
    """作り直した時刻(開いたままのページが自分で読み込み直す合図)。keys: 作り直したもの("home"や場)。None は全部"""
    OUT.mkdir(parents=True, exist_ok=True)
    p = OUT / "stamp.json"
    try:
        st = json.loads(p.read_text()) if (keys is not None and p.exists()) else {}
    except ValueError:
        st = {}
    if keys is None:
        st = {"all": _BUILD_T[0]}
    for k in keys or []:
        st[k] = _BUILD_T[0]
    p.write_text(json.dumps(st))


TABS = (("予想", "/", "M8 21h8M12 17v4M7 4h10v5a5 5 0 0 1-10 0z"),
        ("場", "/venue/", "M2 12c2-2 4-2 6 0s4 2 6 0 4-2 6 0M2 17c2-2 4-2 6 0s4 2 6 0 4-2 6 0M2 7c2-2 4-2 6 0s4 2 6 0 4-2 6 0"),
        ("選手", "/racer/", "M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM4 21c0-4 4-6 8-6s8 2 8 6"),
        ("道具", "/tool/", "M4 20V10M10 20V4M16 20v-7M22 20H2"),
        ("実績", "/record", "M4 4h16v16H4zM8 15l3-3 2 2 4-5"))


def tabbar(path):
    """スマホの下に固定するタブ(予想・場・選手・道具・実績)。いま見ているところに色を付ける"""
    path = clean_url(path or "/")
    cur = ("/venue/" if path.startswith("/venue") else "/racer/" if path.startswith("/racer") else "/tool/" if path.startswith("/tool")
           else "/record" if path.startswith(("/record", "/series", "/org", "/ops")) else "/" if (path == "/" or path[1:2].isdigit() or path.startswith("/today")) else "")
    items = "".join(f'<a href="{u}"{' aria-current="page" class="on"' if u == cur else ""}><svg viewBox="0 0 24 24" aria-hidden="true"><path d="{d}"/></svg>{n}</a>'
                    for n, u, d in TABS)
    return f'<nav class="tabbar" aria-label="メインのタブ">{items}</nav>'


def ad():
    return f'<div class="ad">{CFG["ad_slot"]}</div>' if CFG.get("ad_slot") else ""


def jp(d):
    x = dt.datetime.strptime(d, "%Y%m%d")
    return f"{x.month}月{x.day}日（{WD[x.weekday()]}）"


def dl_dt(date, deadline):
    return dt.datetime.strptime(date + deadline, "%Y%m%d%H:%M").replace(tzinfo=now_jst().tzinfo)


def chip(w):
    return f'<span class="chip" style="background:{BC[w - 1]};color:{TC[w - 1]}">{w}</span>'


# ---------- 集計(今期勝率・節間成績) ----------
RES_COLS = ["date", "jcd", "race", "rank", "toban", "waku", "kimarite", "combo3t", "payout3t", "course", "st"]


def _read_results_year(p):
    """combo3t/payout3t列がまだ無い古いファイル(追加前に書かれたもの)にも対応する"""
    try:
        return pd.read_parquet(p, columns=RES_COLS)
    except Exception:
        df = pd.read_parquet(p, columns=[c for c in RES_COLS if c not in ("combo3t", "payout3t", "course", "st")])
        df["combo3t"], df["payout3t"], df["course"], df["st"] = None, None, None, None
        return df


def load_results(since):
    fr = []
    for y in range(int(since[:4]), now_jst().year + 1):
        p = DATA / "results" / f"{y}.parquet"
        if p.exists():
            fr.append(_read_results_year(p))
    if not fr:
        return pd.DataFrame(columns=["date", "jcd", "race", "rank", "toban", "pt"])
    r = pd.concat(fr)
    r = r[r.date >= since].copy()
    r["pt"] = pd.to_numeric(r["rank"].map(PTS), errors="coerce").fillna(0).astype(float)   # 期の初日など空でも数字の列にする
    return r


def period_start(date):
    y, m = int(date[:4]), int(date[4:6])
    return f"{y}0501" if 5 <= m <= 10 else (f"{y}1101" if m >= 11 else f"{y - 1}1101")


class Stats:
    def __init__(self, res):
        self.res = res

    def season(self, date):
        r = self.res[(self.res.date >= period_start(date)) & (self.res.date < date)]
        return r.groupby("toban").pt.mean()

    def series(self, jcd, date, day):
        """節間の着順と得点率(一般的な配点での目安)"""
        start = (dt.datetime.strptime(date, "%Y%m%d") - dt.timedelta(days=max(day, 1) - 1)).strftime("%Y%m%d")
        r = self.res[(self.res.jcd == jcd) & (self.res.date >= start) & (self.res.date < date)].sort_values(["date", "race"])
        if r.empty:
            return {}, 0
        g = r.groupby("toban").agg(pt=("pt", "mean"), n=("pt", "size"),
                                   seq=("rank", lambda s: " ".join(x.lstrip("0") if x.startswith("0") else x for x in s)))
        g["pos"] = g.pt.rank(ascending=False, method="min").astype(int)
        return g.to_dict("index"), len(g)

    def recent(self, jcd, date, days=30):
        """その場の最近(days日)の傾向: レース数・1号艇の1着率・万舟率・一番の高配当"""
        lo = (dt.datetime.strptime(date, "%Y%m%d") - dt.timedelta(days=days)).strftime("%Y%m%d")
        r = self.res[(self.res.jcd == jcd) & (self.res.date >= lo) & (self.res.date < date)]
        if r.empty:
            return None
        races = r.drop_duplicates(["date", "race"])
        w1 = r[(r.waku == 1)]["rank"].eq("01").mean()
        pay = races.payout3t.dropna()
        top = races.loc[pay.idxmax()] if len(pay) else None
        return dict(n=len(races), days=races.date.nunique(), w1=float(w1), manshu=float((pay >= 10000).mean()) if len(pay) else None,
                    top=(top.date, int(top.race), top.combo3t, int(top.payout3t)) if top is not None else None)

    def race_result(self, jcd, date, race):
        r = self.res[(self.res.jcd == jcd) & (self.res.date == date) & (self.res.race == race)]
        if len(r) != 6:
            return None
        det = {}
        for x in r.itertuples():   # 進入コースとスタート(成績ファイルにある時だけ)
            det[int(x.waku)] = dict(course=getattr(x, "course", None), st=getattr(x, "st", None))
        return dict(by_waku=dict(zip(r.waku.astype(int), r["rank"])), kimarite=r.kimarite.iloc[0],
                    combo3t=r.combo3t.iloc[0], payout3t=r.payout3t.iloc[0], det=det)

    def big_payouts(self, date, thr=10000):
        """その日の万舟以上(3連単)を配当が高い順に返す"""
        r = self.res[(self.res.date == date) & (self.res.payout3t >= thr)].drop_duplicates(["jcd", "race"])
        return r.sort_values("payout3t", ascending=False)[["jcd", "race", "combo3t", "payout3t"]].to_dict("records")


# ---------- ページ ----------
def race_status(date, r, pred, now):
    if now >= dl_dt(date, r["deadline"]):
        return "done"
    if pred and pred.get("version") == "final":
        return "hot"
    return "wait"


def tabs(base, cur, locked, result_ready):
    lk = '<span class="lk">展示後</span>' if locked else ""
    rlk = "" if result_ready else '<span class="lk">レース後</span>'
    items = [("予想", f"{base}.html", "pred", lk), ("展開", f"{base}-turn.html", "turn", lk),
             ("オッズ", f"{base}-odds.html", "odds", lk), ("出走表", f"{base}-entry.html", "entry", ""),
             ("結果", f"{base}-result.html", "result", rlk)]
    return '<nav class="tabs">' + "".join(
        f'<a class="{"on" if k == cur else ""}" href="{u}">{t}{x}</a>' for t, u, k, x in items) + "</nav>"


def race_head(date, v, info, cur, locked, base, result_ready=False):
    return (f'<p class="sub" style="margin:4px 0 0"><a href="/{date}/">{jp(date)}</a> ＞ <a href="/{date}/{info["jcd"]}/">{v}</a>'
            f'・{html.escape(info["title"])} {info["day"]}日目</p>'
            f'<h1 style="margin:2px 0 0">{v} {info["race"]}R <span class="sub">{html.escape(info["rtype"])}・締切 {info["deadline"]}</span></h1>'
            f'{tabs(base, cur, locked, result_ready)}')


def rnav(date, jcd, race, races, suffix):
    prev = f'<a href="/{date}/{jcd}/{race - 1:02d}{suffix}.html">← {race - 1}R</a>' if race - 1 in races else "<span></span>"
    nxt = f'<a href="/{date}/{jcd}/{race + 1:02d}{suffix}.html">{race + 1}R →</a>' if race + 1 in races else "<span></span>"
    return f'<div class="rnav">{prev}{nxt}</div>'


def labels(pred):
    sc, bs = pred["scene"], pred["boats"]
    f = lambda ks: "・".join(str(bs[k]["waku"]) for k in ks) or "なし"
    return (f'<span class="lab" style="background:var(--red)">頭注目 {f(sc["head"])}</span>'
            f'<span class="lab" style="background:var(--green)">連絡み注目 {f(sc["ren"])}</span>'
            f'<span class="lab" style="background:#444441">展開不向き {f(sc["bad"])}</span>'
            f'<p class="sub" style="margin:4px 2px 0">展開不向き＝1着になりにくい、という意味です（2・3着まで否定するものではありません）。</p>')


def tenji_card(date, info):
    """出走表タブの直前情報: スタート展示の図(進入の並び×展示ST)と、展示タイム・風・波"""
    lv = _entries(date).get(f'{info["jcd"]}-{info["race"]:02d}')
    if not isinstance(lv, dict) or not lv.get("order"):
        return ""
    order, tj, est = lv["order"], lv.get("tenji") or [], lv.get("est") or []
    stc = [est[w - 1] if len(est) >= w else None for w in order]   # コース順の展示ST
    svg = slit_svg(stc, order, {}, [], st_labels=stc, title="スタート展示")
    rk = sorted(x for x in tj if x)
    cells = "".join(
        f'<div style="text-align:center">{chip(w)}<b style="display:block;font-size:14px;margin-top:2px;'
        f'{"color:var(--red)" if (tj[w - 1] if len(tj) >= w else None) == (rk[0] if rk else -1) else ""}">'
        f'{(f"{tj[w - 1]:.2f}" if len(tj) >= w and tj[w - 1] else "-")}</b>'
        f'<span class="sub" style="font-size:10.5px">{(str(rk.index(tj[w - 1]) + 1) + "位") if len(tj) >= w and tj[w - 1] in rk else ""}</span></div>'
        for w in range(1, 7))
    wx = "・".join(x for x in (f'{lv.get("wind_dir", "")}の風 {lv["wind"]:.0f}m' if lv.get("wind") is not None else "",
                               f'波 {lv["wave"]:.0f}cm' if lv.get("wave") is not None else "") if x)
    if not any(x is not None for x in est):   # 展示STが無い(取り込む前の)レースは、進入の並びだけ
        svg = ('<div style="display:flex;gap:4px;align-items:center;margin:6px 0"><span class="sub">進入</span>'
               + "".join(chip(w) for w in order) + '</div>')
    return ('<h2>展示（直前情報）</h2><div class="card">'
            '<b style="font-size:14px">スタート展示</b> <span class="sub">上から1コース。右ほど早いスタート（展開タブの図と同じ見方）</span>' + svg
            + '<b style="font-size:14px;display:block;margin-top:8px">展示タイム</b> <span class="sub">赤＝一番速い</span>'
            + f'<div style="display:grid;grid-template-columns:repeat(6,1fr);gap:4px;margin-top:6px">{cells}</div>'
            + (f'<p class="sub" style="margin:8px 0 0">{html.escape(wx)}</p>' if wx else "") + '</div>')


def entry_page(date, info, boats, season, series, n_series, pred, races, result_ready=False):
    """出走表タブ: 選手の顔・級・勝率・モーター・節間成績"""
    v = VENUES[info["jcd"]]
    base = f'{info["race"]:02d}'
    locked = not (pred and pred.get("version") == "final")
    order = [b["waku"] for b in pred["boats"]] if not locked else None
    rows = ""
    for b in boats:
        s = series.get(b["toban"], {})
        sea = season.get(b["toban"])
        sea_s = f"{sea:.2f}" if sea is not None else "―"
        ser_s = f'節間{s["pt"]:.2f}（{s["pos"]}位/{n_series}）' if s else "節間―"
        tags = form_tags(s, n_series, info)
        rows += (f'<div class="boat erow" style="--bc:{BC[b["waku"] - 1] if b["waku"] != 1 else "#c9ccd3"}">{chip(b["waku"])}'
                 f'<img class="face" src="https://www.boatrace.jp/racerphoto/{b["toban"]}.jpg" loading="lazy" '
                 f'alt="" onerror="this.remove()">'
                 f'<div style="flex:1;min-width:0">'
                 f'<div style="display:flex;justify-content:space-between;gap:8px;align-items:baseline">'
                 f'<b style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap"><a href="/racer/{html.escape(str(b["toban"]))}">{html.escape(b["name"])}</a>{tags}</b>'
                 f'<span class="sub" style="flex:none">今期{sea_s}</span></div>'
                 f'<div class="sub" style="font-size:11px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">'
                 f'{b["grade"]}・{b["age"]}歳・{html.escape(b["branch"])}｜全国{b["nat_win"]:.2f}/当地{b["loc_win"]:.2f}｜'
                 f'モ{b["motor_2r"]:.1f}%｜{ser_s}</div></div></div>')
    entry = ("展示の進入：" + " ".join(str(w) for w in order)) if order else "展示の進入が出たら、予想と展開を公開します（締切の約20分前）。"
    entry += ("<br>🔥好調＝この節3走以上で平均7点以上、または直近3走がすべて2着以内。"
              "⚔勝負駆け＝予選の3日目以降で、節間順位が準優勝戦の境目（目安18位）の前後にいる選手。")
    body = (race_head(date, v, info, "entry", locked, base, result_ready)
            + tenji_card(date, info) + f'<h2>出走表</h2><div class="card">{rows}</div><p class="sub">{entry}</p>'
            + ad() + rnav(date, info["jcd"], info["race"], races, "-entry"))
    return page(f"{v}{info['race']}R 出走表 {jp(date)}", body,
                f"{v}{info['race']}Rの出走表。今期勝率・節間成績つき。", f"/{date}/{info['jcd']}/{base}-entry.html")


def form_tags(s, n_series, info):
    """出走表の名前の横に付ける印: 🔥好調・⚔勝負駆け(節間成績から。どちらも目安)"""
    if not s:
        return ""
    out = ""
    seq = [x for x in str(s.get("seq", "")).split() if x.isdigit()]
    last3 = seq[-3:]
    if s.get("n", 0) >= 3 and (s.get("pt", 0) >= 7.0 or (len(last3) == 3 and all(int(x) <= 2 for x in last3))):
        out += ' <span class="tg up">好調</span>' if ENT else ' <span style="color:#E8542F;font-size:11px">🔥好調</span>'
    border = 18 if n_series >= 40 else max(6, round(n_series * 0.38))
    if "予選" in str(info.get("rtype", "")) and info.get("day", 0) >= 3 and abs(s.get("pos", 99) - border) <= 6:
        out += ' <span class="tg kk">勝負駆け</span>' if ENT else ' <span style="color:#7A5AE0;font-size:11px">⚔勝負駆け</span>'
    return out


RANKS = (("S", 0.5, "ガチガチ", "57%"), ("A", 0.4, "堅め", "44%"), ("B", 0.3, "やや混戦", "33%"), ("C", 0.0, "混戦", "22%"))


def predict_page(date, info, pred, races, result_ready=False, boats=None, series=None, n_series=0):
    """予想タブ(レースの最初のページ): 堅さのランク・本命・おすすめの目と、6艇の1着の確率を1画面で"""
    v = VENUES[info["jcd"]]
    base = f'{info["race"]:02d}'
    locked = not (pred and pred.get("version") == "final")
    vw = None if locked else race_view_of(date, info, pred)
    pre = ""
    if locked and pred and pred.get("tri"):
        pv = race_view_of(date, info, pred)
        if pv:
            hl, hs = hook(pv)
            pre = (f'<div class="hero"><div class="cap">展示前の見立て</div><div class="hl">{html.escape(hl)}</div>'
                   + (f'<div class="hs">{html.escape(hs)}</div>' if hs else "") + stack_bar(pv)
                   + '<div class="cap">1着の確率（色＝艇の色）。展示のあとに見直します</div></div>')
    if not vw:
        try:
            _ps = story.pre_story(info, boats, series, n_series, _venue_stats().get(info["jcd"]))
        except Exception as e:
            print(f"展示前の見どころを作れませんでした: {e!r}")
            _ps = ""
        if _ps:
            pre += f'<div class="card"><b>展示前の見どころ</b><p style="margin:6px 0 0;font-size:14px;line-height:1.7">{html.escape(_ps)}</p></div>'
        content = pre + ('<div class="card lock"><b>展示が出たら予想を公開します</b><br>'
                   f'<span class="sub">締切の約20分前（{info["deadline"]}締切）に更新されます</span></div>'
                   f'<div class="btnrow"><a href="{base}-entry.html">出走表を見る</a></div>' + NUDGE)
    else:
        p5 = sum(p for _, p in vw["top3"][:5])
        rk, _, word, hist = next(x for x in RANKS if p5 >= x[1])
        bs = sorted(vw["boats"], key=lambda b: -b["p1"])
        fav = bs[0]
        stars = (f'<span class="stars r{"5432"["SABC".index(rk)]}">' + "★" * (5 - "SABC".index(rk)) + "☆" * "SABC".index(rk) + '</span>') if ENT else ""
        head = (f'<div class="sumhead"><span class="rank rank-{rk}">{rk}</span><div><b>{word}のレース</b>{stars}<br>'
                f'<span class="sub">本命 {fav["waku"]}号艇 {html.escape(fav["name"])}（1着{_pct(fav["p1"])}）</span></div></div>')
        if rk in ("S", "A"):
            picks = "".join(f'<span>{c}<small>{_pct(p)}</small></span>' for c, p in vw["top3"][:5])
            mid = (f'<div class="sub" style="margin-top:10px">3連単 確率の上位5点（どれかが来る見込み <b style="color:var(--tx)">{p5:.0%}</b>）</div>'
                   f'<div class="big5">{picks}</div>')
        else:
            cands = "".join(f'<span>{b["waku"]}号艇<small>{_pct(b["p1"])}</small></span>' for b in bs[:3] if b["p1"] >= 0.07)
            mid = ('<div class="sub" style="margin-top:10px">混戦なので5点に絞りにくいレース。頭の候補（1着の確率）</div>'
                   f'<div class="big5">{cands}</div><div class="sub">見送るのもアリ。展開タブで勝ち方ごとの並びを確認できます。</div>')
        o2l = (_odds_live(date).get(f'{info["jcd"]}-{info["race"]:02d}') or {}).get("o2") or {}

        def od2(c):
            x = o2l.get(tuple(int(a) - 1 for a in c.split("-")))
            return f"・{x:.1f}倍" if x else ""
        t2 = "　".join(f'{c} <span class="sub">{_pct(p)}{od2(c)}</span>' for c, p in vw["top2"][:3])
        hl, hs = hook(vw)
        hero = (f'<div class="hero"><div class="sh-row">{SHIHAN_SVG}<div class="bubble"><div class="hl">{html.escape(hl)}</div>'
                + (f'<div class="hs">{html.escape(hs)}</div>' if hs else "") + '</div></div>' + stack_bar(vw)
                + '<div class="cap">1着の確率（色＝艇の色）</div></div>') if ENT else (f'<div class="hero"><div class="shihan">🥋 師範の見立て</div><div class="hl">{html.escape(hl)}</div>' + (f'<div class="hs">{html.escape(hs)}</div>' if hs else "")
                + stack_bar(vw) + '<div class="cap">1着の確率（色＝艇の色）</div></div>')
        gauge = (f'<div class="gauge">{_gauge(p5)}<div class="gl">おすすめ5点のどれかが来る見込み<b>{p5:.0%}</b></div></div>') if ENT else ""
        _live = _entries(date).get(f'{info["jcd"]}-{info["race"]:02d}')
        _st = story.race_story(pred, vw, _live if isinstance(_live, dict) else None)
        if _st:
            hero += f'<div class="card"><b>このレースの見どころ</b><p style="margin:6px 0 0;font-size:14px;line-height:1.7">{html.escape(_st)}</p></div>'
        summary = hero + f'<div class="card sum">{head}{gauge}{mid}<div class="sub" style="margin-top:8px">2連単の上位　<b style="color:var(--tx)">{t2}</b></div></div>'
        summary += yoso_card(date, info, vw)
        rows = ""
        for b in sorted(vw["boats"], key=lambda b: b["waku"]):
            heat = "🔥" if b["heat"] > 0 else ("🧊" if b["heat"] < 0 else "")
            if ENT:
                heat = '<span class="tg up">上昇</span>' if b["heat"] > 0 else ('<span class="tg dn">低調</span>' if b["heat"] < 0 else "")
            rl = "".join(f'<span class="rl" style="background:{ROLE_COLOR[r]}">{r}</span>' for r in b["roles"])
            why = "・".join(b["good"]) + (("｜" if b["good"] else "") + "・".join(b["bad"]) if b["bad"] else "")
            rows += (f'<details class="brow"><summary>{chip(b["waku"])}<span class="nm">{html.escape(b["name"])} {heat}{rl}</span>'
                     f'<span class="bar"><i style="width:{min(100, b["p1"] * 100):.0f}%"></i><u style="left:{min(99, b["base1"] * 100):.0f}%"></u></span>'
                     f'<span class="pc">{_pct(b["p1"])}<small>いつも{_pct(b["base1"])}</small></span></summary>'
                     f'<div class="bdet">1着 {_pct(b["p1"])}・2着 {_pct(b["p2"])}・3着 {_pct(b["p3"])}<br>'
                     f'普段（{b["course"]}コース）は 1着{_pct(b["base1"])}・2着以内{_pct(b["base2"])}'
                     + (f'<br>{html.escape(why)}' if why else "") + '</div></details>')
        src = (f'情報部の予想と{vw["at"]}時点のオッズを混ぜた確率' if vw["src"] == "混ぜた" else "情報部の予想だけの確率（オッズを混ぜる前）")
        help_ = ('<details class="help"><summary>？ この予想の見方</summary>'
                 f'<p>{src}です。艇の行をタップすると、2着・3着の確率と、普段のそのコースの成績、今日の材料が開きます。</p>'
                 '<p>ランクは「おすすめ5点のどれかが来る見込み」で決めています。過去のレースでの実際の的中率は '
                 + "、".join(f"{r}（{w}）{h}" for r, _, w, h in RANKS) + '。</p>'
                 '<p>棒の縦線＝そのコースのいつもの1着率。棒が線より長ければ今日は普段より頭がある。🔥＝普段より2着以内に来やすい、🧊＝来にくい。頭あり＝1着20%以上、2着が熱い＝2着25%以上、'
                 '2着まで＝頭は薄いが2着はある、3着押さえ＝3着25%以上、消し寄り＝3着以内がかなり薄い。</p></details>')
        content = (summary + '<h2 style="margin:12px 0 0">6艇の1着の確率 <span class="sub">タップで詳しく</span></h2>'
                   f'<div class="card" style="padding:2px 12px">{rows}</div>' + help_
                   + f'<div class="btnrow"><a href="{base}-turn.html">展開を見る</a><a href="{base}-entry.html">出走表</a></div>')
    body = race_head(date, v, info, "pred", locked, base, result_ready) + content + ad() + rnav(date, info["jcd"], info["race"], races, "")
    return page(f"{v}{info['race']}R 予想 {jp(date)}", body,
                f"{v}{info['race']}Rの予想。1着・2着・3着の確率と堅さのランク、おすすめの目。", f"/{date}/{info['jcd']}/{base}.html")


def _mtime(p):
    try:
        return p.stat().st_mtime
    except OSError:
        return 0


def _odds_live(date):
    """締切前に取ったオッズ。購入係は常駐するので、ファイルが新しくなったら読み直す(前は古いまま残っていた)"""
    return _odds_live_at(date, _mtime(DATA / "odds_live" / f"{date}.json"))


@functools.lru_cache(maxsize=4)
def _odds_live_at(date, _m):
    return race_view.load_odds(date)


def _entries(date):
    """展示の情報(進入・展示タイム・スタート展示など)。ファイルが新しくなったら読み直す"""
    return _entries_at(date, _mtime(DATA / "entries" / f"{date}.json"))


@functools.lru_cache(maxsize=4)
def _entries_at(date, _m):
    p = DATA / "entries" / f"{date}.json"
    return json.loads(p.read_text()) if p.exists() else {}


def _pct(x):
    return f"{x * 100:.0f}%" if x >= 0.095 else f"{x * 100:.1f}%"


ROLE_COLOR = {"頭あり": "var(--red)", "2着が熱い": "#d4537e", "2着まで": "#888780", "3着押さえ": "var(--green)", "消し寄り": "#444441"}


def hook(vw):
    """レースの「つかみ」: ひとことの見出しと、その下の一行(普段より熱い艇)"""
    bs = vw["boats"]
    fav = max(bs, key=lambda b: b["p1"])
    inb = next((b for b in bs if b["course"] == 1), bs[0])
    if fav is inb:
        t = (f"イン逃げ濃厚 {_pct(fav['p1'])}" if fav["p1"] >= 0.6 else
             f"インが本命 {_pct(fav['p1'])}" if fav["p1"] >= 0.45 else f"インが本命も混戦（{_pct(fav['p1'])}）")
    elif inb["p1"] < inb["base1"] - 0.1:
        t = f"インが危ない！ {fav['waku']}号艇の頭 {_pct(fav['p1'])}"
    else:
        t = f"{fav['waku']}号艇が本命 {_pct(fav['p1'])}"
    hot = max((b for b in bs if b is not fav), key=lambda b: b["p1"] + b["p2"] - b["base2"])
    d = hot["p1"] + hot["p2"] - hot["base2"]
    sub = (f"{hot['waku']}号艇が普段より熱い（2着以内 {_pct(hot['p1'] + hot['p2'])}／いつもは{_pct(hot['base2'])}）"
           if d >= 0.08 else "")
    return t, sub


def stack_bar(vw):
    """6艇の1着の確率を、艇の色の帯で1本に"""
    seg = ""
    for b in sorted(vw["boats"], key=lambda b: b["waku"]):
        w = b["waku"]
        lab = f'{w}' if b["p1"] >= 0.06 else ""
        seg += f'<span style="width:{b["p1"] * 100:.1f}%;background:{BC[w - 1]};color:{TC[w - 1]}">{lab}</span>'
    return f'<div class="stack">{seg}</div>'


TIER_COLOR = {"本線": "var(--red)", "抑え": "#2F6BD8", "穴": "#3C8C4E"}


YOSO_SINCE = "20261022"   # 予想(4,000円)を本命以外の頭も買う形にした日。成績はここから数える
# ランク別の過去の目安(確定オッズ・2025年の7日おき約7,200レース/2026年8〜10月約7,100レースで確かめた): (的中率, 当たった時の払戻の真ん中, 回収率)
YOSO_REF = {"S": (0.58, 5000, 0.79), "A": (0.50, 6000, 0.78), "B": (0.44, 7200, 0.78), "C": (0.30, 9300, 0.75)}


def _rank_of_vw(vw):
    p5 = sum(p for _, p in vw["top3"][:5])
    return next(x for x in RANKS if p5 >= x[1])[0]


@functools.lru_cache(maxsize=1)
def yoso_record():
    """サイトの予想(4,000円)を結果と突き合わせた記録(YOSO_SINCE から)。{ランク: [レース, 的中, 投資, 払戻, [当たった時の払戻]]}"""
    out = {}
    for f in sorted((DATA / "odds_live").glob("*.json")):
        date = f.stem
        if date < YOSO_SINCE:
            continue
        pp = DATA / "predictions" / f"{date}.json"
        if not pp.exists():
            continue
        preds = json.loads(pp.read_text())["races"]
        odds = _odds_live(date)
        live = live_result.load(date)
        for key, pred in preds.items():
            o, r = odds.get(key), live.get(key)
            if pred.get("version") != "final" or not o or not o.get("o3") or not r or not r.get("combo3t") or not r.get("payout3t"):
                continue
            lv = _entries(date).get(key)
            try:
                vw = race_view.view(pred, date, o, lv if isinstance(lv, dict) else None)
                pl = yoso.make(vw["top3_all"], {f"{a + 1}-{b + 1}-{c + 1}": x for (a, b, c), x in o["o3"].items()}) if vw else []
            except Exception:
                continue
            if not pl:
                continue
            ret = sum(t["yen"] / 100 * r["payout3t"] for t in pl if t["combo"] == r["combo3t"])
            rk0 = _rank_of_vw(vw)
            for t in pl:   # 段ごと(本線・抑え・穴)、ランク×段ごと: {レース: [当たり, 投資, 払戻]}
                for k2 in ("段:" + t["tier"], f"段:{rk0}:{t['tier']}"):
                    a = out.setdefault(k2, {}).setdefault(key + date, [0, 0, 0, 0])
                    a[1] += t["yen"]
                    if t["combo"] == r["combo3t"]:
                        a[0], a[2] = 1, t["yen"] / 100 * r["payout3t"]
            for rk in (_rank_of_vw(vw), "all", "場:" + key.split("-")[0]):
                a = out.setdefault(rk, [0, 0, 0, 0, []])
                a[0] += 1
                a[1] += int(ret > 0)
                a[2] += sum(t["yen"] for t in pl)
                a[3] += ret
                if ret > 0:
                    a[4].append(ret)
    return out


def _yoso_cross_table(rec):
    """ランク×段: そのランクのレースのうち、本線・抑え・穴それぞれで当たった割合と、その段の回収率"""
    def cell(rk, t):
        d = rec.get(f"段:{rk}:{t}" if rk != "all" else f"段:{t}") or {}
        n = (rec.get(rk) or [0])[0]
        if not d or not n:
            return '<td class="sub">-</td>'
        h = sum(v[0] for v in d.values())
        st = sum(v[1] for v in d.values())
        rt = sum(v[2] for v in d.values())
        return f'<td><b>{h / n:.0%}</b><br><span class="sub" style="font-size:11px">回収{rt / st:.0%}</span></td>'
    rows = "".join(f'<tr style="border-top:1px solid var(--bd)"><td style="text-align:left">{"全体" if rk == "all" else rk}</td>'
                   + "".join(cell(rk, t) for t in yoso.TIERS) + '</tr>' for rk in ("S", "A", "B", "C", "all") if rec.get(rk))
    return ('<div style="overflow-x:auto;margin-top:10px"><table style="width:100%;border-collapse:collapse;font-size:13px;text-align:center">'
            '<tr class="sub"><th></th><th>本線で的中</th><th>抑えで的中</th><th>穴で的中</th></tr>' + rows + '</table></div>'
            '<p class="sub" style="margin:6px 0 0">ランクのレースのうち、本線・抑え・穴それぞれで当たった割合。下の小さい数字はその段に置いたお金の回収率。'
            '日がたつほど、ランクごとにどの段で当たりやすいかが見えてきます</p>')


def _yoso_tier_table(rec):
    """本線・抑え・穴のどこで当たったか"""
    med = lambda xs: sorted(xs)[len(xs) // 2] if xs else 0
    n = rec.get("all", [0])[0] or 1
    rows = ""
    for t in yoso.TIERS:
        d = rec.get("段:" + t) or {}
        if not d:
            continue
        hits = [v[2] for v in d.values() if v[0]]
        st = sum(v[1] for v in d.values())
        rows += (f'<tr><td style="text-align:left">{t}</td><td>{len(d)}</td><td>{len(hits)}</td><td>{len(hits) / n:.0%}</td>'
                 f'<td>{med(hits):,.0f}円</td><td>{sum(hits) / st:.0%}</td></tr>')
    return ('<div style="overflow-x:auto;margin-top:10px"><table style="width:100%;border-collapse:collapse;font-size:13px;text-align:right;white-space:nowrap">'
            '<tr class="sub"><th></th><th>買った</th><th>的中</th><th>全体の</th><th>払戻</th><th>回収率</th></tr>' + rows + '</table></div>'
            '<p class="sub" style="margin:6px 0 0">本線・抑え・穴のどこで当たったか。「買った」はその段の目を買ったレース数、'
            '「全体の」は全レースのうちその段で当たった割合、「払戻」は当たった時の払戻の真ん中。回収率はその段に置いたお金に対して</p>')


def _yoso_record_table():
    rec = yoso_record()
    if not rec:
        return '<p class="sub">まだ記録がありません。</p>'
    med = lambda xs: sorted(xs)[len(xs) // 2] if xs else 0
    rows = ""
    for rk in ("S", "A", "B", "C", "all"):
        a = rec.get(rk)
        ref = YOSO_REF.get(rk)
        lab = "全体" if rk == "all" else rk
        if not a:
            rows += f'<tr><td style="text-align:left">{lab}</td><td colspan="4" class="sub">まだなし</td><td class="sub">{f"({ref[0]:.0%})" if ref else ""}</td></tr>'
            continue
        rows += (f'<tr><td style="text-align:left">{lab}</td><td>{a[0]}</td><td>{a[1] / a[0]:.0%}</td><td>{med(a[4]):,.0f}円</td>'
                 f'<td>{a[3] / a[2]:.0%}</td><td class="sub">({ref[0] if ref else 0.44:.0%})</td></tr>')
    return ('<div style="overflow-x:auto"><table style="width:100%;border-collapse:collapse;font-size:13px;text-align:right;white-space:nowrap">'
            '<tr class="sub"><th></th><th>レース</th><th>的中率</th><th>当たり</th><th>回収率</th><th></th></tr>' + rows + '</table></div>'
            '<p class="sub" style="margin:6px 0 0">当たり＝当たった時の払戻の真ん中。( )内は過去データでの的中率の目安。S＝ガチガチ〜C＝混戦</p>'
            + _yoso_cross_table(rec))


def yoso_card(date, info, vw):
    """予想(予算4,000円): 本線・抑え・穴に分けた3連単。オッズが取れるまでは出さない"""
    o3 = (_odds_live(date).get(f'{info["jcd"]}-{info["race"]:02d}') or {}).get("o3") or {}
    if not o3:
        return ('<div class="card"><b>予想（4,000円）</b><p class="sub" style="margin:4px 0 0">'
                'オッズが入ったら、本線・抑え・穴に分けた買い目を出します（締切の約20分前〜）。</p></div>')
    odds = {f"{a + 1}-{b + 1}-{c + 1}": x for (a, b, c), x in o3.items()}
    pl = yoso.make(vw["top3_all"], odds)
    if not pl:
        return ""
    ph = sum(t["p"] for t in pl)
    rows = ""
    for tier in yoso.TIERS:
        ts = [t for t in pl if t["tier"] == tier]
        if not ts:
            continue
        rows += (f'<div style="margin-top:6px"><span class="lab" style="background:{TIER_COLOR[tier]}">{tier}</span> '
                 f'<span class="sub">{sum(t["yen"] for t in ts):,}円・{len(ts)}点</span></div>'
                 + '<div class="g2">' + "".join(f'<div class="cell"><b style="font-size:15px">{t["combo"]}</b> <span class="sub" style="display:inline">{t["yen"]:,}円</span>'
                           f'<span class="sub">{t["odds"]:.1f}倍 → <b style="color:var(--tx)">{t["pay"]:,}円</b></span></div>' for t in ts) + '</div>')
    only = "　本線が抜けて強いので本線だけ。" if all(t["tier"] == "本線" for t in pl) else ""
    rk = _rank_of_vw(vw)
    ref = YOSO_REF[rk]
    refline = (f'<p class="sub" style="margin:6px 0 0">このランク（{rk}）のレースの過去の目安: 的中 約{ref[0]:.0%}・'
               f'当たった時の払戻は真ん中で約{ref[1]:,}円。<a href="/record.html">実績を見る</a></p>')
    return (f'<div class="card"><b>予想（4,000円）</b> <span class="sub">どれかが来る見込み <b style="color:var(--tx)">{ph:.0%}</b>・{len(pl)}点</span>'
            + rows
            + f'<details class="help"><summary>？ 配分の考え方・過去の目安</summary><p>{vw["at"]}時点のオッズで、どの目が当たっても4,000円以上戻る配分（トリガミなし）。{only}'
              'オッズは締切まで動くので目安です。本命以外の頭も押さえる配分で、過去のレースでの的中率は約44%。</p>' + refline + '</details></div>')


def race_view_of(date, info, pred):
    key = f'{info["jcd"]}-{info["race"]:02d}'
    live = _entries(date).get(key)
    try:
        return race_view.view(pred, date, _odds_live(date).get(key), live if isinstance(live, dict) else None)
    except Exception as e:
        print(f"当てる予想を作れませんでした({key}): {e!r}")
        return None


def scen_card(v):
    """展開ごとの予想(勝ちそうな艇ごとに、その時の2着・3着の候補)"""
    if not v or not v.get("scen"):
        return ""
    out = ""
    for x in v["scen"]:
        sec = "・".join(f'{w}号艇<span class="sub">{_pct(q)}</span>' for w, q in x["sec"])
        thr = "・".join(f'{w}号艇<span class="sub">{_pct(q)}</span>' for w, q in x["thr"])
        out += (f'<div class="boat scn">{chip(x["head"])}<div style="flex:1;min-width:0"><div><b>{html.escape(x["name"])}</b> '
                f'<b style="color:var(--red)">{_pct(x["p"])}</b></div><span class="scbar"><i style="width:{min(100, x["p"] * 100):.0f}%"></i></span>'
                f'<div class="sub">2着 {sec}</div><div class="sub">3着 {thr}</div></div></div>')
    return ('<h2>展開ごとの予想</h2><div class="card"><p class="sub" style="margin:0 0 6px">勝ちそうな艇の順に、その展開になる確率と、'
            'その時に2着・3着へ来やすい艇(その展開になった時の確率)。</p>' + out + '</div>')


def view_card(date, info, pred):
    """当てる予想: 艇ごとの1着・2着・3着の確率と、普段の力との比べ(🔥熱い・🧊冷たい)"""
    v = race_view_of(date, info, pred)
    if not v:
        return ""
    rows = ""
    for b in v["boats"]:
        heat = ' <b style="color:var(--red)">🔥熱い</b>' if b["heat"] > 0 else (' <b style="color:var(--ac)">🧊冷たい</b>' if b["heat"] < 0 else "")
        why = "・".join(b["good"]) + (("｜" if b["good"] else "") + "・".join(b["bad"]) if b["bad"] else "")
        rl = "".join(f'<span class="lab" style="background:{ROLE_COLOR[r]};font-size:11px;padding:1px 6px;margin-left:4px">{r}</span>'
                     for r in b["roles"])
        rows += (f'<div class="boat">{chip(b["waku"])}<div style="flex:1;min-width:0">'
                 f'<div><b>{html.escape(b["name"])}</b>{heat}{rl}</div>'
                 f'<div class="sub">1着 <b style="color:var(--tx)">{_pct(b["p1"])}</b>・2着 {_pct(b["p2"])}・3着 {_pct(b["p3"])}'
                 f'　<span style="white-space:nowrap">普段 {b["course"]}コースで1着{_pct(b["base1"])}・2着以内{_pct(b["base2"])}</span></div>'
                 + (f'<div class="sub" style="font-size:11px">{html.escape(why)}</div>' if why else "") + '</div></div>')
    t2 = " ".join(f'<span style="white-space:nowrap">{c} <span class="sub">{_pct(p)}</span></span>' for c, p in v["top2"])
    t3 = " ".join(f'<span style="white-space:nowrap">{c} <span class="sub">{_pct(p)}</span></span>' for c, p in v["top3"])
    src = (f'情報部の予想と、{v["at"]}時点のオッズ(市場)を混ぜた確率' if v["src"] == "混ぜた"
           else "情報部の予想だけの確率(締切の約25分前からオッズを混ぜます)")
    return (f'<h2>当てる予想</h2><div class="card"><p class="sub" style="margin:0 0 6px">{src}。'
            '🔥＝普段のそのコースの成績より今日は2着以内に来やすい、🧊＝来にくい。'
            '頭あり＝1着20%以上、2着が熱い＝2着25%以上、3着押さえ＝3着25%以上で1・2着は薄い。</p>' + rows
            + f'<div style="margin-top:8px"><b>2連単</b> {t2}</div><div style="margin-top:4px"><b>3連単</b> {t3}</div></div>')


NUDGE = '<script>fetch("/api/nudge",{method:"POST",keepalive:true}).catch(()=>{})</script>'
NUDGE_UPDATE = '<script>fetch("/api/nudge-update",{method:"POST",keepalive:true}).catch(()=>{})</script>'


def locked_body():
    return ('<div class="card lock"><b>展示の進入が出たら公開します</b><br>'
            '<span class="sub">締切の約20分前に更新されます</span></div>' + NUDGE)


def slit_page(date, info, pred, races, result_ready=False):
    v = VENUES[info["jcd"]]
    base = f'{info["race"]:02d}'
    locked = not (pred and pred.get("version") == "final")
    if locked:
        content = locked_body()
    else:
        sc = pred["scene"]
        waku = [b["waku"] for b in pred["boats"]]
        tags = {int(k): x for k, x in sc["tags"].items()}
        order = sorted(range(6), key=lambda k: pred["st"][k])
        rank = "".join(f'<div class="boat">{chip(pred["boats"][k]["waku"])}<div><b>{i + 1}番手</b> '
                       f'<span class="sub">{html.escape(pred["boats"][k]["name"])}・{pred["boats"][k]["course"]}コース'
                       f'{"・" + tags[k] if k in tags else ""}{"・F" + str(pred["fcnt"][k]) + "持ち" if pred["fcnt"][k] else ""}</span></div></div>'
                       for i, k in enumerate(order))
        content = (slit_svg(pred["st"], waku, tags, sc["late"])
                   + '<p class="sub">右ほどスタートが速い予想。選手ごとのコース別STとF持ちから予想しています。</p>'
                   + f'<h2>スリットの並び</h2><div class="card">{rank}</div>')
    body = race_head(date, v, info, "slit", locked, base, result_ready) + content + ad() + rnav(date, info["jcd"], info["race"], races, "-slit")
    return page(f"{v}{info['race']}R スタートスリット予想 {jp(date)}", body, f"{v}{info['race']}Rのスタートスリット隊形予想",
                f"/{date}/{info['jcd']}/{base}-slit.html")


def _scenarios_html(pred):
    """展開シナリオ集: 起こりうる勝ち方ごとの図・文章・買い目の形と、全艇の勝ち方。
    一番起こりやすいシナリオだけ開いた状態で見せて、残りは折りたたむ(ページが長くなりすぎないように)"""
    sc = pred.get("scenarios")
    if not sc or not sc.get("list"):
        return ""
    waku = [b["waku"] for b in pred["boats"]]

    def card(i, s):
        scene = dict(s["scene"], roles={int(k): v for k, v in s["scene"]["roles"].items()})
        try:
            svg = turn_svg(scene, waku)
        except Exception:
            svg = ""   # ボートが重なって描けない配置のときは図なしで出す
        return (f'<div class="card"><b>シナリオ{i}　{waku[s["w"]]}の{s["m"]}</b> '
                f'<span class="sub">（起こる確率 {s["prob"]:.0%}）</span>{svg}'
                f'<p style="margin:6px 0">{html.escape("。".join(s["lines"]))}。</p>'
                f'<p class="sub" style="margin:0">買い目の形 <b style="color:var(--tx);font-size:16px">{s["combo"]}</b></p></div>')

    first, rest = sc["list"][0], sc["list"][1:]
    cards = card(1, first)
    if rest:
        rest_html = "".join(card(i, s) for i, s in enumerate(rest, 2))
        cards += f'<details><summary class="sub" style="padding:10px 4px">他{len(rest)}通りのシナリオを見る</summary>{rest_html}</details>'
    heads = "".join(
        f'<div class="boat">{chip(waku[h["w"]])}<div><b>{h["m"]}</b>が本線 <span class="sub">勝つ確率 {h["prob"]:.0%}</span></div></div>'
        for h in sorted(sc["heads"], key=lambda h: -h["prob"]))
    return (f'<h2>展開シナリオ</h2><p class="sub">起こりうる勝ち方を確率の高い順に並べています。'
            f'2・3着は、その勝ち方になったときに残りやすい艇です。決まり手は4種類(逃げ・まくり・差し・まくり差し)で区別しています。</p>'
            f'{cards}<h2>全艇、頭ならこう勝つ</h2><div class="card">{heads}</div>')


def turn_page(date, info, pred, races, result_ready=False):
    v = VENUES[info["jcd"]]
    base = f'{info["race"]:02d}'
    locked = not (pred and pred.get("version") == "final")
    if locked:
        content = locked_body()
    else:
        sc = pred["scene"]
        sc2 = dict(sc, roles={int(k): x for k, x in sc["roles"].items()}, tags={int(k): x for k, x in sc["tags"].items()})
        waku = [b["waku"] for b in pred["boats"]]
        _live = _entries(date).get(f'{info["jcd"]}-{info["race"]:02d}')
        _vw = race_view_of(date, info, pred)
        notes = story.boat_notes(pred, _vw, _live if isinstance(_live, dict) else None, sc["lines"])
        lines = "".join(f'<div class="boat">{chip(b["waku"])}<div><a class="sub" href="/racer/{html.escape(str(b.get("toban", "")))}" style="color:var(--ac)">{html.escape(b["name"])}</a><br>'
                        f'{html.escape(notes.get(k) or sc["lines"].get(str(k), "展開待ち"))}</div></div>' for k, b in enumerate(pred["boats"]))
        tags = {int(k): x for k, x in sc["tags"].items()}
        content = (scen_card(_vw)
                   + '<h2>スタートと1マーク</h2><div class="card">'
                   + slit_svg(pred["st"], waku, tags, sc["late"])
                   + '<p class="sub" style="margin:4px 0 8px">スタートの隊形の予想（右ほど速い）。</p>'
                   + turn_svg(sc2, waku) + f'<div style="margin-top:6px">{labels(pred)}</div></div>'
                   + '<details class="help"><summary>もっと詳しく（各艇の動き・展開シナリオ）</summary>'
                   + f'<h2>各艇の展開</h2><div class="card">{lines}</div>' + _trifecta_card(pred) + _scenarios_html(pred) + '</details>')
    body = race_head(date, v, info, "turn", locked, base, result_ready) + content + ad() + rnav(date, info["jcd"], info["race"], races, "-turn")
    return page(f"{v}{info['race']}R 展開予想 {jp(date)}", body, f"{v}{info['race']}Rの展開予想。勝ち方ごとの確率と2着・3着、スタート隊形と1マーク",
                f"/{date}/{info['jcd']}/{base}-turn.html")


def _verdict_card(pred, by_waku):
    """展開予想の答え合わせ。順位を予想したわけではないので「的中/ハズレ」ではなく
    「仕掛け成功/不発」のように、あくまで仕掛け・展開の当たり外れとして書く。"""
    sc, boats = pred["scene"], pred["boats"]

    def rank_of(k):
        return by_waku.get(boats[k]["waku"])

    rows = []
    for k in sc.get("head", []):
        ok = rank_of(k) == "01"
        rows.append((boats[k]["waku"], "頭注目", "仕掛け成功！" if ok else "不発", ok))
    for k in sc.get("ren", []):
        ok = rank_of(k) in ("01", "02", "03")
        rows.append((boats[k]["waku"], "連絡み注目", "連絡み成功" if ok else "絡めず", ok))
    for k in sc.get("bad", []):
        ok = rank_of(k) != "01"
        rows.append((boats[k]["waku"], "展開不向き", "想定通り" if ok else "番狂わせ", ok))
    if not rows:
        return ""
    items = "".join(
        f'<div class="boat vrow {"vok" if ok else "vng"}">{chip(w)}<div><b>{lab}</b><br>'
        f'<span class="sub" style="color:{"var(--green)" if ok else "var(--red)"}">{txt}</span></div></div>'
        for w, lab, txt, ok in rows)
    return f'<h2>展開予想の答え合わせ</h2><div class="card">{items}</div>'


def _popularity(date, key, kind, combo):
    """その組の人気(オッズの低い順)。確定オッズがあればそれ、無ければ締切前に取ったオッズ。(人気, 何のオッズか)"""
    try:
        fin = json.loads((DATA / "odds_final" / f"{date}.json").read_text()).get(key) if (DATA / "odds_final" / f"{date}.json").exists() else None
    except Exception:
        fin = None
    order = bet_mod.ODDS_ORDER if kind == "3t" else bet_mod.ODDS2_ORDER
    src, vals = None, None
    if fin and fin.get(f"o{kind[0]}"):
        v = fin[f"o{kind[0]}"]
        vals, src = (json.loads(v) if isinstance(v, str) else v), "確定オッズ"
    else:
        lv = _odds_live(date).get(key)
        if lv and lv.get(f"o{kind[0]}"):
            d = lv[f"o{kind[0]}"]
            vals, src = [d.get(c) for c in order], "締切前のオッズ"
    if not vals:
        return None, None
    want = tuple(int(x) - 1 for x in combo.split("-"))
    od = {c: v for c, v in zip(order, vals) if v}
    if want not in od:
        return None, None
    return 1 + sum(1 for v in od.values() if v < od[want]), src


def odds_page(date, info, pred, races, result_ready=False):
    """オッズタブ: 購入係が締切25分前〜2分前に約2分ごとに取ったオッズ(2連単の表・3連単の上位)と、予想の確率"""
    v = VENUES[info["jcd"]]
    base = f'{info["race"]:02d}'
    key = f'{info["jcd"]}-{base}'
    locked = not (pred and pred.get("version") == "final")
    od = _odds_live(date).get(key)
    vw = None if locked or not od else race_view_of(date, info, pred)
    if not od or not vw:
        content = ('<div class="card lock"><b>オッズは締切の約25分前から表示します</b><br>'
                   '<span class="sub">展示のあと、約2分ごとに取り込みます</span></div>')
    else:
        o2, o3 = od.get("o2") or {}, od.get("o3") or {}
        p2 = vw.get("all2") or {}

        def mark(p, o):
            e = p * o * flex.drift2(p * o)   # 最後に下がる分を割り引いた見込み
            return e >= 1.1
        def sq(w):
            return f'<span class="oc" style="background:{BC[w - 1]};color:{TC[w - 1]}">{w}</span>'

        def cell(o, hot):
            return f'<span class="ov{" hot" if hot else ""}">{o:.1f}</span>' if o else '<span class="ov">-</span>'
        # 2連単: 公式と同じく、1着の艇ごとの列に、2着の艇とオッズを並べる
        cols2 = ""
        for i in range(1, 7):
            rows_ = "".join(f'<div class="orow">{sq(j)}{cell(o2.get((i - 1, j - 1)), o2.get((i - 1, j - 1)) and mark(p2.get(f"{i}-{j}", 0), o2.get((i - 1, j - 1))))}</div>'
                            for j in range(1, 7) if j != i)
            cols2 += f'<div class="ocol"><div class="ohead" style="background:{BC[i - 1]};color:{TC[i - 1]}">{i}</div>{rows_}</div>'
        # 3連単: 1着の艇ごとに開く。中は2着ごとのまとまりに、3着の艇とオッズ(公式の列と同じ並び)
        p3 = dict(vw.get("top3_all") or [])
        fav = max(vw["boats"], key=lambda b: b["p1"])["waku"]
        sec3 = ""
        for i in range(1, 7):
            grp = ""
            for j in range(1, 7):
                if j == i:
                    continue
                cells = "".join(f'<div class="orow">{sq(k)}{cell(o3.get((i - 1, j - 1, k - 1)), o3.get((i - 1, j - 1, k - 1)) and mark(p3.get(f"{i}-{j}-{k}", 0), o3.get((i - 1, j - 1, k - 1))))}</div>'
                                for k in range(1, 7) if k not in (i, j))
                grp += f'<div class="ocol"><div class="ohead" style="background:{BC[j - 1]};color:{TC[j - 1]}">{j}</div>{cells}</div>'
            sec3 += (f'<details class="o3"{" open" if i == fav else ""}><summary>{sq(i)} が1着 <span class="sub">（列＝2着の艇）</span></summary>'
                     f'<div class="ogrid" style="grid-template-columns:repeat(5,1fr)">{grp}</div></details>')
        t3 = ""
        p_top = max([p for _, p in vw.get("top3_20") or []] or [1])
        for n_, (c, p) in enumerate(vw.get("top3_20") or []):
            o = o3.get(tuple(int(x) - 1 for x in c.split("-")))
            if not o:
                continue
            md = f'<span class="rk3">{n_ + 1}</span>' if ENT and n_ < 3 else ""
            t3 += (f'<div class="boat t3r" style="padding:6px 0"><b style="width:70px">{md}{c}</b><span class="sub" style="width:48px">{_pct(p)}</span>'
                   f'<span class="pbar"><i style="width:{p / p_top * 100:.0f}%"></i></span>'
                   f'<b style="margin-left:auto">{o:.1f}倍</b>' + (' <span class="ok" style="margin-left:6px">割安</span>' if mark(p, o) else '') + '</div>')
        content = (f'<p class="sub" style="margin:6px 0">{od.get("t", "")}時点のオッズ。締切の約2分前まで、約2分ごとに更新します（締切までに変わります）。緑＝割安</p>'
                   '<div class="otabs"><input type="radio" name="ot" id="ot3" checked><label for="ot3">3連単</label>'
                   '<input type="radio" name="ot" id="ot2"><label for="ot2">2連単</label>'
                   f'<div class="op op3"><p class="sub" style="margin:6px 0 4px">1着の艇を選ぶと開きます(列＝2着の艇、中＝3着の艇)</p><div class="card" style="padding:4px 8px;margin-top:0">{sec3}</div></div>'
                   f'<div class="op op2"><p class="sub" style="margin:6px 0 4px">列＝1着の艇、中＝2着の艇</p><div class="card" style="padding:8px;margin-top:0"><div class="ogrid">{cols2}</div></div></div></div>'
                   '<h2>予想の上位 <span class="sub">確率が高い順の3連単</span></h2>'
                   f'<div class="card" style="padding:2px 12px">{t3}</div>'
                   '<details class="help"><summary>？ 割安の印について</summary><p>予想の確率×オッズが、締切直前に下がりやすい分を割り引いても1.1以上ある目に付けています。'
                   '当たりやすさではなく、オッズに対してお得かどうかの目安です。</p></details>')
    body = race_head(date, v, info, "odds", locked, base, result_ready) + content + ad() + rnav(date, info["jcd"], info["race"], races, "-odds")
    return page(f"{v}{info['race']}R オッズ {jp(date)}", body, f"{v}{info['race']}Rの2連単・3連単オッズと予想の確率",
                f"/{date}/{info['jcd']}/{base}-odds.html")


def result_page(date, info, pred, races, result, boats=None):
    v = VENUES[info["jcd"]]
    base = f'{info["race"]:02d}'
    key = f'{info["jcd"]}-{base}'
    locked = not (pred and pred.get("version") == "final")
    if result is None:
        content = ('<div class="card lock"><b>結果はまだ発表されていません</b><br>'
                   '<span class="sub">レース終了後、しばらくしてから反映されます</span></div>')
    else:
        by_waku, kimarite = result["by_waku"], result["kimarite"]
        det = result.get("det") or {}
        who = {int(b["waku"]): b for b in (boats or [])}
        crs = {b["waku"]: i + 1 for i, b in enumerate(pred["boats"])} if pred else {}
        order = sorted(by_waku.items(), key=lambda kv: kv[1])

        def nm(w):
            return html.escape(str(who.get(w, {}).get("name", "")).replace("\u3000", " "))

        def stv(w):
            x = det.get(w, {}).get("st")
            if x is None or (isinstance(x, float) and x != x):
                return ""
            try:
                return f"{float(x):.2f}".lstrip("0")
            except (TypeError, ValueError):
                return html.escape(str(x))   # F・Lなど

        def crs_of(w):
            c = det.get(w, {}).get("course")
            return int(c) if isinstance(c, (int, float)) and c == c else crs.get(w)
        podium = ""
        for w, r in order[:3]:
            tb = who.get(w, {}).get("toban")
            face = (f'<img class="face" src="https://www.boatrace.jp/racerphoto/{tb}.jpg" loading="lazy" alt="" '
                    'onerror="this.style.visibility=\'hidden\'">') if tb else ""
            meta = "・".join(x for x in (f"{crs_of(w)}コース" if crs_of(w) else "", f"ST {stv(w)}" if stv(w) else "") if x)
            ri = int(r) if str(r).isdigit() else 0
            lab_r = f"{ri}着" if ri else html.escape(str(r))
            podium += (f'<div class="boat pod pod{ri}" style="align-items:center"><b style="width:34px;font-size:18px">{lab_r}</b>{chip(w)}{face}'
                       f'<div style="min-width:0"><b>{nm(w)}</b><br><span class="sub">{meta}</span></div></div>')
        rest = "".join(f'<tr><td>{int(r) if str(r).isdigit() else html.escape(str(r))}</td><td>{chip(w)}</td><td style="text-align:left">{nm(w)}</td>'
                       f'<td>{crs_of(w) or ""}</td><td>{stv(w)}</td></tr>' for w, r in order)
        pays = ""
        for kind, lab in (("3t", "3連単"), ("2t", "2連単")):
            c, y = result.get(f"combo{kind}"), result.get(f"payout{kind}")
            if c and y is not None and not pd.isna(y):
                pop, src = _popularity(date, key, kind, c)
                pays += (f'<div class="boat" style="padding:6px 0"><b style="width:56px">{lab}</b><b>{html.escape(c)}</b>'
                         f'<span style="margin-left:auto"><b>{int(y):,}円</b>' + (f' <span class="sub">{pop}番人気</span>' if pop else "") + '</span>'
                         + ('<span class="manshu">万舟</span>' if ENT and kind == "3t" and y >= 10000 else "") + '</div>')
        src_note = '<p class="sub" style="margin:4px 0 0">人気は確定オッズ(無ければ締切前のオッズ)で数えたもの。進入・STは公式の成績ファイルが出てから入ります。</p>'
        st_note = "" if any(stv(w) for w, _ in order) else ""
        win = ""
        if ENT and pred and not locked and isinstance(result.get("combo3t"), str):
            try:
                lab, ok = _judge(race_view_of(date, info, pred), result)
            except Exception:
                lab, ok = "", False
            pay3 = result.get("payout3t")
            pay3 = f'{int(pay3):,}円' if isinstance(pay3, (int, float)) and pay3 == pay3 else ""
            if ok and lab.startswith("3連単"):
                win = (f'<div class="win"><div class="wh">的中速報　道場の予想が的中しました</div><div class="wb"><span class="s">3連単 {result["combo3t"]}<br>おすすめ5点</span>'
                       f'<b><small>100円 →</small>{pay3}</b></div></div>')
            elif ok:
                win = f'<div class="lose" style="color:var(--green);border-color:var(--green)">{lab}（3連単 {result["combo3t"]} {pay3}）</div>'
            else:
                win = f'<div class="lose">今回の予想は外れ（3連単 {result["combo3t"]} {pay3}）</div>'
        rc = ""
        if pred and not locked:
            try:
                _rv = race_view_of(date, info, pred)
                _jd = _judge(_rv, result) if isinstance(result.get("combo3t"), str) else None
                rc = story.recap(pred, _rv, result, _jd)
            except Exception as e:
                print(f"振り返りを作れませんでした({key}): {e!r}")
        win += (f'<div class="card"><b>レースの振り返り</b><p style="margin:6px 0 0;font-size:14px;line-height:1.7">{html.escape(rc)}</p></div>' if rc else "")
        content = win + (f'<h2>結果（決まり手：{html.escape(kimarite) or "―"}）</h2><div class="card">{podium}</div>'
                   + (f'<div class="card"><b>払戻</b>{pays}{src_note}</div>' if pays else "")
                   + '<div class="card"><b>着順</b><div style="overflow-x:auto"><table style="width:100%;border-collapse:collapse;font-size:13.5px;text-align:center;margin-top:6px">'
                     '<tr class="sub"><th>着</th><th>艇</th><th style="text-align:left">選手</th><th>進入</th><th>ST</th></tr>' + rest + '</table></div></div>')
        if pred and not locked:
            content += _verdict_card(pred, by_waku)
    body = race_head(date, v, info, "result", locked, base, result is not None) + content + ad() \
        + rnav(date, info["jcd"], info["race"], races, "-result")
    return page(f"{v}{info['race']}R 結果 {jp(date)}", body, f"{v}{info['race']}Rの結果・払戻と展開予想の答え合わせ",
                f"/{date}/{info['jcd']}/{base}-result.html")


def _trifecta_card(pred):
    tri = pred["scene"].get("trifecta")
    if not tri:
        return ""
    waku = [b["waku"] for b in pred["boats"]]
    i1, j1, k1, p1 = tri[0]
    arrow = '<span class="tri-ar">→</span>'
    chips = arrow.join(f'<span class="tri-chip">{waku[x]}</span>' for x in (i1, j1, k1))
    main = f'<div class="tri-main">{chips}<span class="tri-pct">{p1 * 100:.1f}%</span></div>'
    sub = "".join(f'<div class="tri-subrow">{waku[i]}-{waku[j]}-{waku[k]} <span class="sub">{p * 100:.1f}%</span></div>'
                  for i, j, k, p in tri[1:])
    return (f'<h2>本命シナリオ</h2><div class="card trifecta">{main}{sub}'
            f'<p class="sub" style="margin-top:8px">展開予想から機械的に導いた参考の着順です。的中や払戻を保証するものではありません。</p></div>')


def plans_of(bet):
    """保存された買い目を {買い方: 内容} に。5通り化する前の形式(6点1通り)は「バランス」として扱う"""
    if not bet:
        return {}
    return bet["plans"] if "plans" in bet else {"balance": bet}


def settle(plan, result):
    """買い方1つ分の収支。(投資, 払戻) / 見送り・結果待ちはNone。払戻は100円あたりの配当×口数。
    2連単の買い方(bet="2t")は2連単の結果で精算する"""
    if not plan or plan.get("skip") or not result:
        return None
    gone = returned_boats(result)
    keep = [t for t in plan["tickets"] if not gone & {int(x) for x in t["combo"].split("-")}]
    refund = sum(t["units"] for t in plan["tickets"]) * 100 - sum(t["units"] for t in keep) * 100
    ret = 0
    for kind in {t.get("bet", plan.get("bet", "3t")) for t in keep}:   # 買い目ごとに券種が違うプランもある
        combo, pay = result.get(f"combo{kind}"), result.get(f"payout{kind}")
        if not combo or pay is None or pd.isna(pay):
            return None
        ret += sum(t["units"] * int(pay) for t in keep
                   if t.get("bet", plan.get("bet", "3t")) == kind and t["combo"] == combo)
    return plan["stake"] - refund, ret   # 返還された目は、買わなかったのと同じ扱い(投資から引く)


RETURN_MARKS = ("F", "L", "K", "欠")   # フライング・出遅れ・欠場 → その艇を含む舟券は返還


def returned_boats(result):
    """返還になった艇の枠番の集合(フライング・出遅れ・欠場。結果に名前が無い艇も欠場とみなす)"""
    bw = result.get("by_waku") or {}
    out = {int(w) for w, r in bw.items() if str(r).strip().startswith(RETURN_MARKS)}
    if len(bw) >= 3 and not result.get("partial"):   # 配当だけ先に取った結果(1〜3着だけ)は、名前の無い艇を欠場とみなさない
        out |= {w for w in range(1, 7) if w not in {int(x) for x in bw}}
    return out


TRIAL_NOTE = ('<div class="card" style="border:2px dashed var(--hot)"><b style="color:var(--hot)">試験運用中</b>'
              '<br><span class="sub" style="color:var(--tx)">買い目モデルを検証するために、試験的に公開しています。'
              '成績はまだ検証中で、回収を保証するものではありません。参考程度にご覧ください。</span></div>')
SKIP_TEXT = {"balance": "的中確率30%以上で期待回収率100%を超える組み合わせがありませんでした",
             "in_hit": "1コース頭で期待回収率80%以上の組み合わせがありませんでした",
             "in_ev": "1コース頭で的中確率15%以上の組み合わせがありませんでした",
             "out_hit": "1コース以外の頭で期待回収率70%以上の組み合わせがありませんでした",
             "out_ana": f"1コース以外が頭で{bet_mod.ANA_ODDS}倍以上の目がありませんでした",
             "e2_top1": "展示の進入が枠なりでなく、頭注目が1以外のレースだけ買います",
             "pick2": f"1コース1着確率{bet_mod.PICK2_NIGE_MAX:.0%}未満の厳選レースのみ対象。本命・次点の"
                      f"どちらかでもオッズ{bet_mod.PICK2_MIN_ODDS}〜{bet_mod.PICK2_MAX_ODDS}倍の目が無ければ見送り",
             "pickin": f"1コース1着確率{bet_mod.PICKIN_NIGE_MIN:.0%}以上のレースのみ対象。2連単の確率1位が"
                       f"オッズ{bet_mod.PICKIN_MIN_ODDS}倍未満なら見送り",
             "pick2tan": f"1コース以外の本命・次点の2連単の確率1位が{bet_mod.PICK2TAN_PROB_MIN:.0%}以上の時だけ"
                         "買います",
             "pick6a": "A級が6コースだけで、1〜5コースが全員B級のレースのみ対象",
             "pick21t": f"2コースの予想スタートが1コースより{bet_mod.PICK21_ST_GAP}秒以上速いレースのみ対象",
             "pick21": f"2コースの予想スタートが1コースより{bet_mod.PICK21_ST_GAP}秒以上速いレースのみ対象",
             "pickura": "B級インのレースで、実績だけの予想が市場の1着確率の"
                        f"{bet_mod.PICKURA_RATIO}倍以上・{bet_mod.PICKURA_MIN_P:.0%}以上と見る他艇がいる時だけ買います",
             "pickbinc": f"B級インの条件に加えて、風速{bet_mod.PICKBIN_CALM_WIND}m以下で、他の艇の市場の1着確率が全部"
                         f"{bet_mod.PICKBINX_RIVAL_MAX:.0%}未満のレースのみ対象",
             "pickbint": f"B級インの条件に加えて、風速{bet_mod.PICKBIN_CALM_WIND}m以下で、1コースの展示タイムが一番速いレースのみ対象",
             "pickbinx": f"B級インの条件に加えて、他の艇の市場の1着確率が全部{bet_mod.PICKBINX_RIVAL_MAX:.0%}未満で、"
                         "1コースの予想スタートが一番速いレースのみ対象",
             "pickbin": f"1コースが本物のB級(勝率{bet_mod.PICKBIN_FAKE_WIN}未満・直近でA級なし・F持ちでない)で、"
                        f"1コース1着確率{bet_mod.PICKBIN_HP_MIN:.0%}以上のレースのみ対象"}


def _safe_plan_card(name, pl, result):
    """1プランのカードが作れなくても、サイト全体の更新は止めない"""
    try:
        return _plan_card(name, pl, result)
    except Exception as e:
        print(f"買い目カードを作れませんでした({name}): {e!r}")
        return ""


def _plan_card(name, pl, result):
    title = f'<h2>{bet_mod.PLANS.get(name, name)}</h2>'
    if pl.get("skip"):
        return title + f'<div class="card"><b>見送り</b><br><span class="sub">{SKIP_TEXT.get(name, "条件に合う買い目がありませんでした")}</span></div>'
    if pl.get("bet") == "2t":
        chips = "".join(f'<span class="tri-chip">{html.escape(t["combo"])}</span>' for t in pl["tickets"])
        form = f'<div class="tri-main"><span class="sub" style="font-size:14px">2連単</span>{chips}</div>'
    elif pl.get("himo"):
        himo = "".join(str(x) for x in pl["himo"])
        form = (f'<div class="tri-main"><span class="tri-chip">{pl["head"]}</span><span class="tri-ar">→</span>'
                f'<span class="tri-chip">{himo}</span><span class="tri-ar">→</span><span class="tri-chip">{himo}</span></div>')
    else:
        form = f'<div class="tri-main" style="font-size:20px">{len(pl["tickets"])}点</div>'
    evt = f'・期待回収率 {pl["ev"]:.0%}' if pl.get("ev") is not None else ""
    hitp = f'・的中確率 {pl["hit"]:.0%}' if pl.get("hit") is not None else ""
    head = (f'<div class="card trifecta">{form}<p class="sub">投資 {pl["stake"]:,}円{hitp}{evt}</p></div>')
    scen = f'<p style="margin:6px 2px">{html.escape(pl["scenario"])}</p>' if pl.get("scenario") else ""
    rows = "".join(
        f'<div class="boat"><div style="flex:1"><b>{t["combo"]}</b>' + (f' <span class="sub">({t["role"]})</span>' if t.get("role") else "")
        + f' <span class="sub">× {t["units"]}口（{t["units"] * 100:,}円）</span><br>'
        f'<span class="sub">' + (f'オッズ {t["odds"]:.1f}・確率 {t["prob"]:.1%}・期待値 {t["prob"] * t["odds"]:.2f}' if t.get("odds") and t.get("prob") is not None
                                 else (f'オッズ {t["odds"]:.1f}' if t.get("odds") else (f'確率 {t["prob"]:.1%}' if t.get("prob") is not None else ""))) + '</span></div></div>'
        for t in pl["tickets"])
    out = title + head + scen + f'<details class="card"><summary class="sub">買い目 {len(pl["tickets"])}点を見る</summary>{rows}</details>'
    st = settle(pl, result)
    if st:
        stake, ret = st
        col = "var(--green)" if ret >= stake else "var(--red)"
        out += (f'<div class="card"><span style="color:{col};font-weight:700">{"的中" if ret else "不的中"}　'
                f'払戻 {ret:,}円 / 投資 {stake:,}円（{ret - stake:+,}円）</span></div>')
    return out


def _org_race_html(date, pred, result, bet, key=None):
    """レースごとの組織の判断: 決裁者が採用した提案・上がってきた提案(箱・自信度・採用)・結果"""
    plans = {n: pl for n, pl in plans_of(bet).items()
             if not (n in bet_mod.OPS_PLANS + bet_mod.SHADOW_PLANS and pl.get("logic") != bet_mod.OPS_LOGIC)}
    if key:   # 記録と同じく、45秒前のオッズで作り直した買い目で判断する(決裁者A r2)
        plans = _kessai_plans(date, key, pred, bet, {n: pl for n, pl in plans.items() if not pl.get("skip")})
    props = org_tree.proposals(plans, pred)
    for pr in props:
        pr["conf"] = org_tree.conf_of(pr, conf_for(date))
        sp = settle(dict(tickets=pr["tickets"], stake=pr["stake"], bet=pr["bet"]), result) if result else None
        pr["ret"] = sp[1] if sp else None
        pr["paid"] = sp[0] if sp else pr["stake"]   # 返還分を引いた投資
    picked = {(c["leaf"], c["head"]) for c in org_tree.decide(props, conf_for(date), adopt=org_tree.adopt_for(date))}
    w2c = {b["waku"]: i + 1 for i, b in enumerate(pred["boats"])}

    def path(pr):
        g = ".".join(pr["leaf"].split(".")[:2])
        tags = "・".join(org_tree.TAG_LABEL[t.split(".")[-1]] for t in pr["tags"])
        return (f'{org_tree.NODES[g]} ＞ {ALL_PLAN_LABELS.get(pr["plan"], pr["plan"])}' + (f' ＞ {tags}' if tags else ""))

    def hit_combo(kind):
        return (result or {}).get(f"combo{kind}")

    def row(pr, big=False):
        hc = hit_combo(pr["bet"])
        tk = " ".join(f'<span style="white-space:nowrap{";color:var(--green);font-weight:700" if t["combo"] == hc else ""}">{t["combo"]} {t["units"] * 100:,}円</span>'
                      for t in pr["tickets"])
        ad = (pr["leaf"], pr["head"]) in picked
        badge = (f'<span class="lab" style="background:{"#7A5AE0" if ad else "#9aa0a8"}">{"採用" if ad else "不採用"}</span>')
        res = ""
        if pr["ret"] is not None:
            col = "var(--green)" if pr["ret"] >= pr["paid"] else "var(--red)"
            word = "返還" if pr["paid"] == 0 else ("的中" if pr["ret"] else "外れ")
            res = f'<b style="color:{col}">{word} {round(pr["ret"] - pr["paid"]):+,}円</b>'
        cc = "var(--green)" if pr["conf"] >= org_tree.adopt_for(date) else "var(--sub)"
        return (f'<div class="boat">{chip(pr["head"])}<div style="flex:1;min-width:0">'
                f'<div style="display:flex;justify-content:space-between;gap:6px"><span>{badge}<b>{pr["head"]}号艇頭</b> '
                f'<span class="sub">{w2c.get(pr["head"])}コース</span></span>{res}</div>'
                f'<span class="sub">{path(pr)}</span><br>'
                f'<span class="sub">自信度 <b style="color:{cc}">{pr["conf"]:.0%}</b>・{pr["stake"]:,}円・{"2連単" if pr["bet"] == "2t" else "3連単"}</span>'
                + (f'<details><summary class="sub">買い目{len(pr["tickets"])}点</summary><span class="sub">{tk}</span></details>' if not big else f'<div class="sub">{tk}</div>')
                + '</div></div>')
    chosen = [pr for pr in props if (pr["leaf"], pr["head"]) in picked]
    if chosen:
        st = sum(c["paid"] for c in chosen)
        tot = ""
        if all(c["ret"] is not None for c in chosen):
            ret = round(sum(c["ret"] for c in chosen))
            tot = f'<p style="margin:6px 0 0"><b style="color:{"var(--green)" if ret >= st else "var(--red)"}">採用分 払戻 {ret:,}円 / 投資 {st:,}円（{ret - st:+,}円）</b></p>'
        head = (f'<div class="card" style="border:2px solid #7A5AE0"><b>最終決裁者の判断: {len(chosen)}件採用</b>'
                + "".join(row(c, True) for c in sorted(chosen, key=lambda c: -c["conf"])) + tot + '</div>')
    else:
        why = "提案がありません" if not props else f"自信度{org_tree.adopt_for(date):.0%}以上の提案がありません"
        head = f'<div class="card" style="border:2px solid #7A5AE0"><b>最終決裁者の判断: 見送り</b><br><span class="sub">{why}</span></div>'
    body = head
    if props:
        body += '<h2>上がってきた提案 <span class="sub">頭ごと・自信度の高い順</span></h2>'
        for side in ("in", "out"):
            ps = sorted([pr for pr in props if pr["leaf"].startswith(side + ".")], key=lambda pr: -pr["conf"])
            if ps:
                body += f'<div class="card"><b>{org_tree.NODES[side]}</b>' + "".join(row(pr) for pr in ps) + '</div>'
    return body + f'<p class="sub">同じ頭(同じ結果)を取り合う提案は自信度が一番高いものだけが上がり、自信度{org_tree.adopt_for(date):.0%}以上は全部採用します。<a href="/ops.html" style="color:var(--ac)">予想組織図</a></p>'


def bet_page(date, info, pred, races, result, bet):
    v = VENUES[info["jcd"]]
    base = f'{info["race"]:02d}'
    if bet is None:
        content = ('<div class="card lock"><b>買い目はまだ決まっていません</b><br>'
                   '<span class="sub">締切の約2〜9分前にオッズを見て、1レース1回だけ決めます</span></div>')
    else:
        content = f'<p class="sub">{bet.get("odds_at", "")}時点のオッズで決めた買い目です</p>'
        if result and isinstance(result.get("combo3t"), str):
            pay = "" if pd.isna(result.get("payout3t")) else f'（{int(result["payout3t"]):,}円）'
            e2 = (f'<br><span class="sub">2連単 {html.escape(result["combo2t"])}（{int(result["payout2t"]):,}円）</span>'
                  if result.get("combo2t") and result.get("payout2t") else "")
            content += f'<div class="card"><b>結果 {html.escape(result["combo3t"])}</b>{pay}{e2}</div>'
        cards = "".join(_safe_plan_card(n, pl, result) for n, pl in plans_of(bet).items())
        if pred and date >= ORG_SINCE:
            try:
                content += _org_race_html(date, pred, result, bet, f'{info["jcd"]}-{info["race"]:02d}')
            except Exception as e:   # 組織の判断が作れなくても、サイト全体の更新は止めない
                print(f"組織の判断を作れませんでした({date} {info['jcd']}-{info['race']}): {e!r}")
            content += f'<details class="card"><summary class="sub">資料室: 各プランの買い目カード(旧プランも含む)</summary>{cards}</details>'
        else:
            content += cards
    content = TRIAL_NOTE + content
    content += ('<p class="sub">展開予想とは別に、モデルの確率とオッズから読んだ市場の確率を混ぜて機械的に組んでいます。'
                'オッズは締切までに動くため、表示の期待回収率は目安です。<a href="/ops.html" style="color:var(--ac)">予想組織図</a></p>')
    body = race_head(date, v, info, "bet", False, base, result is not None) + content \
        + rnav(date, info["jcd"], info["race"], races, "-bet")
    return page(f"{v}{info['race']}R 試験用買い目 {jp(date)}", body, "", f"/{date}/{info['jcd']}/{base}-bet.html", noindex=True)


EXTRA_PLANS = {"switch": "切り替え(頭注目1→イン的中/他→以外的中)", "flow": "頭-連-流し(頭注目→連絡み→総流し)"}


def _flow(pred, result):
    """頭-連-流し: 頭注目→連絡み→残り全部。(投資, 払戻)"""
    sc, waku = pred["scene"], [b["waku"] for b in pred["boats"]]
    h = waku[sc["head"][0]]
    ren = [waku[k] for k in sc["ren"] if waku[k] != h]
    pts = [f"{h}-{a}-{x}" for a in ren for x in range(1, 7) if x not in (h, a)]
    if not pts:
        return None
    return 100 * len(pts), (int(result["payout3t"]) if result["combo3t"] in pts else 0)


_KESSAI_MEMO = {}
_REC_MEMO = {}   # (日, レース) → (材料, 記録)
_CACHE = ROOT / ".cache" / "build_site.pkl"   # 上の2つをファイルにも残す(購入係が4分おきに裏で作るサイト全体でも使い回す。前は毎回2分以上かかっていた)
_CACHE_N = [0]


def _cache_ver():
    """コード・モデル・自信度の表が変わったら、残したものは使わない"""
    import hashlib
    h = hashlib.sha1()
    for f in sorted((ROOT / "scripts").glob("*.py")):
        h.update(f.name.encode() + f.read_bytes())
    for d in (DATA / "models", DATA / "org"):
        for f in sorted(d.rglob("*")) if d.exists() else []:
            if f.is_file():
                st = f.stat()
                h.update(f"{f}:{st.st_size}:{st.st_mtime_ns}".encode())
    return h.hexdigest()


def _cache_load():
    import pickle
    try:
        ver, km, rm = pickle.loads(_CACHE.read_bytes())
        if ver == _cache_ver():
            _KESSAI_MEMO.update(km)
            _REC_MEMO.update(rm)
            _CACHE_N[0] = len(km) + len(rm)
    except Exception:
        pass


def _cache_save():
    import pickle
    n = len(_KESSAI_MEMO) + len(_REC_MEMO)
    if n == _CACHE_N[0]:
        return
    try:
        _CACHE.parent.mkdir(exist_ok=True)
        tmp = _CACHE.with_suffix(f".{os.getpid()}.tmp")
        tmp.write_bytes(pickle.dumps((_cache_ver(), dict(_KESSAI_MEMO), dict(_REC_MEMO))))
        tmp.replace(_CACHE)
        _CACHE_N[0] = n
    except Exception as e:
        print(f"作り直し用の控えを残せなかった: {e!r}")


_cache_load()


def _kessai_plans(date, key, pred, b, plans):
    """決裁者A r2(10/19から): 締切45秒前のオッズが記録されていれば、見込みの確定オッズに直して社員の買い目を作り直す。
    まだ45秒前より前なら、渡された(2分前に決めた)買い目のまま"""
    s45 = (b.get("stages") or {}).get("直前")
    if not (date >= KESSAI_R2_SINCE and s45 and s45.get("o2") and s45.get("o3")):
        return plans
    o2f, o3f = flex.expected_final(pred, {c: v for c, v in zip(bet_mod.ODDS2_ORDER, s45["o2"]) if v},
                                   {c: v for c, v in zip(bet_mod.ODDS_ORDER, s45["o3"]) if v})
    ck = (date, key, s45.get("t"), pred.get("predicted_at"))   # 45秒前の判断は後から変わらないので覚えておく(毎回作り直すと1日分で20秒以上かかり、購入係が遅れた)
    if ck in _KESSAI_MEMO:
        return dict(_KESSAI_MEMO[ck])
    lv = _entries(date).get(key)
    try:
        made = bet_mod.make_bet(pred, o3f, o2f, date, lv if isinstance(lv, dict) else None)["plans"]
        # 外の1着専門は、45秒前と確定で「1着専門÷市場」がほぼ変わらない(10/17〜19で中央1.005倍)ので、45秒前のオッズそのままで判断する
        made["pickwin"] = dict(skip=True, bet="2t") if date < KESSAI_R3_SINCE else bet_mod._pickwin(pred, {c: v for c, v in zip(bet_mod.ODDS2_ORDER, s45["o2"]) if v},
                                            lv if isinstance(lv, dict) else None)
        made["pickwin"]["logic"] = bet_mod.OPS_LOGIC
        if date < KESSAI_R3_SINCE:
            made["pickinwin"] = dict(skip=True, bet="2t")
        _KESSAI_MEMO[ck] = {n: pl for n, pl in made.items() if n in org_tree.ORG_PLANS and not pl.get("skip")}
        return dict(_KESSAI_MEMO[ck])
    except Exception as e:
        print(f"決裁者Aの作り直しに失敗({date} {key}): {e!r}")
        return plans


def bets_upcoming(now=None):
    """運用プランの「これから」: 今日、締切前に買い目を決めたがまだ結果が出ていないレース(締切順)"""
    now = now or now_jst()
    date = f"{now:%Y%m%d}"
    bp = DATA / "bets" / f"{date}.json"
    if not bp.exists():
        return []
    live = live_result.load(date)
    pp = DATA / "predictions" / f"{date}.json"
    preds = json.loads(pp.read_text())["races"] if pp.exists() else {}
    out = []
    for key, b in json.loads(bp.read_text()).items():
        if (live.get(key) or {}).get("combo2t"):
            continue   # 結果が出たものは実績の方に出る
        jcd, race = key.split("-")
        base = dict(v=jcd, r=int(race), t=(preds.get(key) or {}).get("deadline", ""), at=b.get("odds_at", ""), st=b.get("stage", ""))
        plans = {n: pl for n, pl in plans_of(b).items()
                 if n in bet_mod.OPS_PLANS + bet_mod.SHADOW_PLANS and pl.get("logic") == bet_mod.OPS_LOGIC and not pl.get("skip")}
        for n, pl in plans.items():
            out.append(dict(base, p=n, tk=[[t["combo"], t["units"], t.get("role"), t.get("odds")] for t in pl["tickets"]]))
        pred = preds.get(key)
        if pred and plans:   # 決裁者Aの判断(1提案4,000円)。締切45秒前のオッズで最終決定(記録と同じ買い目)。それまでは「検討中」
            kp = _kessai_plans(date, key, pred, b, plans)
            final = kp is not plans
            dec = lambda pl: org_tree.decide(org_tree.proposals(pl, pred), conf_for(date), adopt=org_tree.adopt_for(date))
            got = dec(kp)
            for c in got:
                lab = f'{ALL_PLAN_LABELS.get(c["plan"], c["plan"])}・自信度{c["conf"]:.0%}'
                out.append(dict(base, p="kessai", st="買う" if final else "検討中",
                                tk=[[t["combo"], t["units"], lab, t.get("odds")] for t in c["tickets"]]))
            if final and not got:   # 2分前には採用の見込みだったのに、45秒前のオッズで見送ったもの
                for c in dec(plans):
                    lab = f'{ALL_PLAN_LABELS.get(c["plan"], c["plan"])}・45秒前のオッズで見送り'
                    out.append(dict(base, p="kessai", st="見送り", tk=[[t["combo"], t["units"], lab, t.get("odds")] for t in c["tickets"]]))
    return sorted(out, key=lambda x: (x["t"], x["v"]))


def quick_bet_pages(now, keys):
    """購入係用: 決めたレースの「試験買い目」ページだけ作り直す(サイト全体は作り直さない)"""
    date = f"{now:%Y%m%d}"
    p = DATA / "programs" / f"{date[:4]}.parquet"
    if not keys or not p.exists():
        return
    prog = pd.read_parquet(p)
    day = apply_deadlines(prog[prog.date == date], date)
    preds = json.loads((DATA / "predictions" / f"{date}.json").read_text())["races"]
    bp = DATA / "bets" / f"{date}.json"
    bets = json.loads(bp.read_text()) if bp.exists() else {}
    for key in keys:
        jcd, race = key.split("-")
        g = day[day.jcd == jcd]
        x = g[g.race == int(race)]
        if x.empty:
            continue
        info = dict(jcd=jcd, race=int(race), rtype=x.rtype.iloc[0], deadline=x.deadline.iloc[0], title=x.title.iloc[0],
                    day=int(x.day.iloc[0]))
        d = OUT / date / jcd
        d.mkdir(parents=True, exist_ok=True)
        try:
            (d / f"{race}-bet.html").write_text(bet_page(date, info, preds.get(key), set(g.race.astype(int)), None, bets.get(key)))
        except Exception as e:
            print(f"試験買い目ページを作れませんでした({key}): {e!r}")


_QSTATS = {"at": 0.0, "stats": None, "date": None}


def _quick_stats(date):
    """quick_race_pages 用の成績(節間成績・今期勝率・結果)。重いので30分は使い回す"""
    if _QSTATS["stats"] is None or _QSTATS["date"] != date or time.time() - _QSTATS["at"] > 1800:
        _QSTATS.update(stats=Stats(load_results(period_start(date))), date=date, at=time.time())
    return _QSTATS["stats"]


def _hub_cached(name, date, fn):
    """選手のページなど、成績(1日1回の更新)だけで決まるページは1日1回だけ作り、あとは写すだけにする
    (サイト全体の作り直しが40秒ほど延びて、成績や結果の反映が遅れていた)。コードが変わったら作り直す"""
    import hashlib
    ver = hashlib.md5((ROOT / "scripts" / "hub.py").read_bytes() + (ROOT / "scripts" / "build_site.py").read_bytes()).hexdigest()[:8]
    cache = ROOT / ".cache" / "hub" / f"{name}-{date}-{ver}"
    meta = cache / "_meta.json"
    if not meta.exists():
        shutil.rmtree(cache, ignore_errors=True)
        cache.mkdir(parents=True)
        res = fn(cache)
        meta.write_text(json.dumps(res, ensure_ascii=False))
        for old in (ROOT / ".cache" / "hub").glob(f"{name}-*"):   # 前の日の分は消す
            if old != cache:
                shutil.rmtree(old, ignore_errors=True)
    res = json.loads(meta.read_text())
    shutil.copytree(cache, OUT, dirs_exist_ok=True, ignore=shutil.ignore_patterns("_meta.json"))
    return (res[0], res[1]) if name == "series" else res


def quick_race_pages(now, keys):
    """購入係用: 展示が出たレースの予想・出走表・展開・オッズのページだけ作り直す(サイト全体は作り直さない)。
    展示が出てから数十秒でサイトに出すため"""
    date = f"{now:%Y%m%d}"
    p = DATA / "programs" / f"{date[:4]}.parquet"
    if not keys or not p.exists():
        return 0
    prog = pd.read_parquet(p)
    day = apply_deadlines(prog[prog.date == date], date)
    preds = json.loads((DATA / "predictions" / f"{date}.json").read_text())["races"]
    stats = _quick_stats(date)
    season = stats.season(date)
    n = 0
    for key in keys:
        try:
            jcd, race = key.split("-")
            g = day[day.jcd == jcd]
            x = g[g.race == int(race)].sort_values("waku")
            if x.empty:
                continue
            info = dict(jcd=jcd, race=int(race), rtype=x.rtype.iloc[0], deadline=x.deadline.iloc[0], title=x.title.iloc[0],
                        day=int(x.day.iloc[0]))
            series, n_series = stats.series(jcd, date, info["day"])
            races = set(g.race.astype(int))
            boats = x.to_dict("records")
            pred = preds.get(key)
            d = OUT / date / jcd
            d.mkdir(parents=True, exist_ok=True)
            pp_kw = dict(boats=boats, series=series, n_series=n_series) if "boats" in inspect.signature(predict_page).parameters else {}   # 展示前の見どころ(PR #179)がある時だけ渡す
            (d / f"{race}.html").write_text(predict_page(date, info, pred, races, False, **pp_kw))
            (d / f"{race}-entry.html").write_text(entry_page(date, info, boats, season, series, n_series, pred, races, False))
            (d / f"{race}-turn.html").write_text(turn_page(date, info, pred, races, False))
            (d / f"{race}-odds.html").write_text(odds_page(date, info, pred, races, False))
            n += 1
        except Exception as e:
            print(f"レースのページを作れませんでした({key}): {e!r}")
    quick_lists(now, sorted({k.split("-")[0] for k in keys}), day, preds)
    return n


def quick_lists(now, jcds, day=None, preds=None):
    """購入係用: 場のレース一覧・トップ・今日の注目だけ作り直す(展示待ち→予想公開中、締切→結果の印をすぐ出す)"""
    date = f"{now:%Y%m%d}"
    OUT.mkdir(parents=True, exist_ok=True)   # 購入係の起動直後はサイト全体がまだ無い
    new_build_time()
    try:
        if day is None:
            p = DATA / "programs" / f"{date[:4]}.parquet"
            prog = pd.read_parquet(p)
            day = apply_deadlines(prog[prog.date == date], date)
        if preds is None:
            preds = json.loads((DATA / "predictions" / f"{date}.json").read_text())["races"]
        for jcd in jcds:
            g = day[day.jcd == jcd]
            if g.empty:
                continue
            infos = [dict(jcd=jcd, race=int(r), rtype=x.rtype.iloc[0], deadline=x.deadline.iloc[0], title=x.title.iloc[0],
                          day=int(x.day.iloc[0])) for r, x in g.groupby("race")]
            d = OUT / date / jcd
            d.mkdir(parents=True, exist_ok=True)
            (d / "index.html").write_text(venue_page(date, jcd, infos, preds, now))
        stats = _quick_stats(date)
        tomorrow = f"{now + dt.timedelta(days=1):%Y%m%d}"
        ds = set()
        for y in {date[:4], tomorrow[:4]}:
            pp = DATA / "programs" / f"{y}.parquet"
            if pp.exists():
                ds |= set(pd.read_parquet(pp, columns=["date"]).date.unique())
        dates = sorted(x for x in ds if date <= x <= tomorrow)   # サイト全体を作る時と同じ(今日と、番組表があれば明日)
        (OUT / "index.html").write_text(grid_page(date, dates, day, preds, now, "/", _with_live_payouts(stats.big_payouts(date), date)))
        (OUT / "today.html").write_text(today_page(date, day, preds, now))
        write_stamp(["home"] + list(jcds))
    except Exception as e:
        print(f"一覧のページを作れませんでした: {e!r}")


def quick_bets_data(now=None):
    """購入係用: 集計データ(bets-data.json)のうち今日の分だけ作り直して差し替える(結果が出たらすぐ部屋の成績に出す)"""
    now = now or now_jst()
    date = f"{now:%Y%m%d}"
    p = OUT / "bets-data.json"
    try:
        old = json.loads(p.read_text()) if p.exists() else []
        new = [x for x in old if x.get("d") != date] + bets_records(only=date)
        p.write_text(json.dumps(new, ensure_ascii=False, separators=(",", ":")))
    except Exception as e:
        print(f"今日の集計の作り直しに失敗: {e!r}")


_FLOW_A = {}   # (日, レース, 45秒前の記録があるか) → 決裁者Aの買い目。見回りのたびに作り直さないように


def _flow_a(date, key, pred, b):
    """決裁者Aの判断: (最終か, 買い目[[組, 単位]], 採用見込みの社員)。最終=45秒前のオッズで決めた後"""
    has45 = bool((b.get("stages") or {}).get("直前"))
    ck = (date, key, has45, b.get("stage"), b.get("odds_at"))   # 段階が進んで買い目が変わったら作り直す(前は古い判断が残ることがあった)
    if ck not in _FLOW_A:
        plans = {n: pl for n, pl in plans_of(b).items()
                 if n in bet_mod.OPS_PLANS + bet_mod.SHADOW_PLANS and pl.get("logic") == bet_mod.OPS_LOGIC and not pl.get("skip")}
        kp = _kessai_plans(date, key, pred, b, plans) if plans else plans
        got = org_tree.decide(org_tree.proposals(kp, pred), conf_for(date), adopt=org_tree.adopt_for(date)) if kp else []
        _FLOW_A[ck] = (kp is not plans, [[t["combo"], t["units"]] for c in got for t in c["tickets"]],
                       [ALL_PLAN_LABELS.get(c["plan"], c["plan"]) for c in got])
    return _FLOW_A[ck]


def flow_data(now=None):
    """運用の流れ図: 今日のレースが今どの段階にいるか(展示・予想 → 社員の提案 → 決裁中 → 決定 → 結果)"""
    now = now or now_jst()
    date = f"{now:%Y%m%d}"
    pp = DATA / "predictions" / f"{date}.json"
    if not pp.exists():
        return {"at": f"{now:%H:%M}", "races": []}
    preds = json.loads(pp.read_text())["races"]
    bp = DATA / "bets" / f"{date}.json"
    bets = json.loads(bp.read_text()) if bp.exists() else {}
    live = live_result.load(date)
    out = []
    for key, pred in preds.items():
        dl = pred.get("deadline")
        if not dl:
            continue
        mins = (dt.datetime.strptime(date + dl, "%Y%m%d%H:%M").replace(tzinfo=JST) - now).total_seconds() / 60
        if mins > 30 or mins < -60:
            continue
        jcd, race = key.split("-")
        x = dict(v=jcd, r=int(race), t=dl)
        b = bets.get(key)
        res = live.get(key) or {}
        try:
            final, tk, who = _flow_a(date, key, pred, b) if b else (False, [], [])
        except Exception as e:
            print(f"流れ図でAの判断を作れませんでした({key}): {e!r}")
            final, tk, who = False, [], []
        if b and mins < 0 and "確定" not in (b.get("stages") or {}):
            x["c5"] = 1   # 2分前・45秒前の判断が抜けたので、5分前の候補の判断で数える
        if res.get("combo2t"):
            if not tk:
                continue   # 見送ったレースの結果は出さない(数だけ数える)
            ret = sum(u * (res.get("payout2t") or 0) if c == res["combo2t"] else u * (res.get("payout3t") or 0) if c == res.get("combo3t") else 0
                      for c, u in tk)
            x.update(ph="result", res=res.get("combo3t"), st=sum(u for _, u in tk) * 100, ret=round(ret), who=who)
        elif mins < 0:
            if not tk and mins < -10:
                continue   # 見送ったレースは締切10分後まで出せば十分
            x.update(ph="decided", buy=bool(tk), st=sum(u for _, u in tk) * 100, who=who, race=max(1, int(-mins)))   # 締切から何分たったか
        elif not b:
            x.update(ph="pre", ex=pred.get("version") == "final")
        elif final:
            x.update(ph="decided", buy=bool(tk), st=sum(u for _, u in tk) * 100, who=who)
        elif b.get("stage") == "候補":
            x.update(ph="prop", lean=bool(tk))
        else:
            x.update(ph="kessai", lean=bool(tk))
        out.append(x)
    return {"d": date, "at": f"{now:%H:%M}", "races": sorted(out, key=lambda x: x["t"])}


def quick_upcoming(now=None):
    """購入係用: 「これから」と流れ図のデータだけ作り直す(サイト全体は作り直さない)"""
    OUT.mkdir(parents=True, exist_ok=True)   # 購入係の起動直後はサイト全体がまだ無い(12/31 これで購入係が毎回落ちた)
    (OUT / "bets-upcoming.json").write_text(json.dumps(bets_upcoming(now), ensure_ascii=False, separators=(",", ":")))
    try:
        (OUT / "flow.json").write_text(json.dumps(flow_data(now), ensure_ascii=False, separators=(",", ":")))
    except Exception as e:
        print(f"流れ図のデータを作れませんでした: {e!r}")


ORG_CONF = org_tree.load_confidence()
try:   # 決裁者A(漏れなし版・記録だけ)の表: 展示の進入で作り直した過去データから作った自信度(本番の進入を使わない)
    CONF_NL = json.loads((DATA / "org" / "confidence_noleak.json").read_text())["nodes"]
except Exception:
    CONF_NL = {}


KESSAI_R3_SINCE = "20261020"   # 決裁者A r3: 外の1着専門を社員に入れた日
KESSAI_C_SINCE = "20261020"   # 決裁者C(重ね型・記録だけ)を始めた日
OUTW_SINCE = "20261020"   # 外の1着専門の記録を始めた日
EDU_SINCE = "20261019"   # 一般職(研修後)の記録を始めた日(条件は過去2年だけで決めたので、実戦はすべて答え合わせ)
EDU_WR = 1.5              # 一般職(研修後): 1着専門が頭を市場のこの倍率以上と見る時だけ(2コース頭は除く)
E45_SINCE = "20261027"   # 見習い「45秒前の先回り」の記録を始めた日(条件は10/26に10/17〜25のデータで決めた。答え合わせは10/27から)
TUNE_SINCE = "20261215"   # 実績で手直しした決裁者A改・外×進入変化の答え合わせを始める日(条件は12/14に、それより前の実績だけで決めた)
NOLEAK_SINCE = "20261018"   # 決裁者A(漏れなし版)を記録する日(表は10/13までの過去データだけで作ったので、10/18からの実戦は全部答え合わせ)
SANWARI_SINCE = "20261025"   # インターン「3割4倍」の記録を始めた日(判定は10/26からの分)
INTERN_SINCE = "20261021"   # 有力インターン生E2・E3・E2の3連単版の答え合わせを始めた日(10/17〜20は探すのに使った)
URA_M_SINCE = "20261020"   # 裏の穴×来そう一致の記録を始めた日(10/19に過去2年で見つけた)
KESSAI_R2_SINCE = "20261019"   # 決裁者A r2: 2年分の表・採用103%・45秒前のオッズを見込みの確定オッズに直して判断
FLEX_WIN_SINCE = "20261019"   # v2 の頭の確率を1着専門で直し、3連単への切り替えも始めた日(前の日は前の形で記録)


@functools.lru_cache(maxsize=None)
def conf_for(date):
    """その日に決裁者が使っていた自信度の表(表を作り直しても、前の日の判断は書き換えない)"""
    return org_tree.load_confidence(date)


def _market_q3(b, fin=None):
    """3連単オッズから、市場が見る各組の確率 {"1-2-3": 確率}。確定オッズ(レース後に取ったもの)があればそれ、
    無ければ締切前に記録したオッズ(45秒前、無ければ2分前)。確定の方が最後に入るお金まで含むので公平"""
    stg = b.get("stages") or {}
    o3 = (fin or {}).get("o3") or (stg.get("直前") or {}).get("o3") or (stg.get("確定") or {}).get("o3")
    if not o3:
        return None
    inv = {f"{c[0] + 1}-{c[1] + 1}-{c[2] + 1}": 1 / v for c, v in zip(bet_mod.ODDS_ORDER, o3) if v}
    tot = sum(inv.values())
    return {c: v / tot for c, v in inv.items()} if tot else None


def _prop_q(q3, tickets):
    """提案(買い目の集まり)のどれかが当たる、市場の見込みの確率。2連単の目は3着を問わない3連単の組に広げて重なりを除く"""
    cov = set()
    for t in tickets:
        a = t["combo"].split("-")
        cov |= {c for c in q3 if c.split("-")[:len(a)] == a}
    return sum(q3[c] for c in cov)


def bets_records(only=None):
    """集計画面用に、結果が出たレースごとの記録を作る(買い方ごとの投資・払戻と、絞り込み用の条件)。only: その日だけ作る"""
    files = sorted(f for f in (DATA / "bets").glob("*.json") if only is None or f.stem == only)
    if not files:
        return []
    res = load_results(files[0].stem)
    keyed = {(r.date, r.jcd, int(r.race)): dict(combo3t=r.combo3t, payout3t=r.payout3t)
             for r in res.drop_duplicates(["date", "jcd", "race"]).itertuples() if isinstance(r.combo3t, str) and r.combo3t}
    out = []
    for f in files:
        date = f.stem
        live = live_result.load(date)   # 成績ファイルがまだの日は、レース結果ページから取り込んだ結果で補う
        pp = DATA / "predictions" / f"{date}.json"
        preds = json.loads(pp.read_text())["races"] if pp.exists() else {}
        bf = DATA / "bets_backfill" / f"{date}.json"
        backfill = json.loads(bf.read_text()) if bf.exists() else {}
        rpf = DATA / "bets_replay" / f"{date}.json"
        replay = json.loads(rpf.read_text()) if rpf.exists() else {}   # 今の方法・確定オッズで作り直したもの(replay_live.py)
        fof = DATA / "odds_final" / f"{date}.json"
        ofin = json.loads(fof.read_text()) if fof.exists() else {}   # 確定オッズ(市場以上に当てているかの物差し用)
        day = json.loads(f.read_text())
        for key in backfill.keys() - day.keys():   # 取り逃がして後から作り直したレース
            day[key] = {"plans": backfill[key]}
        for key in replay.keys() - day.keys():     # 実戦で決められなかったレースも、再生の方には数える
            day[key] = {"plans": {}, "replay_only": True}
        sigs, n0 = {}, len(out)
        for key, b in day.items():
            jcd, race = key.split("-")
            result = {**live.get(key, {}), **(keyed.get((date, jcd, int(race))) or {})}   # 2連単は結果ページの記録から
            if not result.get("combo3t") or pd.isna(result.get("payout3t")):
                continue
            # 購入係の不調で締切2分前・45秒前の判断が抜けたレースは、5分前の候補の判断で数える(10/26から。当たり外れに関係なく同じ決まり)
            sig = repr([b, result, backfill.get(key), replay.get(key), ofin.get(key), (preds.get(key) or {}).get("predicted_at"),
                        _entries(date).get(key), _odds_live(date).get(key)])
            sigs[key] = sig
            if (date, key) in _REC_MEMO and _REC_MEMO[(date, key)][0] == sig:   # 前と同じ材料なら作り直さない(購入係が何度も呼ぶので)
                out.append(copy.deepcopy(_REC_MEMO[(date, key)][1]))
                continue
            plans = plans_of(b)
            fill = backfill.get(key, {})   # 切り替え前の買い目を今のロジックで作り直したもの(backfill_ops.py)
            plans = {**plans, **{n: pl for n, pl in fill.items() if plans.get(n, {}).get("logic") != bet_mod.OPS_LOGIC}}
            st = {}
            for n, pl in plans.items():
                if n in bet_mod.OPS_PLANS + bet_mod.SHADOW_PLANS and pl.get("logic") != bet_mod.OPS_LOGIC:
                    continue   # 運用プランは今の版のロジックで作った買い目だけ集計する
                st[n] = 0 if pl.get("skip") else list(settle(pl, result))
            pred = preds.get(key)
            fx_rec = None
            new = date >= FLEX_WIN_SINCE   # 10/19から: 45秒前のオッズ・見込みの確定オッズ・1着専門・3連単への切り替え
            intern_ov = None
            itk = {}   # インターン生の買い目 {説: [組]}(社員との被りを見る用)
            stg = b.get("stages") or {}
            s2 = (stg.get("直前") or stg.get("確定")) if new else stg.get("確定")   # 決裁者v2(柔軟型・記録だけ)
            if pred and s2 and s2.get("o2") and date >= ORG_SINCE:
                lv = _entries(date).get(key)
                fx = flex.picks(pred, {c: v for c, v in zip(bet_mod.ODDS2_ORDER, s2["o2"]) if v},
                                lv if isinstance(lv, dict) else None, win=new,
                                o3={c: v for c, v in zip(bet_mod.ODDS_ORDER, s2.get("o3") or []) if v} if new else None, drift=new)
                sp = settle(dict(tickets=fx, stake=sum(t["units"] for t in fx) * 100), result) if fx else None
                st["flex"] = list(sp) if sp else 0
                fx_rec = [[t["combo"], t["odds"], round(t["ev"], 2), t.get("odds_f")] for t in fx] if sp else None
                o2s = {c: v for c, v in zip(bet_mod.ODDS2_ORDER, s2["o2"]) if v}
                o3s = {c: v for c, v in zip(bet_mod.ODDS_ORDER, s2.get("o3") or []) if v}
                for pk, tks in (("setsuD", shadow_staff.setsu_d(pred, o2s)),
                                ("hot3", shadow_staff.hot3(pred, o2s, o3s, lv if isinstance(lv, dict) else None))):
                    sp = settle(dict(tickets=tks, stake=len(tks) * shadow_staff.STAKE), result) if tks else None
                    st[pk] = list(sp) if sp else 0
                    if tks:
                        itk[pk] = [t["combo"] for t in tks]
                    if pk == "hot3" and tks:   # 決裁者Cのイン頭・外頭の分け用
                        hot3_in = int(tks[0]["combo"].split("-")[0]) == pred["boats"][0]["waku"]
                if date >= INTERN_SINCE and stg.get("直前"):   # 有力インターン生(記録だけ・1点1,000円・45秒前のオッズ)
                    for pk, tks in shadow_staff.late_in(pred, o2s, o3s, lv if isinstance(lv, dict) else None).items():
                        sp = settle(dict(tickets=tks, stake=len(tks) * shadow_staff.STAKE), result) if tks else None
                        st[pk] = list(sp) if sp else 0
                        if tks:
                            itk[pk] = [t["combo"] for t in tks]
                if date >= OUTW_SINCE:   # 外の1着専門(記録だけ・4,000円/頭)
                    tks = shadow_staff.out_win(pred, o2s, lv if isinstance(lv, dict) else None)
                    sp = settle(dict(tickets=tks, stake=sum(t["units"] for t in tks) * 100), result) if tks else None
                    st["outW"] = list(sp) if sp else 0
                    tks = shadow_staff.in_sec(pred, o2s, o3s, lv if isinstance(lv, dict) else None)
                    sp = settle(dict(tickets=tks, stake=sum(t["units"] for t in tks) * 100), result) if tks else None
                    st["inSec"] = list(sp) if sp else 0
                    if tks:
                        itk["inSec"] = [t["combo"] for t in tks]
                    tks = shadow_staff.in_win(pred, o2s, lv if isinstance(lv, dict) else None)
                    sp = settle(dict(tickets=tks, stake=sum(t["units"] for t in tks) * 100), result) if tks else None
                    st["inW"] = list(sp) if sp else 0
            s2m = stg.get("確定")
            if pred and s2m and s2m.get("o2") and s2m.get("o3") and date >= SANWARI_SINCE:   # インターン「3割4倍」(2分前のオッズ・1,000円)
                tks = shadow_staff.sanwari(pred, {c: v for c, v in zip(bet_mod.ODDS2_ORDER, s2m["o2"]) if v},
                                           {c: v for c, v in zip(bet_mod.ODDS_ORDER, s2m["o3"]) if v})
                sp = settle(dict(tickets=tks, stake=sum(t["units"] for t in tks) * 100, bet="2t"), result) if tks else None
                st["sanwari"] = list(sp) if sp else 0
                if tks:
                    itk["sanwari"] = [t["combo"] for t in tks]
            s45 = stg.get("直前")
            if pred and s45 and s45.get("o3") and date >= E45_SINCE:   # 見習い「45秒前の先回り」(45秒前のオッズ・1点1,000円)
                tks = shadow_staff.e45(pred, {c: v for c, v in zip(bet_mod.ODDS_ORDER, s45["o3"]) if v})
                sp = settle(dict(tickets=tks, stake=sum(t["units"] for t in tks) * 100), result) if tks else None
                st["e45"] = list(sp) if sp else 0
                if tks:
                    itk["e45"] = [t["combo"] for t in tks]
            rp = replay.get(key)
            if rp and pred and date >= ORG_SINCE:   # 今の方法で再生(確定オッズ)した時の、最終決裁者の採用
                ch = []
                for pr in org_tree.decide(org_tree.proposals({n: pl for n, pl in rp.items() if not pl.get("skip")}, pred), conf_for(date), adopt=org_tree.adopt_for(date)):
                    sp = settle(dict(tickets=pr["tickets"], stake=pr["stake"], bet=pr["bet"]), result)
                    if sp:
                        ch.append(sp)
                st["kessai_r"] = [sum(a for a, _ in ch), round(sum(b for _, b in ch))] if ch else 0
            if b.get("replay_only"):
                out.append(dict(d=date, v=jcd, r=int(race), res=result["combo3t"], pay=int(result["payout3t"]), s=st,
                                t=(pred or {}).get("deadline", "")))
                continue
            st_ka = None
            c_a = None
            hot3_in = None
            sides = {}   # 決裁者ごとのイン頭・外頭の分け {決裁者: {"in": [投資, 払戻], "out": [...]}}   # 決裁者C(重ね型)の、Aの採用を強弱つけて買った分 [投資, 払戻]
            if pred and date >= ORG_SINCE:   # 予想組織: 頭ごとの提案の記録と、決裁者A(自信度型)の判断
                live_plans = {n: pl for n, pl in plans.items() if isinstance(st.get(n), list)}
                live_plans = _kessai_plans(date, key, pred, b, live_plans)
                props = org_tree.proposals(live_plans, pred)
                pp = []
                for pr in props:
                    sp = settle(dict(tickets=pr["tickets"], stake=pr["stake"], bet=pr["bet"]), result)
                    if sp:
                        pr["ret"], pr["paid"] = sp[1], sp[0]   # 投資は返還分を引いたもの
                        pp.append([pr["leaf"], pr["tags"], sp[0], round(sp[1]), round(org_tree.conf_of(pr, conf_for(date)), 3), pr["head"]])
                if props:
                    chosen = [pr for pr in org_tree.decide(props, conf_for(date), adopt=org_tree.adopt_for(date)) if "ret" in pr]
                    st["kessai"] = [sum(c["paid"] for c in chosen), round(sum(c["ret"] for c in chosen))] if chosen else 0
                    # 社員候補(記録だけ・10/20から): 裏の穴の頭が「イン以外で一番来そうな艇」(情報部の1着確率)と同じ時
                    tri = pred.get("tri")
                    wf = None
                    if tri:
                        p1 = [sum(tri[bet_mod.PI[(i, j, k)]] for j in range(6) for k in range(6) if len({i, j, k}) == 3)
                              for i in range(6)]
                        top = max(range(1, 6), key=lambda i: p1[i]) + 1   # コース
                        mt = [c for c in chosen if c["leaf"].startswith("out.") and c.get("course") == top]
                        st["uraM"] = [sum(c["paid"] for c in mt), round(sum(c["ret"] for c in mt))] if mt else 0
                        st["uraM2"] = ([sum(c["paid"] for c in chosen + mt), round(sum(c["ret"] for c in chosen + mt))]
                                       if chosen else 0)
                        # 社員候補(記録だけ・10/20から): 裏の穴のうち、1着専門が頭を市場の1.2倍以上と見る時だけ(45秒前のオッズ)
                        o2k = {c: v for c, v in zip(bet_mod.ODDS2_ORDER, ((b.get("stages") or {}).get("直前") or {}).get("o2") or []) if v}
                        lvk = _entries(date).get(key)
                        wf = shadow_staff.win_ratio(pred, o2k, lvk if isinstance(lvk, dict) else None) if o2k else None
                        if wf:
                            fz = [c for c in chosen if c["leaf"].startswith("out.") and wf[c["course"] - 1] >= 1.2]
                            st["uraF"] = [sum(c["paid"] for c in fz), round(sum(c["ret"] for c in fz))] if fz else 0
                    if date >= EDU_SINCE and wf:   # 一般職(研修後・記録だけ): 1着専門が頭を1.5倍以上と見る時の一般職の提案(2コース頭は除く・1提案4,000円)
                        ed = [pr for pr in props if pr["plan"] == "pickgen" and pr["course"] != 2 and "ret" in pr and wf[pr["course"] - 1] >= EDU_WR]
                        st["pickgenE"] = [sum(c["paid"] for c in ed), round(sum(c["ret"] for c in ed))] if ed else 0
                        if ed:
                            itk["pickgenE"] = [t["combo"] for c in ed for t in c["tickets"]]
                    if date >= NOLEAK_SINCE and CONF_NL:   # 決裁者A(漏れなし版・記録だけ): 同じ提案を漏れなしの表で決裁
                        cn = [pr for pr in org_tree.decide(props, CONF_NL, adopt=org_tree.adopt_for(date)) if "ret" in pr]
                        st["kessaiN"] = [sum(c["paid"] for c in cn), round(sum(c["ret"] for c in cn))] if cn else 0
                        if cn:
                            itk["kessaiN"] = [t["combo"] for c in cn for t in c["tickets"]]
                    if date >= TUNE_SINCE:   # 実績で手直しした2人(記録だけ・12/14に10/14〜12/14の実績で決めた。12/15から答え合わせ)
                        mae_r = any(bb["waku"] != bb["course"] for bb in pred["boats"])
                        # 決裁者A改: Aの採用から、実績で負け越していた「裏の穴」「A級インの pickin」を外し、外が頭は進入変化のある時だけ
                        kk = [c for c in chosen if not c["leaf"].endswith((".pickura", ".pickin"))
                              and (c["leaf"].startswith("in.") or mae_r)]
                        st["kessaiK"] = [sum(c["paid"] for c in kk), round(sum(c["ret"] for c in kk))] if kk else 0
                        # 外×進入変化: 進入が変わったレースの3・4コース頭の提案を、自信度0.9以上なら採用されなくても全部
                        om = [pr for pr in props if pr["leaf"].startswith("out.c34.") and "ret" in pr and mae_r
                              and org_tree.conf_of(pr, conf_for(date)) >= 0.9] if mae_r else []
                        st["outMae"] = [sum(c["paid"] for c in om), round(sum(c["ret"] for c in om))] if om else 0
                    if date >= KESSAI_C_SINCE:   # 決裁者B(厳選型・10/20から): Aの採用のうち、1着専門の後押し(比1.2以上)があるものだけ
                        sel = [c for c in chosen if wf and wf[c["course"] - 1] >= 1.2]
                        st["kessaiB"] = [sum(c["paid"] for c in sel), round(sum(c["ret"] for c in sel))] if sel else 0
                    for nm, cs in (("kessai", chosen), ("kessaiB", sel if date >= KESSAI_C_SINCE else [])):
                        for c in cs:
                            a = sides.setdefault(nm, {}).setdefault("in" if c["leaf"].startswith("in.") else "out", [0, 0])
                            a[0] += c["paid"]
                            a[1] += c["ret"]
                    if date >= KESSAI_C_SINCE and chosen:
                        # 決裁者C(重ね型): 1着専門の後押し(比1.2以上)が無ければ1/4、あれば等倍、自信度が採用ライン以上の提案が同じ頭に2つ以上なら×2
                        adopt = org_tree.adopt_for(date)
                        c_a = [0, 0]
                        for c in chosen:
                            f = 1.0 if wf and wf[c["course"] - 1] >= 1.2 else 0.25
                            gv = sum(1 for p in props if p.get("course") == c.get("course") and org_tree.conf_of(p, conf_for(date)) >= adopt)
                            f *= 2 if gv >= 2 else 1
                            c_a[0] += c["paid"] * f
                            c_a[1] += c["ret"] * f
                            a = sides.setdefault("kessaiC", {}).setdefault("in" if c["leaf"].startswith("in.") else "out", [0, 0])
                            a[0] += c["paid"] * f
                            a[1] += c["ret"] * f
                    if itk:   # インターン生と社員・決裁者Aの被り: {説: [Aが同じレースを採用, Aと同じ目, [同じ目を推した社員]]}
                        def _same(a, b):
                            return a == b or a.startswith(b + "-") or b.startswith(a + "-")
                        ac = [t["combo"] for c in chosen for t in c["tickets"]]
                        ov = {}
                        for pk, cs in itk.items():
                            staff = sorted({pr["plan"] for pr in props if any(_same(x, t["combo"]) for x in cs for t in pr["tickets"])})
                            ov[pk] = [int(bool(chosen)), int(any(_same(x, y) for x in cs for y in ac)), staff]
                        intern_ov = ov
                    picked = {(c["leaf"], c["head"]) for c in chosen}
                    for x in pp:   # 6つ目: 決裁者に採用されたか / 7つ目: 頭の艇(社員同士の被りを見る用)
                        h = x[5]
                        x.append(int((x[0], h) in picked))
                        del x[5]
                        x.append(h)
                    # 採用した提案の中身(当たったレースの一覧用): [箱, 頭, 買い目, 投資, 払戻]
                    st_ka = [[c["leaf"], c["head"], " ".join(f'{t["combo"]} {t["units"] * 100}円' for t in c["tickets"]), c["paid"], round(c["ret"])]
                             for c in chosen]
            if date >= KESSAI_C_SINCE:   # 決裁者C = Aの採用を強弱つけた分 + 足し買い(熱い一点・外/インの1着専門)
                parts = ([c_a] if c_a and c_a[0] else []) + [st[k] for k in ("hot3",) if isinstance(st.get(k), list)]   # 外の1着専門は10/20からAの社員(pickwin)なので足し買いにしない
                st["kessaiC"] = [round(sum(a for a, _ in parts)), round(sum(r for _, r in parts))] if parts else 0
                if isinstance(st.get("hot3"), list) and hot3_in is not None:
                    a = sides.setdefault("kessaiC", {}).setdefault("in" if hot3_in else "out", [0, 0])
                    a[0] += st["hot3"][0]
                    a[1] += st["hot3"][1]
            rec = dict(d=date, v=jcd, r=int(race), res=result["combo3t"], pay=int(result["payout3t"]), s=st,
                       t=(preds.get(key) or {}).get("deadline", ""))   # 締切時刻(一覧を時刻順に並べる)
            if intern_ov:
                rec["ov"] = intern_ov
            if sides:
                rec["sd"] = {nm: {k: [round(v[0]), round(v[1])] for k, v in x.items()} for nm, x in sides.items()}
            if st_ka:
                rec["ka"] = st_ka
                q3 = _market_q3(b, ofin.get(key))
                if q3:   # 市場以上に当てているかの物差し: [市場の見込みの当たり回数, そのばらつき, 実際の当たり, 件数]
                    mq = {}
                    for nm, cs in (("kessai", chosen), ("kessaiB", sel if date >= KESSAI_C_SINCE else [])):
                        qs = [_prop_q(q3, c["tickets"]) for c in cs]
                        if qs:
                            mq[nm] = [round(sum(qs), 4), round(sum(q * (1 - q) for q in qs), 4), sum(1 for c in cs if c["ret"] > 0), len(qs)]
                    if mq:
                        rec["mq"] = mq
                if result.get("combo2t") and result.get("payout2t") and not pd.isna(result.get("payout2t")):
                    rec["r2"], rec["p2"] = result["combo2t"], int(result["payout2t"])   # 2連単で買った提案の払戻が分かるように
            if fx_rec:
                rec["fx"] = fx_rec
            p2 = plans.get("pick2")
            if p2 and not p2.get("skip"):
                rec["tk"] = [[t["combo"], t["units"], t.get("role")] for t in p2["tickets"]]
            pin = plans.get("pickin")
            if pin and not pin.get("skip") and "pickin" in st:
                rec["pickin_tk"] = [[t["combo"], t["units"], None] for t in pin["tickets"]]
            pbi = plans.get("pickbin")
            if pbi and not pbi.get("skip") and "pickbin" in st:
                rec["pickbin_tk"] = [[t["combo"], t["units"], t.get("role")] for t in pbi["tickets"]]
            p21t = plans.get("pick21t")
            if p21t and not p21t.get("skip") and "pick21t" in st:
                rec["pick21t_tk"] = [[t["combo"], t["units"], t.get("role")] for t in p21t["tickets"]]
            p21 = plans.get("pick21")
            if p21 and not p21.get("skip") and "pick21" in st:
                rec["pick21_tk"] = [[t["combo"], t["units"], None] for t in p21["tickets"]]
            p6a = plans.get("pick6a")
            if p6a and not p6a.get("skip") and "pick6a" in st:
                rec["pick6a_tk"] = [[t["combo"], t["units"], t.get("role")] for t in p6a["tickets"]]
            for pk in ("pickbinx", "pickbinc", "pickbint", "pickura", "pickgen", "pickfav", "pickoutfav") + bet_mod.SANKA_PLANS:
                pl = plans.get(pk)
                if pl and not pl.get("skip") and pk in st:
                    rec[pk + "_tk"] = [[t["combo"], t["units"], t.get("role")] for t in pl["tickets"]]
            pu = plans.get("pickura")
            if pu and not pu.get("skip") and "pickura" in st:
                tags = sorted({t for h in pu.get("heads", []) for t in h.get("tags", [])})
                rec["pickura_tag"] = int(bool(tags))   # 絞り込み候補の印があるか
                rec["pickura_tags"] = tags             # 裏の穴部の部員(印ごと)の集計用
            p2t = plans.get("pick2tan")
            if p2t and not p2t.get("skip") and "pick2tan" in st:
                rec["pick2tan_tk"] = [[t["combo"], t["units"], t.get("role")] for t in p2t["tickets"]]
            if pred and pred.get("scene"):
                h1 = pred["scene"]["head"][0] == 0
                rec.update(h1=h1, mae=any(bb["waku"] != bb["course"] for bb in pred["boats"]),
                           g1=pred["boats"][0]["grade"])
                pick = plans.get("in_hit" if h1 else "out_hit")
                st["switch"] = 0 if (not pick or pick.get("skip")) else list(settle(pick, result))
                fl = _flow(pred, result)
                if fl:
                    st["flow"] = list(fl)
            if pred and date >= ORG_SINCE:
                rec["pp"] = pp
            out.append(rec)
        for rec in out[n0:]:
            k2 = f'{rec["v"]}-{rec["r"]:02d}'
            if k2 in sigs:
                _REC_MEMO[(date, k2)] = (sigs[k2], copy.deepcopy(rec))
    _cache_save()
    return out


BETS_JS = r"""
const PL=__PLANS__, VN=__VENUES__;
let D=[];
const $=id=>document.getElementById(id), yen=n=>n.toLocaleString();
function filt(){
  const per=$('per').value, cond=$('cond').value;
  const ds=[...new Set(D.map(x=>x.d))].sort(), last=ds[ds.length-1];
  const keep=per==='all'?null:new Set(ds.slice(-({today:1,d7:7,d30:30})[per]));
  return D.filter(x=>(!keep||keep.has(x.d))&&(cond==='all'||(cond==='h1'&&x.h1===true)||(cond==='h2'&&x.h1===false)
    ||(cond==='mae'&&x.mae)||(cond==='mae2'&&x.mae&&x.h1===false)||(cond==='b'&&(x.g1||'').startsWith('B'))||(cond==='a1'&&x.g1==='A1')));
}
function agg(rows,plan){
  const t={n:0,hit:0,st:0,ret:0,skip:0};
  for(const x of rows){const v=x.s[plan]; if(v===undefined)continue; if(v===0){t.skip++;continue}
    t.n++; t.st+=v[0]; t.ret+=v[1]; if(v[1]>0)t.hit++;}
  return t;
}
function line(name,t){
  if(!t.n) return `<div class="boat"><div style="flex:1"><b>${name}</b><br><span class="sub">購入なし（見送り${t.skip}R）</span></div></div>`;
  const roi=t.ret/t.st, col=roi>=1?'var(--green)':'var(--red)';
  return `<div class="boat"><div style="flex:1"><b>${name}</b>　<b style="color:${col};font-size:17px">${Math.round(roi*100)}%</b><br>`+
   `<span class="sub">${t.n}R購入・${t.hit}R的中（${Math.round(t.hit/t.n*100)}%）・見送り${t.skip}R<br>投資 ${yen(t.st)}円 → 払戻 ${yen(t.ret)}円（${t.ret-t.st>=0?'+':''}${yen(t.ret-t.st)}円）</span></div></div>`;
}
function render(){
  const rows=filt(), g=$('grp').value, sel=$('plan').value;
  const plans=sel==='all'?Object.keys(PL):[sel];
  $('n').textContent=`対象 ${rows.length}レース`;
  if(g==='sum'){ $('out').innerHTML=`<div class="card">${plans.map(p=>line(PL[p],agg(rows,p))).join('')}</div>`; return; }
  const key=g==='day'?(x=>x.d):(x=>x.v), groups={};
  for(const x of rows)(groups[key(x)]=groups[key(x)]||[]).push(x);
  const ks=Object.keys(groups).sort(); if(g==='day')ks.reverse();
  $('out').innerHTML=ks.map(k=>{
    const lab=g==='day'?`${+k.slice(4,6)}月${+k.slice(6)}日`:VN[k];
    return `<h2>${lab} <span class="sub">${groups[k].length}R</span></h2><div class="card">${plans.map(p=>line(PL[p],agg(groups[k],p))).join('')}</div>`;
  }).join('');
}
fetch('/bets-data.json').then(r=>r.json()).then(j=>{D=j;render()});
document.addEventListener('change',e=>{if(['per','cond','grp','plan'].includes(e.target.id))render()});
"""


def archive_body():
    """資料室: 旧プランも含めた試験用買い目の集計(期間・条件・集計単位・買い方で絞り込み)。データは bets-data.json"""
    plans = {**bet_mod.PLANS, **EXTRA_PLANS}
    opt = lambda pairs: "".join(f'<option value="{v}">{t}</option>' for v, t in pairs)
    sel = 'style="font-size:15px;padding:6px;border-radius:8px;border:1px solid var(--bd);background:var(--card);color:var(--tx);width:100%"'
    controls = (
        '<div class="card" style="display:grid;grid-template-columns:1fr 1fr;gap:8px">'
        f'<label class="sub">期間<select id="per" {sel}>{opt([("today", "今日"), ("d7", "直近7日"), ("d30", "直近30日"), ("all", "全期間")])}</select></label>'
        f'<label class="sub">条件<select id="cond" {sel}>{opt([("all", "全レース"), ("h1", "頭注目=1"), ("h2", "頭注目≠1"), ("mae", "進入変化あり"), ("mae2", "進入変化×頭注目≠1"), ("b", "1コースがB級"), ("a1", "1コースがA1")])}</select></label>'
        f'<label class="sub">集計<select id="grp" {sel}>{opt([("sum", "合計"), ("day", "日別"), ("venue", "場別")])}</select></label>'
        f'<label class="sub">買い方<select id="plan" {sel}>{opt([("all", "全部")] + list(plans.items()))}</select></label>'
        '</div><p class="sub" id="n"></p>')
    js = BETS_JS.replace("__PLANS__", json.dumps(plans, ensure_ascii=False)).replace("__VENUES__", json.dumps(VENUES, ensure_ascii=False))
    return (TRIAL_NOTE + controls + '<div id="out"><p class="sub">読み込み中…</p></div>'
            '<p class="sub">結果が出たレースだけを集計しています。「切り替え」「頭-連-流し」は、保存してある予想と結果から計算した仮想の成績です。'
            '「頭-連-流し」は全レースで買った場合なので、条件で「頭注目≠1」などに絞って見てください。</p>'
            f'<script>(()=>{{{js}}})()</script>')


def nige_records():
    """逃げ判定の集計用に、結果が出たレースごとの予想(頭注目・1コース勝率・2〜6コースの確率順)と勝った艇のコースを作る"""
    files = sorted((DATA / "predictions").glob("*.json"))
    if not files:
        return []
    res = load_results(files[0].stem)
    keyed = {(r.date, r.jcd, int(r.race)): r.combo3t
             for r in res.drop_duplicates(["date", "jcd", "race"]).itertuples() if isinstance(r.combo3t, str) and r.combo3t}
    out = []
    for f in files:
        date = f.stem
        live = live_result.load(date)
        for key, pred in json.loads(f.read_text())["races"].items():
            sc = pred.get("scene")
            jcd, race = key.split("-")
            combo = keyed.get((date, jcd, int(race))) or (live.get(key) or {}).get("combo3t")
            if not sc or not isinstance(combo, str) or not combo:
                continue
            course = {b["waku"]: b["course"] for b in pred["boats"]}   # 展示の進入で見たコース
            hp = sc["head_prob"]
            out.append(dict(d=date, v=jcd, r=int(race), h=sc["head"][0] + 1, p1=hp[0],
                            o=[k + 1 for k in sorted(range(1, 6), key=lambda k: -hp[k])[:2]],
                            w=course.get(int(combo.split("-")[0]))))
    return out


NIGE_JS = r"""
const VN=__VENUES__, REF=__REF__;
let D=[];
const $=id=>document.getElementById(id), pct=(a,b)=>b?Math.round(a/b*1000)/10+'%':'―';
function filt(){
  const per=$('per').value, ds=[...new Set(D.map(x=>x.d))].sort();
  const keep=per==='all'?null:new Set(ds.slice(-({today:1,d7:7,d30:30})[per]));
  return D.filter(x=>!keep||keep.has(x.d));
}
const row=(label,a,n,ref)=>`<div class="krow"><span class="kl">${label}<small>${a}/${n}R・過去の目安 ${ref}</small></span><b>${pct(a,n)}</b></div>`;
function block(rs){
  const h1=rs.filter(x=>x.h===1), h2=rs.filter(x=>x.h!==1), lost=rs.filter(x=>x.w!==1), lost2=lost.filter(x=>x.h!==1);
  const c=(arr,f)=>arr.filter(f).length;
  let s='<div class="card"><b>逃げ予想（頭注目=1）</b>'+row('インが逃げた',c(h1,x=>x.w===1),h1.length,REF.h1)+'</div>';
  s+='<div class="card"><b>イン飛び予想（頭注目≠1）</b>'+row('インが飛んだ',c(h2,x=>x.w!==1),h2.length,REF.h2)
    +row('頭注目の艇が1着',c(h2,x=>x.w===x.h),h2.length,REF.h2head)+'</div>';
  s+='<div class="card"><b>インが飛んだレースの頭（2〜6コースの確率順）</b>'
    +row('確率1位が1着',c(lost,x=>x.w===x.o[0]),lost.length,REF.o1)
    +row('確率2位までに1着',c(lost,x=>x.o.includes(x.w)),lost.length,REF.o2)
    +row('うちイン飛び予想だったレース：確率1位が1着',c(lost2,x=>x.w===x.o[0]),lost2.length,REF.o1h2)
    +row('うちイン飛び予想だったレース：2位までに1着',c(lost2,x=>x.o.includes(x.w)),lost2.length,REF.o2h2)+'</div>';
  const bands=[[0,.3,'30%未満'],[.3,.45,'30〜45%'],[.45,.6,'45〜60%'],[.6,.75,'60〜75%'],[.75,1.01,'75%以上']];
  s+='<div class="card"><b>1コースの1着確率（予想）と実際に逃げた率</b>'+bands.map(([lo,hi,lab],i)=>{
    const g=rs.filter(x=>x.p1>=lo&&x.p1<hi), avg=g.length?Math.round(g.reduce((a,x)=>a+x.p1,0)/g.length*100):0;
    return row(`予想 ${lab}（平均${avg}%）`,c(g,x=>x.w===1),g.length,REF.band[i]);
  }).join('')+'</div>';
  return s;
}
function render(){
  const rows=filt(), g=$('grp').value;
  $('n').textContent=`対象 ${rows.length}レース`;
  if(g==='sum'){ $('out').innerHTML=block(rows); return; }
  const key=g==='day'?(x=>x.d):(x=>x.v), groups={};
  for(const x of rows)(groups[key(x)]=groups[key(x)]||[]).push(x);
  const ks=Object.keys(groups).sort(); if(g==='day')ks.reverse();
  $('out').innerHTML=ks.map(k=>`<h2>${g==='day'?`${+k.slice(4,6)}月${+k.slice(6)}日`:VN[k]} <span class="sub">${groups[k].length}R</span></h2>`+block(groups[k])).join('');
}
fetch('/nige-data.json').then(r=>r.json()).then(j=>{D=j;render()});
document.addEventListener('change',e=>{if(['per','grp'].includes(e.target.id))render()});
"""

# 2025年1月〜2026年9月(約9.2万R)の検証値。過去の結果に当時のモデルをあてて出したもの(実際の進入で判定)
NIGE_REF = dict(h1="65.2%", h2="65.0%", h2head="30.4%", o1="46.2%", o2="71.6%", o1h2="47.6%", o2h2="73.3%",
                band=["22.9%", "38.0%", "52.7%", "67.5%", "79.4%"])


def nige_body():
    """逃げ判定係の部屋の中身(インが逃げたか・飛んだときに頭を当てたか)。データは nige-data.json"""
    opt = lambda pairs: "".join(f'<option value="{v}">{t}</option>' for v, t in pairs)
    sel = 'style="font-size:15px;padding:6px;border-radius:8px;border:1px solid var(--bd);background:var(--card);color:var(--tx);width:100%"'
    controls = (
        '<div class="card" style="display:grid;grid-template-columns:1fr 1fr;gap:8px">'
        f'<label class="sub">期間<select id="per" {sel}>{opt([("today", "今日"), ("d7", "直近7日"), ("d30", "直近30日"), ("all", "全期間")])}</select></label>'
        f'<label class="sub">集計<select id="grp" {sel}>{opt([("sum", "合計"), ("day", "日別"), ("venue", "場別")])}</select></label>'
        '</div><p class="sub" id="n"></p>')
    js = NIGE_JS.replace("__VENUES__", json.dumps(VENUES, ensure_ascii=False)).replace("__REF__", json.dumps(NIGE_REF, ensure_ascii=False))
    return (controls + '<div id="out"><p class="sub">読み込み中…</p></div>'
            '<p class="sub">結果が出たレースだけを集計しています。コースは展示の進入で見ています。「過去の目安」は、2025年1月〜2026年9月の約9.2万レースに'
            'モデルをあてて出した数字です。「2〜6コースの確率順」は、1コースを除いたモデルの1着確率の高い順です。</p>'
            f'<script>(()=>{{{js}}})()</script>')


PICK_HI = 0.80   # 1コース1着確率がこれ以上なら「かなり確度高い逃げ」
PICK_LO = 0.20   # pressed判定の中で、これ未満なら「厳選・逃げないレース」
# 2022年1月〜2026年9月(約24.5万R、うちpressed判定8万R)を本番と同じModelで再現した検証値
# lo_head2は/nige.htmlの「確率2位までに1着(うちイン飛び予想だったレース)」の全期間値を流用(厳選帯専用の値ではない目安)
PICK_REF = dict(hi="83.3%", lo="84.0%", lo_head="46.7%", lo_head2=NIGE_REF["o2h2"])


def pick_entry(date, jcd, info, pred, now):
    """予想(final版・締切前)から、1コース1着確率が極端に高い/低いレースだけを抜き出す。
    閾値はscripts/analyze_escape_miss.pyのバックテストに基づく(PICK_REF)。
    厳選帯の頭候補は、/nige.htmlの集計(nige_records)と同じ「確率の素の順位」で上位2艇(本命・次点)を出す
    (scene.pyのshuは意外性を混ぜた選び方で定義が別物になるため、ここでは使わない)。"""
    if not pred or pred.get("version") != "final" or now >= dl_dt(date, info["deadline"]):
        return None
    sc = pred["scene"]
    nige = sc["nige"]
    waku = [b["waku"] for b in pred["boats"]]
    base = dict(date=date, jcd=jcd, race=info["race"], deadline=info["deadline"])
    if nige >= PICK_HI:
        return ("hi", dict(base, nige=nige, waku1=waku[0]))
    if sc["pressed"] and nige < PICK_LO:
        hp = sc["head_prob"]
        top2 = sorted(range(1, 6), key=lambda k: -hp[k])[:2]
        scen_by_w = {}
        for s in pred.get("scenarios", {}).get("list", []):
            scen_by_w.setdefault(s["w"], s)
        cands = []
        for k in top2:
            s = scen_by_w.get(k)
            cands.append(dict(waku=waku[k], prob=hp[k],
                              move=(s["m"] if s else ""),
                              lines=(s["lines"] if s else [sc["lines"].get(str(k), "")])))
        return ("lo", dict(base, nige=nige, cands=cands))
    return None


PICK_JS = r"""
const VN=__VENUES__, REF=__REF__, HI=__HI__, LO=__LO__;
let D=[];
const $=id=>document.getElementById(id), pct=(a,b)=>b?Math.round(a/b*1000)/10+'%':'―';
function filt(){
  const per=$('per3').value, ds=[...new Set(D.map(x=>x.d))].sort();
  const keep=per==='all'?null:new Set(ds.slice(-({today:1,d7:7,d30:30})[per]));
  return D.filter(x=>!keep||keep.has(x.d));
}
const row=(label,a,n,ref)=>`<div class="krow"><span class="kl">${label}<small>${a}/${n}R・過去の目安 ${ref}</small></span><b>${pct(a,n)}</b></div>`;
function render(){
  const rows=filt(), hi=rows.filter(x=>x.p1>=HI), lo=rows.filter(x=>x.p1<LO);
  const c=(arr,f)=>arr.filter(f).length, lostHit=lo.filter(x=>x.w!==1);
  $('n3').textContent=`対象 ${rows.length}レース（うち確度高い逃げ ${hi.length}R・厳選の逃げないレース ${lo.length}R）`;
  let s='<div class="card"><b>かなり確度高い逃げ（1コース1着確率80%以上）</b>'+row('実際に逃げ切った',c(hi,x=>x.w===1),hi.length,REF.hi)+'</div>';
  s+='<div class="card"><b>厳選・逃げないレース（1コース1着確率20%未満）</b>'+row('実際に1コース以外が勝った',c(lo,x=>x.w!==1),lo.length,REF.lo)
    +row('うち本命(確率1位)が1着',c(lostHit,x=>x.w===x.o[0]),lostHit.length,REF.lo_head)
    +row('うち本命・次点のどちらかが1着',c(lostHit,x=>x.o.includes(x.w)),lostHit.length,REF.lo_head2)+'</div>';
  $('out3').innerHTML=s;
}
fetch('/nige-data.json').then(r=>r.json()).then(j=>{D=j;render()});
document.addEventListener('change',e=>{if(e.target.id==='per3')render()});
"""


def pick_body(hi_list, lo_list):
    """逃げ判定係の「今日の極端なレース」(今日・明日の厳選レース一覧+この基準自体の過去集計)。一覧は静的、集計はnige-data.jsonを流用"""
    def link(x):
        return f"/{x['date']}/{x['jcd']}/{x['race']:02d}-turn.html"
    hi_cards = "".join(
        f'<a class="boat" href="{link(x)}">{chip(x["waku1"])}<div><b>{VENUES[x["jcd"]]} {x["race"]}R</b> '
        f'<span class="sub">締切{x["deadline"]}・1コース1着確率{x["nige"]:.0%}</span></div></a>'
        for x in sorted(hi_list, key=lambda x: -x["nige"]))
    def cand_block(c, label):
        return (f'<div style="display:flex;gap:10px;width:100%">{chip(c["waku"])}<div style="flex:1">'
                f'<span class="sub">{label}・確率{c["prob"]:.0%}{"・" + c["move"] if c["move"] else ""}</span>'
                f'<p class="sub" style="margin:2px 0 0;color:var(--tx)">{html.escape("。".join(c["lines"]))}。</p></div></div>')
    lo_cards = "".join(
        f'<a class="boat" href="{link(x)}" style="flex-direction:column;align-items:flex-start;gap:6px">'
        f'<div><b>{VENUES[x["jcd"]]} {x["race"]}R</b> <span class="sub">締切{x["deadline"]}・1コース1着確率{x["nige"]:.0%}</span></div>'
        + cand_block(x["cands"][0], "本命") + cand_block(x["cands"][1], "次点") + '</a>'
        for x in sorted(lo_list, key=lambda x: x["nige"]))
    NONE_MSG = '<p class="sub">現在、該当レースはありません。</p>'
    opt = lambda pairs: "".join(f'<option value="{v}">{t}</option>' for v, t in pairs)
    sel = 'style="font-size:15px;padding:6px;border-radius:8px;border:1px solid var(--bd);background:var(--card);color:var(--tx);width:100%"'
    js = (PICK_JS.replace("__VENUES__", json.dumps(VENUES, ensure_ascii=False)).replace("__REF__", json.dumps(PICK_REF, ensure_ascii=False))
          .replace("__HI__", str(PICK_HI)).replace("__LO__", str(PICK_LO)))
    return ('<p class="sub">今日・明日の確定済み予想(展示反映後)から、1コースの1着確率が極端に高い/低いレースだけを抜き出しています。'
              'それ以外の帯は「よくわからない」として対象外です。厳選レースの頭は、本命(確率1位)だけだと的中率が低いので次点(確率2位)も併記しています。</p>'
            + f'<h2>かなり確度高い逃げ（1コース1着確率{PICK_HI:.0%}以上）</h2>'
            + f'<div class="card list">{hi_cards or NONE_MSG}</div>'
            + f'<h2>厳選・逃げないレース（1コース1着確率{PICK_LO:.0%}未満）</h2>'
            + f'<div class="card list">{lo_cards or NONE_MSG}</div>'
            + '<h2>この基準自体の成績</h2>'
            + '<div class="card" style="display:grid;grid-template-columns:1fr;gap:8px">'
            + f'<label class="sub">期間<select id="per3" {sel}>{opt([("today", "今日"), ("d7", "直近7日"), ("d30", "直近30日"), ("all", "全期間")])}</select></label>'
            + '</div><p class="sub" id="n3"></p><div id="out3"><p class="sub">読み込み中…</p></div>'
            + '<p class="sub">結果が出たレースのみ集計。「過去の目安」は2022年1月〜2026年9月・約24.5万レースにこの基準をあてた検証値。</p>'
            + f'<script>(()=>{{{js}}})()</script>')


DASH_PLANS = {"pickura": "B級イン・裏の穴", "pickbin": "B級イン・2連単"}
SHADOW_LABELS = {"pickoutfav": "外の本命", "pickfav": "イン頭・軽視された2着", "pickgen": "一般職・市場が軽く見る艇", "pickbinc": "B級イン・凪で強敵なし", "pickbint": "B級イン・凪で展示1位",
                 "pickbinx": "B級イン・絞り込み", "pickin": "内・2連単・逆張り", "pick21": "2差し1残し・2連単2-1",
                 "pick21t": "2差し1残し・3連単2-1-□", "pick6a": "6コースだけA級・2連単",
                 "pick2tan": "外・2連単", "pickwin": "外の1着専門", "pickinwin": "インの1着専門"}   # 立説中(総合収支に含めない)。並びが優先度(上ほど有望)
# 3連単(pick2)は実オッズで良い結果が出てないためダッシュボードには出さない。
# bet.py側の集計(bets-data.json)は変わらず続けているので、見たくなれば/ops/pick2.htmlで確認できる。

UPCOMING_JS = r"""
function renderUpcoming(el, U, PL, VN, only){
  const rows=U.filter(x=>!only||(Array.isArray(only)?only.includes(x.p):x.p===only));
  if(!rows.length){ el.innerHTML='<div class="card"><b>これから</b><p class="sub" style="margin:4px 0 0">締切前に決めた買い目はまだありません(締切5分前に候補、2分前に確定します)。</p></div>'; return; }
  el.innerHTML='<div class="card"><b>これから</b> <span class="sub">締切前に決めた買い目・結果待ち</span>'+rows.map(x=>
    `<div class="boat" style="flex-direction:column;align-items:flex-start;gap:2px"><div><b>${x.t} ${VN[x.v]} ${x.r}R</b>`+
    (x.st?` <span class="lab" style="background:${x.st==='買う'?'#1E9E6A':x.st==='確定'?'#7A5AE0':x.st==='見送り'?'#C0504D':'#9aa0a8'}">${x.st}</span>`:'')+
    ((only&&!Array.isArray(only))?'':` <span class="sub">${PL[x.p]||x.p}</span>`)+`</div><div>`+
    x.tk.map(([c,u,role,o])=>{const mk=(role||'').includes('【');   // 絞り込み候補の印がある頭は目立たせる
      return `<span style="${mk?'background:var(--mark);border-radius:6px;padding:1px 4px':''}"><span class="tri-chip" style="font-size:15px">${c}</span> <span class="sub">${mk?'★':''}${role?role+' ':''}${(u*100).toLocaleString()}円${o?'・'+o+'倍':''}</span></span>`;}).join('　')+
    `</div></div>`).join('')+'<p class="sub" style="margin:6px 0 0">社員は締切5分前に「候補」、2分前に「確定」。決裁者Aは締切45秒前のオッズで「買う」か「見送り」を決める(それまでは「検討中」)。30秒ごとに自動で更新。</p></div>';
}
"""

FLOW_JS = r"""
// 運用の流れ図: 今日のレースが今どの段階にいるか
function renderFlow(el, F, VN){
  const D=F.races||[];
  const steps=[
    ['pre','① 展示・予想','締切30分前から。展示が出ると予想が確定する'],
    ['prop','② 社員が提案','締切5分前。社員が買い目の候補を出す'],
    ['kessai','③ 決裁中','締切2分前に社員が確定 → 決裁者Aが45秒前のオッズを待って判断'],
    ['decided','④ 決定','締切45秒前。決裁者Aが「買う」か「見送り」を決めた'],
    ['result','⑤ 結果','買ったレースの当たり・はずれ(直近1時間)']];
  const chip=x=>{
    const rr=String(x.r).padStart(2,'0'), href=`/${F.d}/${x.v}/${rr}-bet.html`;
    let tag='', bg='var(--card)', bd='var(--bd)';
    if(x.ph==='pre') tag=x.ex?'展示済':'展示待ち';
    if((x.ph==='prop'||x.ph==='kessai')&&x.lean){ tag='Aが買いそう(まだ決定前)'; bd='#7A5AE0'; }
    const rs=x.race?(x.race>=5?`・結果待ち(締切から${x.race}分)`:'・レース中'):'';   // 締切5分を過ぎたら結果を取りに行っている最中
    if(x.ph==='decided'){ if(x.buy){ tag=`買う ${x.st.toLocaleString()}円`+rs; bg='rgba(30,158,106,.14)'; bd='#1E9E6A'; }
                          else { tag='見送り'+rs; } }
    if(x.c5 && tag) tag+='・5分前の判断';
    if(x.ph==='result'){ const w=x.ret>0, d=x.ret-x.st; tag=(w?'✅ 的中 ':'❌ ')+(d>=0?'+':'')+d.toLocaleString()+'円'; bg=w?'rgba(30,158,106,.14)':'transparent'; bd=w?'#1E9E6A':'var(--bd)'; }
    return `<a href="${href}" style="display:inline-flex;flex-direction:column;margin:3px;padding:4px 8px;border:1.5px solid ${bd};background:${bg};border-radius:8px;text-decoration:none;color:var(--tx);line-height:1.3">`+
      `<span style="font-size:13px"><b>${VN[x.v]||x.v}${x.r}R</b> <span class="sub">${x.t}</span></span>`+(tag?`<span class="sub" style="font-size:11.5px">${tag}</span>`:'')+`</a>`;
  };
  el.innerHTML='<div class="card"><b>いまの流れ</b> <span class="sub">'+F.at+'時点・30秒ごとに更新。レースを押すと買い目</span>'+
    steps.map(([k,t,d],i)=>{const xs=D.filter(x=>x.ph===k), on=xs.length>0;
      return (i?'<div style="text-align:center;color:var(--sub);line-height:1;margin:2px 0">▼</div>':'')+
        `<div style="border:1.5px solid ${on?'var(--tx)':'var(--bd)'};border-radius:10px;padding:6px 8px;opacity:${on?1:.55}">`+
        `<div><b>${t}</b> <span class="sub">${xs.length}レース</span></div><div class="sub" style="font-size:11.5px">${d}</div>`+
        (on?`<div style="margin-top:2px">${xs.map(chip).join('')}</div>`:'')+`</div>`;}).join('')+'</div>';
}
"""

CHART_JS = r"""
// 日ごとの損益: 累積の折れ線 + 日別の棒(0を境に上下) + タップで日の詳細 + 表
const WD='日月火水木金土';
function mdw(d){const t=new Date(+d.slice(0,4),+d.slice(4,6)-1,+d.slice(6));return `${+d.slice(4,6)}/${+d.slice(6)}(${WD[t.getDay()]})`;}
function sgn(n){return (n>0?'+':'')+n.toLocaleString()+'円';}
function pnlCharts(el, days){
  // days: [{d, st, ret, n, hit}] 日付順
  if(!days.length){ el.innerHTML='<p class="sub">まだ実績がありません</p>'; return; }
  let cum=0; const pts=days.map(x=>{cum+=x.ret-x.st; return {...x, pl:x.ret-x.st, cum};});
  const pct=(r,s)=>{if(!s) return 0; const v=r/s*100; return v<100?Math.floor(v):Math.round(v);};
  const W=600, H1=130, H2=90, n=pts.length, step=W/n, uid='c'+Math.random().toString(36).slice(2,8);
  const cx=i=>step*(i+0.5);
  const cmin=Math.min(0,...pts.map(p=>p.cum)), cmax=Math.max(0,...pts.map(p=>p.cum)), cr=(cmax-cmin)||1;
  const cy=v=>6+(cmax-v)/cr*(H1-12);
  const line=`0,${cy(0).toFixed(1)} `+pts.map((p,i)=>`${cx(i).toFixed(1)},${cy(p.cum).toFixed(1)}`).join(' ');   // 0円から始める
  const pmax=Math.max(1,...pts.map(p=>Math.abs(p.pl))), mid=H2/2, by=v=>mid-v/pmax*(mid-4);
  const bw=Math.max(2,Math.min(26,step-2));
  const bars=pts.map((p,i)=>{const y=by(p.pl), top=Math.min(y,mid), h=Math.max(1.5,Math.abs(y-mid));
    return `<rect x="${(cx(i)-bw/2).toFixed(1)}" y="${top.toFixed(1)}" width="${bw.toFixed(1)}" height="${h.toFixed(1)}" rx="2" fill="var(${p.pl>=0?'--gain':'--loss'})"/>`;}).join('');
  const hits=pts.map((p,i)=>`<rect data-i="${i}" x="${(i*step).toFixed(1)}" y="0" width="${step.toFixed(1)}" height="100%" fill="transparent"/>`).join('');
  const last=pts[n-1];
  el.innerHTML=
    `<div class="sub" style="display:flex;justify-content:space-between"><span>累計損益の推移</span><span>最高 ${sgn(cmax)}</span></div>`+
    `<svg id="${uid}a" viewBox="0 0 ${W} ${H1}" width="100%" height="${H1}" preserveAspectRatio="none" style="touch-action:pan-y">`+
      `<line x1="0" x2="${W}" y1="${cy(0)}" y2="${cy(0)}" stroke="var(--sub)" stroke-width="1" stroke-dasharray="3,3" vector-effect="non-scaling-stroke"/>`+
      `<line class="gd" x1="0" x2="0" y1="0" y2="${H1}" stroke="var(--sub)" stroke-width="1" vector-effect="non-scaling-stroke" visibility="hidden"/>`+
      `<polyline points="${line}" fill="none" stroke="var(--ac)" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" vector-effect="non-scaling-stroke"/>`+
      hits+`</svg>`+
    `<div class="sub" style="display:flex;justify-content:space-between;margin-bottom:6px"><span>最低 ${sgn(cmin)}</span><span>${n}日分</span></div>`+
    `<div class="sub">日別の損益 <span style="color:var(--gain)">■</span>プラス <span style="color:var(--loss)">■</span>マイナス</div>`+
    `<svg id="${uid}b" viewBox="0 0 ${W} ${H2}" width="100%" height="${H2}" preserveAspectRatio="none" style="touch-action:pan-y">`+
      `<line x1="0" x2="${W}" y1="${mid}" y2="${mid}" stroke="var(--bd)" stroke-width="1" vector-effect="non-scaling-stroke"/>`+
      `<line class="gd" x1="0" x2="0" y1="0" y2="${H2}" stroke="var(--sub)" stroke-width="1" vector-effect="non-scaling-stroke" visibility="hidden"/>`+
      bars+hits+`</svg>`+
    `<div class="sub" style="display:flex;justify-content:space-between"><span>${mdw(pts[0].d)}</span><span>${mdw(last.d)}</span></div>`+
    `<div id="${uid}i" class="card" style="margin:8px 0 4px;padding:8px 10px;background:var(--off)"></div>`+
    `<details><summary class="sub">日別の表を見る</summary><div style="overflow-x:auto"><table style="width:100%;border-collapse:collapse;font-size:12px;margin-top:6px;white-space:nowrap">`+
      `<tr class="sub" style="text-align:right"><th style="text-align:left">日付</th><th>レース</th><th>的中</th><th>的中率</th><th>投資</th><th>払戻</th><th>損益</th><th>回収率</th><th>累計</th></tr>`+
      pts.slice().reverse().map(p=>`<tr style="text-align:right;border-top:1px solid var(--bd)"><td style="text-align:left">${mdw(p.d)}</td><td>${p.n}</td><td>${p.hit}</td><td>${p.n?Math.round(p.hit/p.n*100):0}%</td>`+
        `<td>${p.st.toLocaleString()}</td><td>${p.ret.toLocaleString()}</td><td style="font-weight:700">${sgn(p.pl)}</td><td>${pct(p.ret,p.st)}%</td><td>${sgn(p.cum)}</td></tr>`).join('')+
    `</table></div></details>`;
  const info=document.getElementById(uid+'i');
  const show=i=>{const p=pts[i];
    info.innerHTML=`<b>${mdw(p.d)}</b>　損益 <b>${sgn(p.pl)}</b>（回収率 ${pct(p.ret,p.st)}%）<br>`+
      `<span class="sub">${p.n}レース・的中 ${p.hit}（${p.n?Math.round(p.hit/p.n*100):0}%）・投資 ${p.st.toLocaleString()}円 → 払戻 ${p.ret.toLocaleString()}円・累計 ${sgn(p.cum)}</span>`;
    for(const k of ['a','b']){const g=document.querySelector('#'+uid+k+' .gd'); g.setAttribute('x1',cx(i)); g.setAttribute('x2',cx(i)); g.setAttribute('visibility','visible');}
  };
  for(const k of ['a','b']) document.getElementById(uid+k).addEventListener('pointermove',e=>{const r=e.target.closest('rect[data-i]'); if(r) show(+r.dataset.i);});
  for(const k of ['a','b']) document.getElementById(uid+k).addEventListener('click',e=>{const r=e.target.closest('rect[data-i]'); if(r) show(+r.dataset.i);});
  show(n-1);
}
"""

PLAN_SINCE = {"pick2": bet_mod.PICK2_LOGIC_SINCE, "pick2tan": bet_mod.PICK2TAN_LOGIC_SINCE,
              "pickin": bet_mod.PICKIN_LOGIC_SINCE, "pickbin": bet_mod.PICKBIN_LOGIC_SINCE,
              "pick6a": bet_mod.PICK6A_LOGIC_SINCE, "pick21": bet_mod.PICK21_LOGIC_SINCE,
              "pick21t": bet_mod.PICK21_LOGIC_SINCE, "pickbinx": bet_mod.PICKBINX_LOGIC_SINCE,
              "pickbinc": bet_mod.PICKBINC_LOGIC_SINCE, "pickbint": bet_mod.PICKBINT_LOGIC_SINCE,
              "pickura": bet_mod.PICKURA_LOGIC_SINCE,
              "sankabin": bet_mod.SANKA_LOGIC_SINCE, "sankagap": bet_mod.SANKA_LOGIC_SINCE,
              "pickgen": bet_mod.GEN_LOGIC_SINCE,
              "pickfav": bet_mod.FAV_LOGIC_SINCE,
              "pickoutfav": bet_mod.OUTFAV_LOGIC_SINCE}
SANKA_LABELS = {"sankabin": "参加枠・自信のB級イン", "sankagap": "参加枠・市場より強いイン"}
ALL_PLAN_LABELS = {"pick2": "外・3連単", **DASH_PLANS, **SHADOW_LABELS, **SANKA_LABELS}   # 詳細ページ用。pick2はダッシュボード非表示だがページ自体は残す



# ===== 予想組織図 =====
# 試験用買い目の収支を「予想する子たちの組織」として見せる。
# 最上位に最終決裁者、その下に情報部(見立てを出すだけで買わない係)と買い目予想部(部長=買い目の型、部員=絞り込み)。
# 数字はすべて bets-data.json(実際に記録した買い目の精算)から出す。情報部の静的な数字は確定オッズでの検証値。

def robot_svg(color, acc="antenna", size=56, badge=False, dim=False):
    """ロボットのキャラ(インラインSVG)。acc: antenna / crown / glasses / headset / visor / radar"""
    eye = "#7FE3FF"
    top = {
        "crown": '<polygon points="19,13 22,1 29,8 32,0 35,8 42,1 45,13" fill="#F2C230" stroke="#B8901A" stroke-width="1"/>',
        "radar": f'<path d="M22 9 A12 12 0 0 1 42 9" fill="none" stroke="{color}" stroke-width="2.5"/><path d="M26 10 A7 7 0 0 1 38 10" fill="none" stroke="{color}" stroke-width="2.5"/><line x1="32" y1="6" x2="32" y2="13" stroke="{color}" stroke-width="2.5"/>',
    }.get(acc, f'<line x1="32" y1="4" x2="32" y2="13" stroke="{color}" stroke-width="2.5"/><circle cx="32" cy="4" r="3.2" fill="{color}"/>')
    face = {
        "glasses": f'<circle cx="25" cy="28" r="5.6" fill="none" stroke="#fff" stroke-width="1.6"/><circle cx="39" cy="28" r="5.6" fill="none" stroke="#fff" stroke-width="1.6"/><line x1="30.6" y1="28" x2="33.4" y2="28" stroke="#fff" stroke-width="1.6"/>',
        "headset": f'<path d="M10 28 A22 22 0 0 1 54 28" fill="none" stroke="#2B2F36" stroke-width="3"/><path d="M54 32 Q54 42 44 42" fill="none" stroke="#2B2F36" stroke-width="2"/><circle cx="43" cy="42" r="2.2" fill="#2B2F36"/>',
        "visor": '<rect x="17" y="24" width="30" height="8" rx="4" fill="#FF6B6B" opacity=".85"/>',
    }.get(acc, "")
    star = ('<polygon points="32,50 34,55 39.5,55 35,58.3 36.8,63 32,60 27.2,63 29,58.3 24.5,55 30,55" fill="#F2C230"/>'
            if badge else "")
    return (f'<svg viewBox="0 0 64 64" width="{size}" height="{size}" aria-hidden="true" style="flex:none{";opacity:.55;filter:grayscale(.6)" if dim else ""}">'
            + top
            + f'<rect x="6" y="23" width="5" height="12" rx="2.5" fill="{color}"/><rect x="53" y="23" width="5" height="12" rx="2.5" fill="{color}"/>'
            f'<rect x="10" y="12" width="44" height="34" rx="11" fill="{color}"/>'
            '<rect x="16" y="18" width="32" height="21" rx="7" fill="#17202B"/>'
            f'<circle cx="25" cy="28" r="3.3" fill="{eye}"/><circle cx="39" cy="28" r="3.3" fill="{eye}"/>'
            f'<rect x="28" y="33.5" width="8" height="2" rx="1" fill="{eye}"/>'
            + face
            + f'<rect x="18" y="47" width="28" height="16" rx="6" fill="{color}" opacity=".8"/>'
            + star + '</svg>')


def _plan_status(pk):
    if pk in bet_mod.OPS_PLANS:
        return "運用中"
    if pk in bet_mod.SANKA_PLANS:
        return "参加枠"
    if pk in bet_mod.SHADOW_PLANS:
        return "立説中"
    return "休止"


ORG_KESSAI = dict(id="kessai", name="最終決裁者", color="#7A5AE0", acc="crown",
                  role="レースごとに、どの部の提案を採るか(全部見送りも含めて)決める")
ORG_INFO = [
    dict(id="jisseki", name="実績予想くん", role="本予想(過去の成績から1着確率・展開・3連単確率)", color="#2A8C82", acc="glasses",
         stat="インの勝率はほぼピッタリ"),
    dict(id="gbm", name="実績予想くん2号", role="オッズを見ない1着確率(GBM)", color="#3D7FD0", acc="glasses",
         stat="市場が軽く見る外の艇を見つける"),
    dict(id="market", name="市場オッズ係", role="オッズから「みんなが思う確率」と券種の値段", color="#D9861A", acc="headset",
         stat="全体では一番正確"),
    dict(id="nige", name="逃げ判定係", role="イン逃げ型か外頭型か、本物のB級インか", color="#C2533A", acc="visor",
         stat="1か外かの当たり66%"),
    dict(id="chokuzen", name="直前情報係", role="展示タイム・展示ST・風・波・進入を集めて渡す", color="#5B6B80", acc="radar",
         stat="単独では効かない・材料係"),
]
def _org_page(title, path, body, upcoming=None):
    """組織図系のページ。upcoming: 「これから」に出すプラン(Noneなら出さない、[]なら全運用プラン)"""
    js = (ORG_JS.replace("__ORG__", json.dumps(_org_json(), ensure_ascii=False))
                .replace("__VENUES__", json.dumps(VENUES, ensure_ascii=False)))
    js = UPCOMING_JS + FLOW_JS + CHART_JS + js
    if 'id="flow"' in body:
        js += ("const loadFlow=()=>fetch('/flow.json',{cache:'no-store'}).then(r=>r.json()).then(f=>renderFlow($('flow'),f,VN)).catch(()=>{});"
               "loadFlow();setInterval(loadFlow,30000);")
    if upcoming is not None:
        only = upcoming or list(bet_mod.OPS_PLANS)
        js += (f"const loadUp=()=>fetch('/bets-upcoming.json',{{cache:'no-store'}}).then(r=>r.json()).then(u=>renderUpcoming($('up'),u,ORG.labels,VN,"
               f"{json.dumps(only)})).catch(()=>{{}});loadUp();setInterval(loadUp,30000);")
    return page(title, body + f'<script>{js}</script>', "", path, noindex=True)


def _room_head(color, acc, name, role, badge=False, back="/ops.html", back_label="組織図に戻る"):
    return (f'<a class="back-lk" href="{back}">← {back_label}</a>'
            f'<div class="room-head">{robot_svg(color, acc, 76, badge)}<div><h1 style="margin:0">{name}</h1>'
            f'<span class="sub">{role}</span></div></div>')


DISPLAY_SINCE = "20261018"   # サイトの成績に出すのはこの日から(決裁者Aを直した日。前の記録は data/ に残すだけ)
ORG_SINCE = bet_mod.PICKURA_LOGIC_SINCE   # 組織(提案ごとの記録・決裁者)の集計開始日
GROUP_COLOR = {"in": "#2F6BD8", "in.B": "#2F6BD8", "in.A": "#5B8DEF",
               "out": "#B0457A", "out.c2": "#3C8C4E", "out.c34": "#B0457A", "out.c56": "#8A6A2E"}
# ③の箱ごとに、どの説(プラン)が入りうるか。ここに無くても自信度の表や記録に出てきた箱は足す
TREE_SKELETON = {
    "in.B": ["pickinwin", "pickbin", "pickbinc", "pickbint", "pickbinx", "pickin", "pick6a", "pickfav", "pickgen", "sankabin", "sankagap"],
    "in.A": ["pickinwin", "pickin", "pick6a", "pickfav", "pickgen", "sankagap"],
    "out.c2": ["pickura", "pickgen", "pickoutfav"],
    "out.c34": ["pickura", "pickwin", "pickgen", "pickoutfav"],
    "out.c56": ["pickura", "pickgen", "pickoutfav"],
}
URA_TAGS = {"out.c2": ["tagM", "tagQ"], "out.c34": ["tagM", "tagQ", "tagW"], "out.c56": ["tagM", "tagQ"]}


def _tree_nodes():
    """木の箱の一覧 {id: dict(parent, label, level, color, plan, conf...)}。自信度は data/org/confidence.json"""
    conf = org_tree.load_confidence()
    ids = {"in", "out"} | set(TREE_SKELETON)
    for g, plans in TREE_SKELETON.items():
        ids |= {f"{g}.{pk}" for pk in plans}
    for g, tags in URA_TAGS.items():
        ids |= {f"{g}.pickura.{t}" for t in tags}
    ids |= set(conf)
    nodes = {}
    for nd in ids:
        p = nd.split(".")
        plan = p[2] if len(p) >= 3 else None
        label = (org_tree.NODES.get(nd) or (org_tree.TAG_LABEL.get(p[-1]) if len(p) == 4 else None)
                 or ALL_PLAN_LABELS.get(plan, plan))
        c = conf.get(nd, {})
        nodes[nd] = dict(parent=".".join(p[:-1]) or None, label=label, level=len(p) + 1, plan=plan,
                         color=GROUP_COLOR.get(".".join(p[:2]), "#6B7079"),
                         status=_plan_status(plan) if plan else "",
                         conf=c.get("conf"), n=c.get("n", 0), roi=c.get("roi"),
                         hit_rate=c.get("hit_rate"), avg_mult=c.get("avg_mult"))
    order = {pk: i for i, pk in enumerate(ORG_PLANS_ORDER)}
    for nd, x in nodes.items():
        x["children"] = sorted([k for k, y in nodes.items() if y["parent"] == nd],
                               key=lambda k: (order.get(k.split(".")[2], 99) if k.count(".") == 2 else 0, k))
    return nodes


ORG_PLANS_ORDER = ["pickbin", "pickbinc", "pickbint", "pickbinx", "pickin", "pick6a", "pickfav", "pickgen", "pickoutfav", "sankabin", "sankagap",
                   "pickura", "pick21", "pick21t", "pick2tan", "pick2"]


def _org_json():
    """JSに渡す組織データ(木の箱・各プランの名前と集計開始日)"""
    meta = {}
    try:
        meta = {k: v for k, v in json.loads(org_tree.CONF_P.read_text()).items() if k != "nodes"}
    except Exception:
        pass
    return dict(since={**PLAN_SINCE, "kessai": ORG_SINCE, "kessai_r": ORG_SINCE, "flex": ORG_SINCE, "setsuD": ORG_SINCE, "hot3": ORG_SINCE, "uraM": URA_M_SINCE, "uraM2": URA_M_SINCE, "outW": OUTW_SINCE, "inW": OUTW_SINCE, "uraF": OUTW_SINCE, "kessaiC": KESSAI_C_SINCE, "inSec": OUTW_SINCE, "kessaiB": KESSAI_C_SINCE, "lateE2": INTERN_SINCE, "lateE3": INTERN_SINCE, "lateE23": INTERN_SINCE, "pickgenE": EDU_SINCE, "sanwari": SANWARI_SINCE, "kessaiN": NOLEAK_SINCE, "e45": E45_SINCE, "kessaiK": TUNE_SINCE, "outMae": TUNE_SINCE}, orgSince=ORG_SINCE, ops=list(bet_mod.OPS_PLANS),
                labels={**ALL_PLAN_LABELS, "kessai": "決裁者A(自信度型)", "flex": "決裁者B(柔軟型)", "setsuD": "説D 1-3/1-4", "hot3": "3連単の熱い一点", "uraM": "裏の穴×来そう一致", "uraM2": "決裁者A・一致で2倍", "outW": "外の1着専門(3・4コース頭)", "inW": "インの1着専門(嫌われたイン)", "uraF": "裏の穴×1着専門の後押し", "kessaiC": "決裁者C(重ね型・記録だけ)", "kessaiB": "決裁者B(厳選型・記録だけ)", "inSec": "インの2着専門(本命型)", "lateE2": "インターンE2(2連単)", "lateE3": "インターンE3(2連単・低オッズ)", "lateE23": "インターンE2(3連単)", "pickgenE": "一般職(研修後)", "sanwari": "3割4倍", "kessaiN": "決裁者A(漏れなし版・記録だけ)", "e45": "45秒前の先回り", "kessaiK": "決裁者A改(実績で手直し・記録だけ)", "outMae": "外×進入変化(3・4コース頭)"}, nodes=_tree_nodes(), confMeta=meta)


ORG_JS = r"""
const ORG=__ORG__, VN=__VENUES__;
let D=[];
const $=id=>document.getElementById(id), yen=n=>n.toLocaleString();
const sg=n=>(n>=0?'+':'')+yen(n)+'円';
const pc=(r,s)=>{if(!s) return '-'; const v=r/s*100; return (v<100?Math.floor(v):Math.round(v))+'%';};
const anc=n=>{const p=n.split('.'), o=[]; for(let i=p.length;i>0;i--) o.push(p.slice(0,i).join('.')); return o;};
// プランの記録(運用・立説の買い目そのもの)
function aggPlans(pks){
  const by={}; let n=0,hit=0,st=0,ret=0;
  for(const x of D){ for(const pk of pks){
    if(x.d<ORG.since[pk]) continue; const v=x.s[pk]; if(!Array.isArray(v)) continue;
    n++; hit+=v[1]>0?1:0; st+=v[0]; ret+=v[1];
    const g=(by[x.d]=by[x.d]||{st:0,ret:0,n:0,hit:0}); g.st+=v[0]; g.ret+=v[1]; g.n++; g.hit+=v[1]>0?1:0; } }
  return {n,hit,st,ret,days:Object.keys(by).sort().map(d=>({d,...by[d]}))};
}
// 箱の記録: その箱より下の提案(頭ごとに分けた買い目)の合計。a=決裁者に採用された分
function aggNode(node){
  const by={}; let n=0,hit=0,st=0,ret=0,an=0,ahit=0,ast=0,aret=0;
  for(const x of D){ if(x.d<ORG.orgSince||!x.pp) continue;
    for(const [leaf,tags,s,r,c,ad] of x.pp){
      const ns=new Set([leaf,...tags].flatMap(anc)); if(!ns.has(node)) continue;
      n++; hit+=r>0?1:0; st+=s; ret+=r;
      if(ad){an++; ahit+=r>0?1:0; ast+=s; aret+=r;}
      const g=(by[x.d]=by[x.d]||{st:0,ret:0,n:0,hit:0}); g.st+=s; g.ret+=r; g.n++; g.hit+=r>0?1:0; } }
  return {n,hit,st,ret,an,ahit,ast,aret,days:Object.keys(by).sort().map(d=>({d,...by[d]}))};
}
function board(a){
  if(!a.n) return '<span class="sub">まだ提案なし</span>';
  const roi=(r,s)=>s?`<b style="color:${r>=s?'var(--green)':'var(--red)'}">${pc(r,s)}</b>`:'-';
  return `<span class="sub">提案${a.n}・採用${a.an}・的中${a.hit}｜回収 全</span>${roi(a.ret,a.st)}<span class="sub">・採用</span>${roi(a.aret,a.ast)}`;
}
// 提案の当たり方のタイプ: 一番細かい箱(印があれば印の箱)の過去の的中率で決める
function typeOf(leaf,tags){
  for(const b of [...tags,leaf]) for(const a of anc(b)){ const x=ORG.nodes[a]; if(x&&x.hit_rate!=null) return x.hit_rate>=0.25?'🎯本命型':x.hit_rate>=0.08?'⚖️中穴型':'💣大穴型'; }
  return '？';
}
function kessaiTypes(){
  const days=[...new Set(D.filter(x=>x.pp&&x.pp.length).map(x=>x.d))].sort(), last=days[days.length-1];
  if(!last) return '<span class="sub">まだ記録なし</span>';
  const g={};
  for(const x of D){ if(x.d!==last||!x.pp) continue;
    for(const [leaf,tags,s,r,c,ad] of x.pp){ if(!ad) continue; const t=typeOf(leaf,tags);
      const a=(g[t]=g[t]||{n:0,hit:0,st:0,ret:0}); a.n++; a.hit+=r>0?1:0; a.st+=s; a.ret+=r; } }
  const ks=Object.keys(g).sort();
  if(!ks.length) return `<span class="sub">${+last.slice(4,6)}/${+last.slice(6)}は採用なし</span>`;
  return `<span class="sub">${+last.slice(4,6)}/${+last.slice(6)}(結果が出た分)</span>`+ks.map(t=>{const a=g[t];
    return `<div class="boat" style="padding:4px 0"><div style="flex:1"><b>${t}</b> <span class="sub">${a.n}件・的中${a.hit}</span></div><b style="color:${a.ret>=a.st?'var(--green)':'var(--red)'}">${sg(a.ret-a.st)}</b></div>`;}).join('');
}
// 決裁者が採用したレースの一覧(新しい順)。当たりだけ/全部を切り替え
let KR_ALL=true, KR_N=30;
function kessaiRaces(){
  const rows=D.filter(x=>x.ka&&x.ka.length&&(KR_ALL||x.ka.some(k=>k[4]>0)))
    .sort((a,b)=>(b.d+b.t).localeCompare(a.d+a.t));
  const tg=`<div class="sub" style="margin-bottom:6px"><a href="#" data-kr="all" style="${KR_ALL?'font-weight:700':''}">全部</a>｜<a href="#" data-kr="hit" style="${KR_ALL?'':'font-weight:700'}">当たりだけ</a>　${rows.length}レース</div>`;
  if(!rows.length) return tg+'<span class="sub">まだありません</span>';
  return tg+rows.slice(0,KR_N).map(x=>{
    const rr=String(x.r).padStart(2,'0'), st=x.ka.reduce((a,k)=>a+k[3],0), rt=x.ka.reduce((a,k)=>a+k[4],0);
    return `<div style="border-top:1px solid var(--bd);padding:6px 0"><div style="display:flex;justify-content:space-between">`+
      `<a href="/${x.d}/${x.v}/${rr}-bet.html"><b>${+x.d.slice(4,6)}/${+x.d.slice(6)} ${VN[x.v]||x.v} ${x.r}R</b></a>`+
      `<b style="color:${rt>=st?'var(--green)':'var(--red)'}">${sg(rt-st)}</b></div>`+
      `<div class="sub"><b>買った ${yen(st)}円 → 払戻 ${yen(rt)}円</b>｜結果 ${x.res}（3連単 ${yen(x.pay)}円${x.r2?`・2連単 ${x.r2} ${yen(x.p2)}円`:''}）</div>`+
      x.ka.map(k=>`<div class="sub">${k[4]>0?'✅':'・'} ${typeOf(k[0],[])} ${ORG.labels[k[0].split('.').pop()]||k[0]}｜${k[2]}${k[4]>0?`｜払戻 ${yen(k[4])}円`:''}</div>`).join('')+
      `</div>`;}).join('')+
    (rows.length>KR_N?`<div style="text-align:center;margin-top:6px"><a href="#" data-kr="more">もっと見る</a></div>`:'');
}
document.addEventListener('click',e=>{const a=e.target.closest('[data-kr]'); if(!a) return; e.preventDefault();
  const k=a.dataset.kr; if(k==='more') KR_N+=30; else {KR_ALL=k==='all'; KR_N=30;}
  document.querySelectorAll('[data-stat="kessai-races"]').forEach(el=>el.innerHTML=kessaiRaces());});
// 市場以上に当てているか: 採用した提案の、実際の当たり回数 ÷ オッズから見た当たりの見込み回数
function mqLine(p){
  let q=0,v=0,h=0,n=0; for(const x of D){ const m=x.mq&&x.mq[p]; if(!m) continue; q+=m[0]; v+=m[1]; h+=m[2]; n+=m[3]; }
  if(!n) return '<span class="sub">まだ記録なし</span>';
  const z=v?(h-q)/Math.sqrt(v):0, r=q?h/q:0;
  const w=z>=2?'偶然では出にくい差':z<=-2?'市場より当てられていない':'まだ偶然の範囲';
  return `<b style="color:${r>=1?'var(--green)':'var(--red)'}">${r.toFixed(2)}倍</b> <span class="sub">当たり${h}回／市場の見込み${q.toFixed(1)}回（${n}件）・${w}</span>`;
}
// 決裁者のイン頭・外頭を分けた成績の表
function sideTable(){
  const P=[['kessai','決裁者A'],['kessaiB','決裁者B'],['kessaiC','決裁者C']];
  const g={}; for(const x of D){ if(!x.sd) continue; for(const [p] of P){ const s=x.sd[p]; if(!s) continue;
    for(const k of ['in','out']){ const v=s[k]; if(!v||!v[0]) continue; const a=(g[p+k]=g[p+k]||{n:0,h:0,st:0,ret:0}); a.n++; a.h+=v[1]>0?1:0; a.st+=v[0]; a.ret+=v[1]; } } }
  const cell=a=>a?`<td>${a.n}件・的中${a.h}</td><td style="font-weight:700;color:${a.ret>=a.st?'var(--green)':'var(--red)'}">${pc(a.ret,a.st)}</td><td>${sg(a.ret-a.st)}</td>`:'<td colspan="3" class="sub">まだなし</td>';
  return `<div style="overflow-x:auto"><table style="width:100%;border-collapse:collapse;font-size:12.5px;text-align:right;white-space:nowrap">`+
    `<tr class="sub"><th></th><th colspan="3" style="text-align:center">イン頭</th><th colspan="3" style="text-align:center">外が頭</th></tr>`+
    P.map(([p,l])=>`<tr><td style="text-align:left"><b>${l}</b></td>${cell(g[p+'in'])}${cell(g[p+'out'])}</tr>`).join('')+`</table></div>`;
}
// インターン生と社員の被り: 被った時・被らない時の成績
function ovTable(p){
  const g={}, add=(k,v)=>{const a=(g[k]=g[k]||{n:0,h:0,st:0,ret:0}); a.n++; a.h+=v[1]>0?1:0; a.st+=v[0]; a.ret+=v[1];};
  const sf={};
  for(const x of D){ const v=x.s&&x.s[p]; if(!v||!v[0]) continue; add('all',v); const o=x.ov&&x.ov[p]; if(!o) continue;
    add(o[0]?'arace':'noA',v); if(o[1]) add('acombo',v);
    if(o[2].length){ add('staff',v); for(const s of o[2]){ const a=(sf[s]=sf[s]||{n:0,h:0,st:0,ret:0}); a.n++; a.h+=v[1]>0?1:0; a.st+=v[0]; a.ret+=v[1]; } } else add('nostaff',v); }
  if(!g.all) return '<span class="sub">まだ記録なし</span>';
  const row=(l,a)=>a?`<tr><td style="text-align:left">${l}</td><td>${a.n}</td><td>${a.h}</td><td style="font-weight:700;color:${a.ret>=a.st?'var(--green)':'var(--red)'}">${pc(a.ret,a.st)}</td><td>${sg(a.ret-a.st)}</td></tr>`:'';
  const tops=Object.entries(sf).sort((a,b)=>b[1].n-a[1].n).slice(0,4).map(([s,a])=>row('　└ '+(ORG.labels[s]||s)+'と同じ目',a)).join('');
  return `<div style="overflow-x:auto"><table style="width:100%;border-collapse:collapse;font-size:12px;text-align:right;white-space:nowrap">`+
    `<tr class="sub"><th style="text-align:left"></th><th>レース</th><th>的中</th><th>回収率</th><th>損益</th></tr>`+
    row('全部',g.all)+row('決裁者Aも同じレースを採用',g.arace)+row('決裁者Aと同じ目',g.acombo)+row('決裁者Aは買わない',g.noA)+
    row('社員の誰かと同じ目',g.staff)+tops+row('どの社員とも被らない',g.nostaff)+`</table></div>`;
}
// 社員同士の被り: 同じレースで同じ頭を推した社員がほかにもいるか。単独の時と被った時の成績、よく被る組み合わせ
function staffOv(){
  const one={}, pair={}, ad=(o,k,s,r,a)=>{const x=(o[k]=o[k]||{n:0,h:0,st:0,ret:0,an:0}); x.n++; x.h+=r>0?1:0; x.st+=s; x.ret+=r; x.an+=a?1:0;};
  for(const x of D){ if(x.d<ORG.orgSince||!x.pp) continue;
    const by={}; for(const p of x.pp){ if(p.length<7) continue; (by[p[6]]=by[p[6]]||[]).push(p); }
    for(const ps of Object.values(by)){ const names=[...new Set(ps.map(p=>p[0].split('.').pop()))];
      for(const p of ps){ const nm=p[0].split('.').pop(); ad(one,nm+(names.length>1?'|被り':'|単独'),p[2],p[3],p[5]); }
      if(names.length>1) for(let i=0;i<names.length;i++) for(let j=i+1;j<names.length;j++){
        const k=[names[i],names[j]].sort().join('+'); const best=ps.reduce((a,p)=>p[3]>a?p[3]:a,0);
        const st=ps.filter(p=>[names[i],names[j]].includes(p[0].split('.').pop())).reduce((a,p)=>a+p[2],0)/2;
        ad(pair,k,st,best>0?ps.filter(p=>[names[i],names[j]].includes(p[0].split('.').pop())).reduce((a,p)=>a+p[3],0)/2:0,0); } } }
  const nm=s=>ORG.labels[s]||s, cell=a=>a?`<td>${a.n}</td><td>${a.h}</td><td style="font-weight:700;color:${a.ret>=a.st?'var(--green)':'var(--red)'}">${pc(a.ret,a.st)}</td>`:'<td colspan="3" class="sub">-</td>';
  const staff=[...new Set(Object.keys(one).map(k=>k.split('|')[0]))].sort((a,b)=>((one[b+'|被り']||{}).n||0)-((one[a+'|被り']||{}).n||0));
  if(!staff.length) return '<span class="sub">まだ記録なし</span>';
  const t1=`<div style="overflow-x:auto"><table style="width:100%;border-collapse:collapse;font-size:12px;text-align:right;white-space:nowrap">`+
    `<tr class="sub"><th></th><th colspan="3" style="text-align:center">単独で推した</th><th colspan="3" style="text-align:center">他の社員も同じ頭</th></tr>`+
    `<tr class="sub"><th></th><th>提案</th><th>的中</th><th>回収</th><th>提案</th><th>的中</th><th>回収</th></tr>`+
    staff.map(s=>`<tr><td style="text-align:left">${nm(s)}</td>${cell(one[s+'|単独'])}${cell(one[s+'|被り'])}</tr>`).join('')+`</table></div>`;
  const tp=Object.entries(pair).sort((a,b)=>b[1].n-a[1].n).slice(0,8);
  const t2=`<div class="sub" style="margin-top:8px">よく被る組み合わせ(2人の提案の平均)</div><div style="overflow-x:auto"><table style="width:100%;border-collapse:collapse;font-size:12px;text-align:right;white-space:nowrap">`+
    `<tr class="sub"><th></th><th>レース</th><th>的中</th><th>回収</th></tr>`+
    tp.map(([k,a])=>`<tr><td style="text-align:left">${k.split('+').map(nm).join(' × ')}</td>${cell(a)}</tr>`).join('')+`</table></div>`;
  return t1+t2;
}
// インターン生の一覧: 件数・的中・回収率・損益・直近3日・Aと被った時
function internSum(list){
  const days=[...new Set(D.map(x=>x.d))].sort(), last3=new Set(days.slice(-3));
  const rows=list.map(([p,n])=>{ const a={n:0,h:0,st:0,ret:0,pl4:0}, r3={st:0,ret:0}, ov={st:0,ret:0,n:0};
    for(const x of D){ const v=x.s&&x.s[p]; if(!v||!v[0]) continue; a.n++; a.h+=v[1]>0?1:0; a.st+=v[0]; a.ret+=v[1]; a.pl4+=v[1]/v[0]*4000-4000;
      if(last3.has(x.d)){ r3.st+=v[0]; r3.ret+=v[1]; }
      const o=x.ov&&x.ov[p]; if(o&&o[0]){ ov.n++; ov.st+=v[0]; ov.ret+=v[1]; } }
    return {p,n,a,r3,ov}; }).sort((x,y)=>(y.a.st?y.a.ret/y.a.st:-1)-(x.a.st?x.a.ret/x.a.st:-1));
  const col=(r,s)=>s?`<b style="color:${r>=s?'var(--green)':'var(--red)'}">${pc(r,s)}</b>`:'<span class="sub">-</span>';
  return `<div style="overflow-x:auto"><table style="width:100%;border-collapse:collapse;font-size:12.5px;text-align:right;white-space:nowrap">`+
    `<tr class="sub"><th style="text-align:left">インターン生</th><th>レース</th><th>的中</th><th>回収率</th><th>4,000円なら</th><th>直近3日</th><th>Aと被った時</th></tr>`+
    rows.map(r=>`<tr style="border-top:1px solid var(--bd)"><td style="text-align:left">${r.n}</td><td>${r.a.n}</td><td>${r.a.h}</td><td>${col(r.a.ret,r.a.st)}</td>`+
      `<td>${r.a.st?sg(Math.round(r.a.pl4)):'-'}</td><td>${col(r.r3.ret,r.r3.st)}</td><td>${r.ov.n?col(r.ov.ret,r.ov.st)+`<span class="sub">(${r.ov.n})</span>`:'<span class="sub">-</span>'}</td></tr>`).join('')+
    `</table></div>`;
}
function boardTable(a){
  if(!a.n) return '<p class="sub">まだ提案なし</p>';
  const row=(lab,n,h,s,r)=>`<tr><td style="text-align:left">${lab}</td><td>${n}</td><td>${h}</td><td>${n?Math.round(h/n*100):0}%</td><td>${yen(s)}</td><td>${yen(r)}</td><td style="font-weight:700;color:${r>=s?'var(--green)':'var(--red)'}">${s?pc(r,s):'-'}</td></tr>`;
  return `<div style="overflow-x:auto"><table style="width:100%;border-collapse:collapse;font-size:12.5px;text-align:right;white-space:nowrap">`+
    `<tr class="sub"><th style="text-align:left"></th><th>件数</th><th>的中</th><th>的中率</th><th>投資</th><th>払戻</th><th>回収率</th></tr>`+
    row('全提案',a.n,a.hit,a.st,a.ret)+row('うち採用',a.an,a.ahit,a.ast,a.aret)+row('うち不採用',a.n-a.an,a.hit-a.ahit,a.st-a.ast,a.ret-a.aret)+`</table></div>`;
}
function statLine(a, unit){
  if(!a.n) return '<span class="sub">まだ記録なし</span>';
  return `<b style="color:${a.ret>=a.st?'var(--green)':'var(--red)'}">${pc(a.ret,a.st)}</b> <span class="sub">${a.n}${unit||'件'}・的中${Math.round(a.hit/a.n*100)}%・${sg(a.ret-a.st)}</span>`;
}
function fill(){
  document.querySelectorAll('[data-stat]').forEach(el=>{
    const k=el.dataset.stat;
    if(k==='ops') el.innerHTML=statLine(aggPlans(ORG.ops),'R');
    else if(k==='kessai') el.innerHTML=statLine(aggPlans(['kessai']),'R');
    else if(k==='kessai_r') el.innerHTML=statLine(aggPlans(['kessai_r']),'R');
    else if(k.startsWith('plan:')) el.innerHTML=statLine(aggPlans([k.slice(5)]),'R');
    else if(k.startsWith('node:')) el.innerHTML=board(aggNode(k.slice(5)));
    else if(k.startsWith('table:')) el.innerHTML=boardTable(aggNode(k.slice(6)));
    else if(k==='kessai-types') el.innerHTML=kessaiTypes();
    else if(k==='kessai-races') el.innerHTML=kessaiRaces();
    else if(k.startsWith('mq:')) el.innerHTML=mqLine(k.slice(3));
    else if(k==='side') el.innerHTML=sideTable();
    else if(k==='staff-ov') el.innerHTML=staffOv();
    else if(k.startsWith('ov:')) el.innerHTML=ovTable(k.slice(3));
    else if(k.startsWith('intern-sum:')) el.innerHTML=internSum(JSON.parse(k.slice(11)));
  });
  document.querySelectorAll('[data-pnl]').forEach(el=>{
    const k=el.dataset.pnl;
    pnlCharts(el, (k.startsWith('node:')?aggNode(k.slice(5)):aggPlans(k.split(','))).days);
  });
}
const loadD=()=>fetch('/bets-data.json',{cache:'no-store'}).then(r=>r.json()).then(j=>{D=j;fill()}).catch(()=>{});
loadD(); setInterval(loadD,60000);   // 結果が出たら1分以内に成績へ反映
"""


def _type_html(x):
    t = org_tree.hit_type(x.get("hit_rate"))
    if not t:
        return ""
    mult = f'・当たると平均{x["avg_mult"]:.0f}倍' if x.get("avg_mult") else ""
    return f'<span class="org-stat sub">{t[1]}{t[0]}(的中{x["hit_rate"]:.0%}{mult})</span>'


def _conf_html(x):
    if x.get("conf") is None:
        return '<span class="org-stat sub">自信度 まだなし</span>'
    c = x["conf"]
    col = "var(--green)" if c >= org_tree.ADOPT else "var(--sub)"
    return (f'<span class="org-stat">自信度 <b style="color:{col}">{c:.0%}</b> '
            f'<span class="sub">(過去{x["n"]:,}件・素{x["roi"]:.0%})</span></span>' + _type_html(x))


def _node_tile(nd, x, size=40, cls="org-mini"):
    dim = x["status"] == "休止" or (x.get("conf") is not None and x["conf"] < org_tree.ADOPT)
    acc = "visor" if x["level"] == 5 else "antenna"
    st = f' <span class="sub">{x["status"]}</span>' if x["status"] and x["level"] == 4 else ""
    return (f'<a class="{cls}" href="/org/n/{nd}.html">{robot_svg(x["color"], acc, size, dim=dim)}'
            f'<div><b><span class="lvn">{"①②③④⑤"[x["level"] - 1]}</span>{x["label"]}{st}</b>{_conf_html(x)}'
            f'<span class="org-stat" data-stat="node:{nd}"></span></div></a>')


def _tree_html(nodes, root):
    """root の子から下を木(ul)で描く。③の箱は開閉式(中の④⑤は閉じておく)"""
    def rec(nd):
        x = nodes[nd]
        kids = "".join(f"<li>{rec(k)}</li>" for k in x["children"])
        tile = _node_tile(nd, x, 34 if x["level"] <= 3 else 28)
        if x["level"] == 3 and kids:
            return (f'<details class="org-fold"><summary>{tile}<span class="fold-n sub">{len(x["children"])}つの説 ▼</span></summary>'
                    f'<ul>{kids}</ul></details>')
        return tile + (f"<ul>{kids}</ul>" if kids else "")
    return '<ul class="tree">' + "".join(f"<li>{rec(k)}</li>" for k in nodes[root]["children"]) + "</ul>"


def org_home():
    """トップ(/ops.html): シナリオの木。①最終決裁 → ②イン逃げ/イン負け → ③誰が勝つか → ④説(プラン) → ⑤絞り(印)"""
    k = ORG_KESSAI
    nodes = _tree_nodes()
    nodes["_root"] = dict(children=["in", "out"])
    info = "".join(
        f'<a class="org-mini" href="/org/{x["id"]}.html">{robot_svg(x["color"], x["acc"], 28)}'
        f'<div><b>{x["name"]}</b><span class="sub">{x["stat"]}</span></div></a>' for x in ORG_INFO)
    meta = _org_json()["confMeta"]
    per = f'{jp(meta["period"][0])}〜{jp(meta["period"][1])}' if meta.get("period") else "未作成"
    body = ('<h1>予想組織図</h1>'
            + '<p class="sub" style="margin:0">①決裁 → ②イン逃げ/負け → ③誰が勝つか → ④説 → ⑤絞り。タップでその子の部屋へ(③は開閉)。</p>'
            + '<details class="sub" style="margin:4px 0 8px"><summary>見方</summary>'
              '試験用買い目(お金は賭けていません)を、シナリオの木で並べています。各プランの買い目は頭の艇ごとに「提案」に分けて、頭のコースの箱に入れます。'
              f'同じ頭(同じ結果)を取り合う提案は自信度(推定回収率)が一番高いものだけが上に上がり、決裁者は上がってきた提案のうち自信度{org_tree.ADOPT:.0%}以上を全部採用します(複数OK、無ければ見送り)。'
              f'自信度＝その箱の提案を確定オッズの過去データ({per})で精算した回収率を、件数が少ないほど一つ上の箱の自信度へ寄せた値({org_tree.SHRINK}件で半々)。決裁者の採用線({org_tree.ADOPT:.0%})以上が緑。'
              f'各箱の「提案・採用・的中・回収(全提案/採用分)」は{jp(ORG_SINCE)}からの実戦の記録です。</details>'
            + '<div class="lv">⓪ モニター</div>'
            + f'<a class="org-tile org-boss" href="/org/monitor.html">{_monitor_img(44)}<div><b>モニター</b>'
              '<span class="sub">決裁者A・B・Cを見張って、どれを本命にするか決める</span></div></a>'
            + '<div class="lv">① 最終決裁</div>'
            + _kessai_tiles()
            + '<span class="org-stat sub">参考: Aの再生(確定オッズ) <span data-stat="kessai_r"></span>・v0(全部採用) <span data-stat="ops"></span></span>'
            + _tree_html(nodes, "_root")
            + '<div id="up"></div>'
            + '<h2>情報部 <span class="sub">全部の箱に材料を渡す係(買わない)</span></h2><div class="org-grid2">' + info + '</div>'
            + '<h2>資料室</h2><a class="org-tile" href="/org/archive.html"><div><b>旧プランの記録</b>'
              '<span class="sub">組織図にする前の試験プラン(バランス・イン的中重視など)も含めた全記録を、期間・条件・場で絞って見る</span></div></a>')
    return _org_page("予想組織図", "/ops.html", body, upcoming=["kessai"])


MONITOR = dict(name="モニター", role="組織の一番上。決裁者A・B・Cと別会社ズレ屋の成績を見張って、どれを本命にするか決める(次の判定は11/17)",
               img="/img/monitor_face.jpg")


def _monitor_img(size):
    return f'<img src="{MONITOR["img"]}" alt="モニター" width="{size}" height="{size}" style="border-radius:50%;object-fit:cover;flex:none">'


def _kessai_tiles():
    """決裁者A・C・Bの部屋へのタイル(成績つき)"""
    k = ORG_KESSAI
    rows = (("kessai.html", "決裁者A(自信度型)", "kessai", "自信度103%以上の提案を全部4,000円で採用"),
            ("kessai-c.html", "決裁者C(重ね型・記録だけ)", "plan:kessaiC", "Aと同じ採用で、1着専門の後押しや重なりで金額に強弱"),
            ("kessai-b.html", "決裁者B(厳選型・記録だけ)", "plan:kessaiB", "Aの採用のうち、1着専門の後押しがあるものだけ買う(10/20から)"))
    return "".join(f'<a class="org-tile org-boss" href="/org/{u}">{robot_svg(k["color"], k["acc"], 36)}'
                   f'<div><b>{n}</b><span class="sub">{d}</span><span class="org-stat"><span data-stat="{st}"></span></span></div></a>'
                   for u, n, st, d in rows)


SIDE_CARD = ('<div class="card"><b>イン頭と外が頭を分けた成績</b> <span class="sub">当たり方が違うので分けて見る。'
             'イン頭は数百件、外が頭は千件以上で実力が見える</span><div data-stat="side" style="margin-top:6px"></div></div>')
MQ_CARD = ('<div class="card"><b>市場以上に当てているか</b> <span class="sub">採用した買い目の当たり回数 ÷ 締切前のオッズから見た当たりの見込み回数。'
           '1.0倍なら市場並み。配当の大きさに振られないので、回収率より少ない件数で実力が見える(運用には使わない物差し)</span>'
           '<div style="margin-top:4px">決裁者A <span data-stat="mq:kessai"></span></div>'
           '<div>決裁者B <span data-stat="mq:kessaiB"></span></div></div>')



# 別会社ズレ屋(記録だけ)の買い方。(キー, 名前, 本番を数え始める日, 説明)
ZURE_PLANS = (
    ("matome", "★ズレ屋のまとめ", "20261105", "下の①〜⑤を合わせて買う(重なった目は1回)。確定オッズで2025年 120%・2026年 112%、月の8割がプラス"),
    ("hmo_picks", "①B隠れまくり(オリ展つき)", "20261105", "B級のまくり屋・展示STが遅く見える・オリ展の直線1〜4位の艇が頭、300倍未満(過去2年 131%・116%)"),
    ("ab_picks", "④A・B×鼻で2・3コース頭", "20261105", "堅さA・Bで外比1.2以上のレースは2・3コース頭、点数1.0以上・100倍未満(2026年 A107%・B132%)"),
    ("z2_picks", "②隠れまくり・2着オリ展", "20261105", "B隠れまくりが頭・100倍未満・2着にオリ展の遅い艇なし(オリ展の場。2025年 104%・2026年 119%)"),
    ("z3_picks", "③総合点1.65以上", "20261105", "点数×嗅覚×展示の総合点1.65以上・100倍未満(2025年 112%・2026年 123%、1日10点くらい)"),
    ("z5_picks", "⑤イン頭・点数1.4以上", "20261105", "インが頭・ズレ点数1.4以上・100倍未満(2026年 102%)"),
    ("c6_picks", "⑥仮 大村×コメント", "20261106", "大村だけ。選手コメント(出足がいい等)と記者・モーター評価の係数を点数に掛けて1.5以上・100倍未満(まとめには入れない)"),
    ("hm_picks", "B隠れまくり", "20261105", "B級のまくり屋・展示STが遅く見える艇が頭、100倍未満(過去2年 約95%)"),
    ("soto_picks", "外の嗅覚", "20261104", "外比1.2以上のレースで4〜6コース頭・点数1.0以上・300倍未満(2026年 93%)"),
    ("picks", "ズレ屋(全体)", "20261103", "1着×2着×3着の点数1.3以上・100倍未満を全部(2026年 99%・確定オッズ)"),
)
ZURE_REF_SINCE = "20261020"


def _zure_rows():
    """data/zure から買い方ごとに {キー: {"live": [レース, 点, 当たり, 払戻], "ref": [...], "days": {日付: [点, 払戻]}}}"""
    out = {k: {"live": [0, 0, 0, 0], "ref": [0, 0, 0, 0], "days": {}} for k, *_ in ZURE_PLANS}
    for f in sorted((DATA / "zure").glob("*.json")):
        date = f.stem
        if date < ZURE_REF_SINCE:
            continue
        for v in json.loads(f.read_text()).values():
            if "res" not in v:
                continue
            for k, _, since, _ in ZURE_PLANS:
                pk = v.get(k) or []
                if not pk:
                    continue
                ret = sum(v.get("pay", 0) for x in pk if x[0] == v["res"])
                a = out[k]["live" if date >= since else "ref"]
                a[0] += 1
                a[1] += len(pk)
                a[2] += int(ret > 0)
                a[3] += ret
                if date >= since:
                    dd = out[k]["days"].setdefault(date, [0, 0])
                    dd[0] += len(pk)
                    dd[1] += ret
    return out


def _zure_live_row():
    """リアルタイム記録(購入係が45秒前に決めたまとめ)を、速報の結果と突き合わせる [レース, 点, 当たり, 払戻]"""
    a = [0, 0, 0, 0]
    for f in sorted((DATA / "zure_live").glob("*.json")):
        res = live_result.load(f.stem)
        for k, v in json.loads(f.read_text()).items():
            r = res.get(k) or {}
            m = v.get("matome") or []
            if not m or not isinstance(r.get("combo3t"), str):
                continue
            ret = sum(r.get("payout3t") or 0 for c, _ in m if c == r["combo3t"])
            a[0] += 1
            a[1] += len(m)
            a[2] += int(ret > 0)
            a[3] += ret
    return a


def _roi_chip(st, ret):
    if not st:
        return '<span class="sub">-</span>'
    r = ret / st
    col = "#1f8a4c" if r >= 1 else ("#b26a00" if r >= 0.85 else "#c0392b")
    return f'<b style="color:{col}">{r:.0%}</b>'


def zure_board():
    """モニターの部屋: 別会社ズレ屋の買い方を本番(固定した日から)と参考(その前)で並べる"""
    rows = _zure_rows()
    head = ('<tr style="background:#f3f5f9"><th style="text-align:left">買い方</th><th>本番</th><th>点</th><th>当たり</th>'
            '<th>参考(前)</th><th>当たり</th></tr>')
    body = ""
    for k, nm, since, desc in ZURE_PLANS:
        lv, rf = rows[k]["live"], rows[k]["ref"]
        body += (f'<tr style="border-top:1px solid var(--bd)"><td style="text-align:left"><b>{nm}</b>'
                 f'<span class="sub" style="display:block;font-size:11px">{desc} ・{since[4:6]}/{since[6:]}から本番</span></td>'
                 f'<td>{_roi_chip(lv[1] * 100, lv[3])}</td><td>{lv[1]}</td><td>{lv[2]}</td>'
                 f'<td>{_roi_chip(rf[1] * 100, rf[3])}</td><td>{rf[2]}</td></tr>')
    lv = _zure_live_row()
    body = (f'<tr style="border-top:2px solid var(--bd);background:#fffbea"><td style="text-align:left"><b>★まとめ(リアルタイム記録)</b>'
            '<span class="sub" style="display:block;font-size:11px">購入係が締切45秒前にその場で決めた買い目。上の夜の計算と同じになるはず(ずれたら取りこぼし)</span></td>'
            f'<td>{_roi_chip(lv[1] * 100, lv[3])}</td><td>{lv[1]}</td><td>{lv[2]}</td><td class="sub">-</td><td class="sub">-</td></tr>') + body
    days = sorted({d for k, *_ in ZURE_PLANS for d in rows[k]["days"]})[-7:]
    dtab = ""
    if days:
        dtab = ('<div style="overflow-x:auto;margin-top:8px"><table class="tt" style="width:100%;border-collapse:collapse;font-size:12px;text-align:center">'
                '<tr style="background:#f3f5f9"><th style="text-align:left">日ごと(本番)</th>'
                + "".join(f"<th>{d[4:6]}/{d[6:]}</th>" for d in days) + "</tr>")
        for k, nm, *_ in ZURE_PLANS:
            dtab += f'<tr style="border-top:1px solid var(--bd)"><td style="text-align:left">{nm}</td>'
            for d in days:
                x = rows[k]["days"].get(d)
                dtab += f"<td>{_roi_chip(x[0] * 100, x[1]) if x else '<span class=sub>-</span>'}</td>"
            dtab += "</tr>"
        dtab += "</table></div>"
    return ('<div class="card"><b>別会社ズレ屋(記録だけ・1点100円)</b>'
            '<p class="sub" style="margin:2px 0 6px">市場の見込みと結果のズレだけを学んだモデルと、そこから見つけた「嗅覚」の買い方。'
            'ルールは本番の日に固定して変えない。参考はルールを決める前の分(45秒前のオッズで後から計算)。毎晩まとめて作る。</p>'
            '<div style="overflow-x:auto"><table class="tt" style="width:100%;border-collapse:collapse;font-size:12.5px;text-align:center">'
            + head + body + "</table></div>" + dtab + "</div>")


def _bar(label, v, lo=0.6, hi=1.8, note=""):
    """実際÷市場の棒。1.0に線を引く"""
    pos = lambda x: max(0, min(100, (x - lo) / (hi - lo) * 100))
    col = "#1f8a4c" if v >= 1.1 else ("#c0392b" if v < 0.95 else "#8a93a6")
    left, right = sorted((pos(1.0), pos(v)))
    return (f'<div style="display:flex;align-items:center;gap:8px;margin:3px 0;font-size:12.5px">'
            f'<span style="flex:0 0 46%">{label}</span>'
            f'<span style="flex:1;position:relative;height:12px;background:#eef0f4;border-radius:2px">'
            f'<i style="position:absolute;left:{left}%;width:{right - left}%;top:0;bottom:0;background:{col};border-radius:2px"></i>'
            f'<i style="position:absolute;left:{pos(1.0)}%;top:-2px;bottom:-2px;width:1px;background:#333"></i></span>'
            f'<b style="flex:0 0 38px;text-align:right;color:{col}">{v:.2f}</b></div>'
            + (f'<div class="sub" style="font-size:11px;margin:-2px 0 4px 0">{note}</div>' if note else ""))


RESEARCH = (
    ("B隠れまくり × オリ展の直線", "3〜5コース・B級・まくり率12%以上・展示STが遅く見える艇の1着(実際÷市場、オリ展の9場・3年)",
     (("直線 1〜2位", 1.56, "2024 1.53 / 2025 1.68 / 2026 1.47"), ("直線 3〜4位", 1.42, ""), ("直線 5〜6位", 0.97, "直線が遅いと見込みどおり"),
      ("隠れまくり(全場)", 1.25, "1.29 / 1.21 / 1.24"), ("まくり屋(全部)", 1.02, "見えるまくり屋は値段どおり"))),
    ("荒れのサインは買われすぎ", "外(4〜6コース)の1着(実際÷市場、3年)。見てわかるサインには、みんな飛びつく",
     (("インの展示STが遅い(0.20以上)", 0.90, ""), ("今日はインが弱い", 0.94, ""), ("インがB級", 0.95, ""),
      ("外にまくり屋(15%以上)", 1.02, "まくり屋だけは買われすぎていない"), ("鼻が反応したレース(2026)", 1.24, "隠れ荒れ: 見た目は平和でまくり屋がいる"))),
    ("インのオリ展", "インの1着(実際÷市場、オリ展の場・3年とも同じ向き)。インは値段が正確なので差は小さい",
     (("一周・まわり足が両方1〜2位", 1.04, ""), ("一周1位", 1.04, ""), ("一周5〜6位", 0.96, ""), ("鼻0.8以下 × 一周・まわり足1〜2位", 1.06, "2026年"))),
    ("選手の言葉(大村・3年)", "その艇の1着(実際÷市場)。数字に出ない足の手応え",
     (("「出足がいい」", 1.19, "1.22 / 1.15 / 1.20"), ("「乗り心地がいい」", 1.16, ""), ("「上位」", 1.14, ""),
      ("「弱い」", 0.89, ""), ("当日気配「良くなった」", 0.87, "良くなった話は買われすぎ"), ("モーター評価2点以下", 0.82, ""))),
)
RANK_NOSE = (   # 2026年・ズレ点数1.0以上・100倍未満の回収率(頭のコース別)
    ("A", (("鼻0.8以下", .80, .76, .59), ("0.8〜1.0", .79, .84, .83), ("1.0〜1.2", .76, .75, .90), ("鼻1.2以上", .76, 1.07, .79))),
    ("B", (("鼻0.8以下", .80, .87, .68), ("0.8〜1.0", .80, .93, .92), ("1.0〜1.2", .74, .78, .90), ("鼻1.2以上", .81, 1.32, .85))),
)
DATA_STATUS = (("オリ展", "13場", "平和島・浜名湖・常滑・三国・尼崎・鳴門・丸亀・宮島・下関・若松・芦屋・唐津・大村(桐生は選手ごとの表で未使用)"),
               ("選手コメント", "5場", "大村・宮島(レースごと・過去分あり)、丸亀(前日のコメント)、芦屋・唐津(節の一覧)"),
               ("45秒前のオッズ", "全場", "10/19から"))


def research_notes():
    cards = ""
    for title, sub, bars in RESEARCH:
        cards += (f'<div class="card"><b>{title}</b><p class="sub" style="margin:2px 0 6px">{sub}</p>'
                  + "".join(_bar(a, v, note=n) for a, v, n in bars) + "</div>")
    rn = ""
    for rk, rows in RANK_NOSE:
        rn += (f'<div style="margin-top:6px"><b>{rk}ランク</b><table class="tt" style="width:100%;border-collapse:collapse;font-size:12.5px;text-align:center">'
               '<tr style="background:#f3f5f9"><th style="text-align:left">鼻(外比)</th><th>イン頭</th><th>2・3コース頭</th><th>外頭</th></tr>')
        for nm, a, b, c in rows:
            rn += f'<tr style="border-top:1px solid var(--bd)"><td style="text-align:left">{nm}</td>' + "".join(
                f"<td>{_roi_chip(1, x)}</td>" for x in (a, b, c)) + "</tr>"
        rn += "</table></div>"
    st = "".join(f'<div class="cell"><b>{a} {b}</b><span class="sub">{c}</span></div>' for a, b, c in DATA_STATUS)
    return ('<h2>研究ノート(最近わかったこと)</h2>'
            '<div class="card"><b>今の考え方</b><p class="sub" style="margin:4px 0 0">確率はそのレースの答えではなく、似たレースの平均。'
            '市場も平均で値段をつけるので、勝てるのは「平均とは違う」を見抜ける所だけ。'
            'イン側は値段が正確なので<b>絞る・2・3着で勝負</b>、外側は<b>嗅覚(外比・隠れまくり)×オリ展</b>で狙う。'
            '1.0より上が市場より来ている所。お金にするには約1.33が要る。</p></div>'
            + cards
            + '<div class="card"><b>ランク × 鼻 × 頭のコース</b><p class="sub" style="margin:2px 0 4px">2026年の回収率。'
              'A・Bで鼻1.2以上は2・3コース頭が強い。鼻0.8以下の外頭はどのランクでも弱い(消し)。インの頭はどこでも75〜80%。</p>'
            + rn + "</div>"
            + f'<div class="card"><b>集めているデータ</b><div class="g2" style="margin-top:4px">{st}</div></div>')


def monitor_room():
    body = (f'<a class="back-lk" href="/ops.html">← 組織図に戻る</a>'
            f'<div class="room-head">{_monitor_img(76)}<div><h1 style="margin:0">{MONITOR["name"]}</h1>'
            f'<span class="sub">{MONITOR["role"]}</span></div></div>'
            + '<h2>いま見張っているもの</h2>'
            + '<div class="card"><b>決裁者(本体)</b><p class="sub" style="margin:4px 0 6px">どれもお金は使わず記録だけ。同じレースでそれぞれ判断し、成績を並べる。</p>'
            + _kessai_tiles()
            + '<div style="margin-top:8px"><b>決裁者A</b> <span data-stat="kessai"></span></div>'
            + '<div><b>決裁者C</b> <span data-stat="plan:kessaiC"></span></div></div>'
            + zure_board()
            + research_notes()
            + '<h2>くわしく</h2>'
            + '<details class="card fold"><summary>決裁者Aの成績のくわしい中身</summary><div data-stat="kessai"></div><div data-pnl="kessai" style="margin-top:6px"></div>'
            + SIDE_CARD + MQ_CARD + '</details>'
            + '<details class="card fold"><summary>決裁者Cの成績</summary><div data-stat="plan:kessaiC"></div><div data-pnl="kessaiC" style="margin-top:6px"></div></details>'
            + '<details class="card fold"><summary>今の判断の流れ</summary><div id="flow"></div></details>'
            + '<details class="card fold"><summary>判定の予定</summary><p class="sub" style="margin:4px 0 0">11/17(30日)に、A・Cの成績と社員候補を比べて、'
              '本命の決裁者と社員の入れ替えを決める。ズレ屋の買い方は11月末に1回目の見直し。決め方は運用メモに事前に書いてある。</p></details>'
            + '<details class="card fold"><summary>社員同士の被り</summary><span class="sub">同じレースで同じ頭を推した社員がほかにもいたか。提案1つ4,000円で、採用されたかどうかに関係なく数える</span>'
              '<div data-stat="staff-ov" style="margin-top:6px"></div></details>'
            + '<a class="org-tile" href="/org/intern.html" style="margin-bottom:12px"><div><b>有力インターン生の部屋 →</b><span class="sub">説D・インの2着専門・E2・E3など、社員に上がる前の説</span></div></a>'
            + '<details class="card fold"><summary>社員候補(記録だけ)</summary><p class="sub" style="margin:2px 0 6px">'
              '事前に決めた条件を別の年で確かめて残った買い方。1点1,000円・締切2分前のオッズで判断。成績がよければ社員にする。</p>'
              '<div><b>説D 1-3/1-4</b> <span class="sub">インが堅い(本予想60%以上)時の、8〜12倍で割安な1-3・1-4(2連単)</span></div>'
              '<div data-stat="plan:setsuD"></div>'
              '<div style="margin-top:8px"><b>3連単の熱い一点</b> <span class="sub">混ぜた2連単の確率×3着専門の3着確率で、割安2.0以上・100倍未満</span></div>'
              '<div data-stat="plan:hot3"></div>'
              '<div style="margin-top:8px"><b>裏の穴×来そう一致</b> <span class="sub">決裁者Aが採用した裏の穴のうち、頭の艇が'
              '「イン以外で情報部が一番来そうと見る艇」と同じ時だけ買う(10/20から。過去2年で194%・296%)</span></div>'
              '<div data-stat="plan:uraM"></div>'
              '<div style="margin-top:8px"><b>決裁者A・一致で2倍</b> <span class="sub">決裁者Aの買い方そのままで、上の一致した時だけ金額を2倍</span></div>'
              '<div data-stat="plan:uraM2"></div>'
              '<div style="margin-top:8px"><b>外の1着専門(3・4コース頭)</b> <span class="sub">3・4コースの艇の1着確率を1着専門が市場の1.5倍以上と見る時、'
              'その艇を頭に2連単3点・計4,000円(2着は2着専門の上位3艇、オッズに合わせて配分)。締切45秒前のオッズで判断(10/20から。年をまたいだ確かめで151%・159%)</span></div>'
              '<div data-stat="plan:outW"></div>'
              '<div style="margin-top:8px"><b>インの1着専門(嫌われたイン)</b> <span class="sub">1着専門がインの1着確率を市場の1.7倍以上と見る時、'
              'インを頭に2連単3点・計4,000円(2着は2着専門の上位3艇、オッズに合わせて配分)。10/20から。年をまたいだ確かめで259%・191%</span></div>'
              '<div data-stat="plan:inW"></div>'
              '<div style="margin-top:8px"><b>裏の穴×1着専門の後押し</b> <span class="sub">決裁者Aが採用した裏の穴のうち、1着専門が頭の艇を'
              '市場の1.2倍以上と見る時だけ買う(45秒前のオッズ)。10/20から。過去2年で166%・193%(今の裏の穴は123%・144%)</span></div>'
              '<div data-stat="plan:uraF"></div>'
              '<div style="margin-top:8px"><b>インの2着専門(本命型)</b> <span class="sub">インが頭の2連単1-Xで、1着専門のイン1着確率×2着専門の2着確率×見込みの確定オッズが1.1以上、'
              '見込みの確定オッズ3〜15倍の目を1点1,000円。10/20から。年をまたいだ確かめ(1.1以上)で3〜8倍120%・130%(的中約20%)、8〜15倍118%・118%</span></div>'
              '<div data-stat="plan:inSec"></div></details>'
            + '<div id="up"></div>')
    return _org_page("モニター", "/org/monitor.html", body, upcoming=["kessai"])


def kessai_room():
    k = ORG_KESSAI
    body = (_room_head(k["color"], k["acc"], "決裁者A(自信度型)", "社員の提案を自信度で選んで採用する", back="/org/monitor.html", back_label="モニターの部屋に戻る")
            + '<div id="flow"></div>'
            + '<h2>決裁者A(自信度型)</h2>'
            + '<div class="card"><b>決め方</b><p class="sub" style="margin:4px 0 0">'
              '① 各社員の買い目を頭の艇ごとの「提案」に分け、入った箱の自信度(確定オッズの過去データでの推定回収率)を付ける。印があれば一番細かい印の箱の自信度。<br>'
              f'② 記録が少ない箱は一つ上の箱の自信度へ寄せる({org_tree.SHRINK}件で半々、一番上は控除率並みの{org_tree.PRIOR:.0%})。<br>'
              f'③ 同じ結果を取り合う提案(同じ頭の艇の買い目)同士だけを比べ、自信度が一番高い提案を1つ上げる。提案はどれも1回{org_tree.STAKE:,}円にそろえる。<br>'
              f'④ 上がってきた提案のうち、自信度{org_tree.ADOPT:.0%}以上は全部採用(違う頭なら複数残る)。1つも無ければ見送り。</p>'
              '<p class="sub" style="margin:6px 0 0"><b>r1</b>(〜10/18): 2026年の表・採用105%・締切2分前のオッズで社員が買い目を作る<br>'
              f'<b>r2</b>(10/19): 2025〜2026年の表・採用{org_tree.ADOPT:.0%}・締切45秒前のオッズを「見込みの確定オッズ」'
              '(割安に見える目ほど最後に下がる分を割り引いたもの)に直してから、社員が買い目を作り直す<br>'
              '<b>r3</b>(10/20〜): 3〜4コースの箱に社員「外の1着専門」(1着専門が市場の1.5倍以上と見る3・4コースの艇を頭に2連単3点)を入れ、'
              'イン側の箱に社員「インの1着専門」(1着専門がインを市場の1.7倍以上と見る時)を入れ、'
              '2コースなどの箱で一度も採用されなかった4人(2-1・2-1の3連単・2連単・外の2連単)を組織から外す</p></div>'
            + '<div class="card"><b>今日の採用の中身</b> <span class="sub">当たり方のタイプ別(🎯本命型=的中25%以上・⚖️中穴型=8〜25%・💣大穴型=8%未満)</span>'
              '<div data-stat="kessai-types" style="margin-top:6px"></div></div>'
            + '<div class="card"><b>決裁者Aの成績</b><div data-stat="kessai"></div><div data-pnl="kessai" style="margin-top:6px"></div></div>'
            + SIDE_CARD + MQ_CARD
            + '<div class="card"><b>決裁者Aが採用したレース</b> <span class="sub">新しい順。✅＝当たった提案</span><div data-stat="kessai-races" style="margin-top:6px"></div></div>'
            + '<div class="card"><b>参考: 社員の提案を全部採用した場合</b><div data-stat="ops"></div><div data-pnl="ops" style="margin-top:6px"></div></div>'
            + '<div id="up"></div>')
    return _org_page("決裁者A", "/org/kessai.html", body, upcoming=["kessai"])


def kessai_c_room():
    k = ORG_KESSAI
    body = (_room_head(k["color"], k["acc"], "決裁者C(重ね型・記録だけ)", "Aと同じ採用で、後押しや重なりで金額に強弱をつける", back="/org/monitor.html", back_label="モニターの部屋に戻る")
            + '<h2>決裁者C(重ね型・記録だけ)</h2>'
            + '<div class="card"><b>決め方</b><p class="sub" style="margin:4px 0 0">決裁者Aと同じ提案を採用し、金額に強弱をつける(10/20から)。'
              '1着専門が頭の艇を市場の1.2倍以上と見ていなければ1/4(1,000円)、見ていれば等倍(4,000円)、'
              '自信度が採用ライン以上の提案が同じ頭に2つ以上あればさらに2倍。'
              'そこに足し買いとして、3連単の熱い一点(1点1,000円)を加える(外の1着専門・インの1着専門は10/20からAの社員)。</p>'
              '<p class="sub" style="margin:6px 0 0">過去2年の作り直し(Aの部分): 今のA 114%・123% → 135%・151%、投資は約半分で儲けは多い</p></div>'
            + '<div class="card"><b>決裁者Cの成績</b><div data-stat="plan:kessaiC"></div><div data-pnl="kessaiC" style="margin-top:6px"></div></div>'
            + SIDE_CARD
            + '<div id="up"></div>')
    return _org_page("決裁者C", "/org/kessai-c.html", body)


INTERNS = (
    ("setsuD", "説D 1-3/1-4", "インが堅い(本予想60%以上)時の、8〜12倍で割安な1-3・1-4(2連単)。締切2分前のオッズ。"
     "事前に決めた条件を別の年で確かめて残った(2025年108%・2026年105%)"),
    ("inSec", "インの2着専門", "イン頭の2連単で、1着専門のイン1着確率×2着専門の2着確率×見込みの確定オッズが1.1以上、3〜15倍の目。"
     "年をまたいだ確かめで120%・130%(的中約20%)"),
    ("lateE2", "E2(2連単)", "1号艇頭の2連単で、情報部が45秒前の市場の1.3倍以上と見る3〜40倍の目のうち、1着専門も1号艇を市場の1.3倍以上と見る時。"
     "見つけた4日(10/17〜20)で当たりが確定オッズの見込みの1.83倍・回収率115%。10/21から答え合わせ"),
    ("lateE3", "E3(2連単・低オッズ)", "E2の元の条件(情報部が市場の1.3倍以上)のうち、45秒前6倍までの目。見つけた4日で1.50倍・120%(日によるばらつき大)。10/21から答え合わせ"),
    ("lateE23", "E2(3連単)", "E2と同じ条件を3連単で、45秒前3〜40倍の目。見つけた4日で見込みの約2.4倍・回収率約160%(40倍で切ったのは見てから決めた線)。10/21から答え合わせ"),
    ("pickgenE", "一般職(研修後)", "社員「一般職」に、1着専門が頭を市場の1.5倍以上と見る時だけ提案するよう教えた版(2コース頭は除く・1提案4,000円・45秒前のオッズ)。"
     "過去2年(モデルも自信度の表も別の年で作成)で、Aに採用された分が172%・160%。条件は過去だけで決めたので10/19からの実戦は全部答え合わせ"),
    ("sanwari", "3割4倍", "本命の頭の2連単を、確率の高い順に見込み30%に届くまで足し、払戻がそろう配分で1,000円。そろえた払戻が3.3〜5倍の時だけ(ランクCは買わない・2分前のオッズ)。"
     "過去(確定オッズ)で2025年869R・的中32%・回収111%、2026年462R・32%・113%。10/25から記録、判定は10/26から"),
    ("kessaiN", "決裁者A(漏れなし版)", "決裁者Aと同じ社員の提案を、漏れの無い自信度の表で決裁した版(採用線103%・1提案4,000円・45秒前のオッズ)。"
     "前の表は過去の再生で本番の進入(結果)を使っていて、進入が変わったレースの分だけ良く見えていた(10/26に発見)。"
     "展示の進入で作り直すと、Aは2025年95%・2026年91%。表は10/13までの過去だけで作ったので、10/18からの実戦は全部答え合わせ。判定は11/17"),
    ("e45", "45秒前の先回り", "情報部の3連単確率が、締切45秒前の市場の確率の1.3倍以上で、45秒前のオッズが5倍より上・20倍以下の目を全部(1点1,000円)。"
     "見つけた9日分(10/17〜25)で、45秒前で選ぶと当たりが確定オッズの見込みの1.36倍・回収94%、確定オッズで選び直すと73%。"
     "条件は10/26に決めて変えない。10/27から答え合わせ、判定は11/17"),
    ("kessaiK", "決裁者A改(実績で手直し)", "決裁者Aの採用から、実戦で負け越していた裏の穴(pickura)とA級インのpickinを外し、外が頭は進入が変わったレースだけ残した版(1提案4,000円)。"
     "10/14〜12/14の実戦を前半・後半に分けて、前半127%・後半118%(Aは107%・99%)。条件は12/14に決めて変えない。12/15から答え合わせ"),
    ("outMae", "外×進入変化(3・4コース頭)", "展示で進入が変わったレースで、3・4コースを頭にした社員の提案(自信度0.9以上)を、決裁者に採用されなくても全部(1提案4,000円)。"
     "10/14〜12/14の実戦で前半356%(68件)・後半240%(60件)。当たりは5・6号艇が内に入って1着の形。自信度0.9の線は見てから決めた。12/15から答え合わせ"),
    ("hot3", "3連単の熱い一点", "混ぜた2連単確率×3着専門の3着確率×3連単オッズが2.0以上・100倍未満の1点。決裁者Cの足し買い"),
)


def intern_room():
    """有力インターン生の部屋: 社員に上がる前の、見込みのある説(記録だけ)。上に全員の一覧、下に一人ずつの詳しい成績(たためる)"""
    k = ORG_KESSAI
    cards = "".join(f'<details class="card" style="padding:10px 12px"><summary style="cursor:pointer"><b>{n}</b> <span data-stat="plan:{p}"></span></summary>'
                    f'<p class="sub" style="margin:6px 0">{html.escape(d)}</p>'
                    f'<div data-pnl="{p}" style="margin-top:6px"></div>'
                    f'<div class="sub" style="margin-top:8px">社員・決裁者Aとの被り</div><div data-stat="ov:{p}" style="margin-top:4px"></div></details>'
                    for p, n, d in INTERNS)
    names = json.dumps([[p, n] for p, n, _ in INTERNS], ensure_ascii=False)
    summary = ('<div class="card"><b>インターン生の一覧</b> <span class="sub">記録を始めてから今日まで。回収率の高い順。'
               '「4,000円なら」は1レース4,000円で買った時の損益(決裁者Aとそろえた額)。「直近3日」は調子、「Aと被った時」は決裁者Aも同じレースを採用した時の回収率</span>'
               f'<div data-stat="intern-sum:{html.escape(names)}" style="margin-top:6px"></div></div>')
    body = (_room_head(k["color"], k["acc"], "有力インターン生", "社員に上がる前の、見込みのある説(お金は使わず記録だけ・1点1,000円)",
                       back="/org/monitor.html", back_label="モニターの部屋に戻る")
            + '<div class="card"><b>見立て</b><p class="sub" style="margin:4px 0 0">締切45秒前に情報部が市場より高く見ている目ほど、'
              '締切直前にお金が入ってオッズが下がる(後から市場が追いかけてくる)。インの中くらいのオッズの目でそれが強く、'
              'ここを狙う説を集めた。判定(10/31・11/17)で成績がそろえば決裁者Aの社員に上げる。</p></div>'
            + summary + '<h2>一人ずつ <span class="sub">タップで開く</span></h2>' + cards + '<div id="up"></div>')
    return _org_page("有力インターン生", "/org/intern.html", body)


def kessai_b_room():
    k = ORG_KESSAI
    body = (_room_head(k["color"], k["acc"], "決裁者B(厳選型・記録だけ)", "Aと同じ社員の提案から、1着専門の後押しがあるものだけ買う", back="/org/monitor.html", back_label="モニターの部屋に戻る")
            + '<div class="card"><b>決め方</b><p class="sub" style="margin:4px 0 0">決裁者Aと同じ提案を見て、Aが採用したもののうち、'
              '1着専門(実績・展示・スタートなどから1着を当てる係)が頭の艇を市場の1.2倍以上来ると見ているものだけを4,000円で買う。ほかは見送る(10/20から)。</p>'
              '<p class="sub" style="margin:6px 0 0">過去2年の作り直し: A 114%・123% → B 156%・179%(買う数はAの約3割)。'
              'A=全部買う、C=金額に強弱、B=絞る、の3つを同じ社員で比べる</p></div>'
            + '<div class="card"><b>決裁者Bの成績</b><div data-stat="plan:kessaiB"></div><div data-pnl="kessaiB" style="margin-top:6px"></div></div>'
            + SIDE_CARD
            + '<h2>旧B(柔軟型・10/17〜19・記録だけ続ける)</h2>'
            + '<div class="card"><b>決め方</b><p class="sub" style="margin:4px 0 0">'
              f'情報部と市場の確率を混ぜて2連単30通りの確率を出し、割安な目を全部買う(頭はいくつでも・{flex.ODDS_MAX:.0f}倍未満・1点{flex.STAKE:,}円)。</p>'
              f'<p class="sub" style="margin:6px 0 0"><b>r1</b>(10/17〜18): 締切2分前のオッズで割安さ{flex.EV}以上<br>'
              f'<b>r2</b>(10/19〜): 締切45秒前のオッズを見込みの確定オッズに直して割安さ{flex.EV_DRIFT}以上。'
              '頭の確率は1着専門で直し、3着が固ければ3連単2点に切り替える</p></div>'
            + '<div class="card"><b>旧Bの成績</b><div data-stat="plan:flex"></div><div data-pnl="flex" style="margin-top:6px"></div></div>'
            + '<div id="up"></div>')
    return _org_page("決裁者B", "/org/kessai-b.html", body)


def node_room(nd, nodes):
    x = nodes[nd]
    lv = {2: "②シナリオ", 3: "③誰が勝つか", 4: "④説(買い方)", 5: "⑤絞り(印)"}[x["level"]]
    par = x["parent"]
    back = (f"/org/n/{par}.html", f'{nodes[par]["label"]}に戻る') if par else ("/ops.html", "組織図に戻る")
    pconf = nodes[par]["conf"] if par and nodes[par].get("conf") is not None else org_tree.PRIOR
    conf = ('<div class="card"><b>自信度</b>' + _conf_html(x)
            + (f'<p class="sub" style="margin:4px 0 0">素の回収率{x["roi"]:.0%}を、{x["n"]:,}件の重みで、上の箱の自信度{pconf:.0%}へ寄せた値'
               f'(上の箱の重み{org_tree.SHRINK}件)。</p>' if x.get("conf") is not None else "") + '</div>')
    kids = ('<h2>下の箱</h2><div class="org-grid">' + "".join(_node_tile(k, nodes[k]) for k in x["children"]) + '</div>'
            if x["children"] else "")
    plan = (f'<a class="org-tile" href="/ops/{x["plan"]}.html"><div><b>この説の買い目・ロジック・日別の記録</b>'
            f'<span class="sub">{ALL_PLAN_LABELS.get(x["plan"], x["plan"])}(全コースの頭をまとめた記録)</span></div></a>'
            if x["level"] == 4 else "")
    body = (_room_head(x["color"], "visor" if x["level"] == 5 else "antenna", x["label"], f'{lv}・{x["status"]}'.rstrip("・"),
                       back=back[0], back_label=back[1])
            + conf + kids
            + f'<div class="card"><b>成績ボード</b> <span class="sub">({jp(ORG_SINCE)}〜の実戦、頭ごとの提案。採用＝最終決裁者が選んだもの)</span>'
              f'<div data-stat="table:{nd}" style="margin-top:6px"></div></div>'
              f'<div class="card"><b>全提案の損益の推移</b><div data-pnl="node:{nd}" style="margin-top:6px"></div></div>' + plan)
    return _org_page(x["label"], f"/org/n/{nd}.html", body)


def _kv(rows):
    return "".join(f'<div class="boat"><div style="flex:1">{a}</div><b>{b}</b></div>' for a, b in rows)


def info_room(x, pick_hi=(), pick_lo=()):
    i = x["id"]
    if i == "jisseki":
        main = ('<div class="card"><b>仕事</b><p class="sub" style="margin:4px 0 0">過去の成績(選手・コース・モーター・展示など)から、各艇の1着確率、'
                '1マークの展開、3連単の確率を出す。サイトのレース予想ページはこの子の予想。</p></div>'
                '<div class="card"><b>インの1着確率: 予想と実際</b><span class="sub">(6/1〜10/13・約1.8万R)</span>'
                + _kv([("予想 21%", "実際 23%"), ("予想 35%", "実際 36%"), ("予想 45%", "実際 44%"), ("予想 55%", "実際 56%"),
                       ("予想 65%", "実際 66%"), ("予想 75%", "実際 75%"), ("予想 84%", "実際 82%")]) + '</div>'
                '<div class="card"><b>市場とのくらべ</b>' + _kv([("当たりの良さ(log loss・小さいほど良い)", "1.1924"), ("市場オッズ係", "1.1525")])
                + '<p class="sub" style="margin:4px 0 0">確率はよく合っているが、全体では市場の方がわずかに上手。だから買い目予想部は「市場とズレた所」だけを狙う。</p></div>')
    elif i == "gbm":
        main = ('<div class="card"><b>仕事</b><p class="sub" style="margin:4px 0 0">オッズを一切見ずに、選手のコース別成績・勝率・級・年齢・体重・モーター・ボート・'
                '平均ST・F・展示タイム・風・波から、勾配ブースティングで1着確率を出す。選手の成績は「その月より前」の累積だけを使う。</p></div>'
                '<div class="card"><b>確定オッズでの実力(6/1〜10/13)</b>'
                + _kv([("当たりの良さ(log loss)", "1.1808"), ("市場オッズ係", "1.1525"), ("実績予想くん(本予想)", "1.1924"),
                       ("B級インのレースで、市場の1.7倍以上と見た外の艇の1着", "市場の1.26〜1.28倍")])
                + '<p class="sub" style="margin:4px 0 0">全体では市場に負けるが、「B級インのレースで市場が軽く見る外の艇」は6〜7月・8〜10月の両方で市場より正しかった。'
                  'これが裏の穴部の元ネタ。市場と混ぜても良くならない。</p></div>')
    elif i == "market":
        main = ('<div class="card"><b>仕事</b><p class="sub" style="margin:4px 0 0">3連単・2連単のオッズから「みんなが思っている確率」を出す。'
                '同じ結果を2連単と3連単どちらで買うと高いかも出す。</p></div>'
                '<div class="card"><b>確定オッズでわかったこと</b>'
                + _kv([("全体の当たりの良さ(log loss)", "1.1525(一番)"), ("穴(人気薄)の実際の来る率", "市場の0.73〜0.85倍"),
                       ("本命の実際の来る率", "市場の1.03〜1.05倍"), ("インが弱いレース(実績予想18%)", "市場21%・実際20%"),
                       ("2連単と3連単の高い方で買う", "回収率+5〜10pt")])
                + '<p class="sub" style="margin:4px 0 0">締切直前にお金がインの頭に流れ込むので、締切前のオッズで見た妙味は確定オッズでは縮む。'
                  'だから買い目は締切1分前まで決め直す。</p></div>')
    elif i == "nige":
        main = ('<div class="card"><b>仕事</b><p class="sub" style="margin:4px 0 0">実績予想くんの確率から、このレースがイン逃げ型か外頭型かを判定し、'
                '本物のB級イン(B級・F持ちでない・1着確率20%以上)かを見て、どの部にレースを回すか決める。</p></div>'
                '<h2>判定の成績</h2>' + nige_body() + '<h2>今日の極端なレース</h2>' + pick_body(list(pick_hi), list(pick_lo)))
    else:
        main = ('<div class="card"><b>仕事</b><p class="sub" style="margin:4px 0 0">展示タイム・展示ST・風・波・進入(展示の並び)を集めて、'
                '実績予想くん・2号・逃げ判定係に渡す。締切の約10分前から5分おきに取り込む。</p></div>'
                '<div class="card"><b>わかったこと</b>'
                + _kv([("展示STだけで決まり手を予想", "市場に勝てない"), ("決まり手が分かれば2着が当たる(1.4〜1.8倍)", "レース後にしか分からない"),
                       ("凪・展示1位などで絞る(イン逃げ部の部員)", "立説中")])
                + '<p class="sub" style="margin:4px 0 0">単独で使うより、他の係の材料として効く。</p></div>')
    body = _room_head(x["color"], x["acc"], x["name"], x["role"]) + main
    return _org_page(x["name"], f"/org/{i}.html", body)


def archive_room():
    body = (_room_head("#6B7079", "antenna", "資料室", "組織図にする前の試験プランも含めた、試験用買い目の全記録")
            + archive_body())
    return page("資料室", body, "", "/org/archive.html", noindex=True)


def redirect_page(to):
    return (f'<!doctype html><html lang="ja"><head><meta charset="utf-8"><meta name="robots" content="noindex">'
            f'<meta http-equiv="refresh" content="0;url={to}"><title>移動しました</title></head>'
            f'<body><a href="{to}">移動しました</a></body></html>')


DETAIL_JS = r"""
const VN=__VENUES__, SINCE=__SINCE__, PLAN=__PLAN__;
let D=[];
const $=id=>document.getElementById(id), yen=n=>n.toLocaleString();
function entries(){
  const out=[];
  for(const x of D){
    if(x.d<SINCE) continue;
    const v=x.s[PLAN];
    if(v===undefined) continue;
    out.push({d:x.d, t:x.t||'', v:x.v, r:x.r, res:x.res, pay:x.pay,
               skip:v===0, st:v===0?0:v[0], ret:v===0?0:v[1], tk:(PLAN==='pick2'?x.tk:x[PLAN+'_tk'])||[]});
  }
  return out;
}
function filt(){
  const per=$('per4').value, all=entries();
  const ds=[...new Set(all.map(x=>x.d))].sort();
  const keep=per==='all'?null:new Set(ds.slice(-({d30:30,d90:90})[per]));
  return all.filter(x=>!keep||keep.has(x.d));
}
function render(){
  const rows=filt(), used=rows.filter(x=>!x.skip);
  $('n4').textContent = `対象 ${rows.length}件中・購入 ${used.length}件・見送り ${rows.length-used.length}件`;
  if(!used.length){ $('out4').innerHTML='<div class="card"><p class="sub">まだ購入したレースがありません。</p></div>'; return; }
  const st=used.reduce((a,x)=>a+x.st,0), ret=used.reduce((a,x)=>a+x.ret,0);
  const roi=st?ret/st:0, hitN=used.filter(x=>x.ret>0).length;
  let s = `<div class="card"><b>通算</b> <b style="color:${roi>=1?'var(--green)':'var(--red)'};font-size:22px">${Math.round(roi*100)}%</b>`+
    `<br><span class="sub">投資 ${yen(st)}円 → 払戻 ${yen(ret)}円（${ret-st>=0?'+':''}${yen(ret-st)}円）・的中 ${hitN}/${used.length}件（${Math.round(hitN/used.length*100)}%）</span></div>`;
  const byDay={};
  for(const x of used){const g=(byDay[x.d]=byDay[x.d]||{st:0,ret:0,n:0,hit:0}); g.st+=x.st; g.ret+=x.ret; g.n++; g.hit+=x.ret>0?1:0;}
  s += `<div class="card"><b>損益の推移</b><div id="pnl4" style="margin-top:6px"></div></div>`;
  const oofune = used.filter(x=>x.ret>0 && x.pay>=10000).sort((a,b)=>b.pay-a.pay);
  if(oofune.length){
    s += `<div class="card"><b>万舟的中</b>` + oofune.map(x=>
      `<div class="boat"><div style="flex:1"><b>${VN[x.v]} ${x.r}R</b> <span class="sub">${+x.d.slice(4,6)}/${+x.d.slice(6)}・${x.res}</span></div>`+
      `<b style="color:var(--green)">${yen(x.pay)}円</b></div>`).join('') + `</div>`;
  }
  const list = used.slice().sort((a,b)=> b.d.localeCompare(a.d) || b.t.localeCompare(a.t) || b.r-a.r);   // 新しい日・締切が遅い順
  s += `<div class="card"><b>レース一覧</b>` + list.map(x=>{
    const hit=x.ret>0;
    const grp = {};
    const mk = {};
    for(const [c,u,role] of x.tk){ const k=(role||'').split('・')[0]||'買い目'; (grp[k]=grp[k]||[]).push([c,u]); if((role||'').includes('【')) mk[k]=(role.match(/【(.*)】/)||[])[1]; }
    const tk = Object.keys(grp).map(k=>
      `<div style="margin-top:2px${mk[k]?';background:var(--mark);border-radius:6px;padding:2px 4px':''}"><span class="sub" style="font-weight:700">${mk[k]?'★':''}${k}${mk[k]?' 【'+mk[k]+'】':''}</span> `+
      grp[k].map(([c,u])=>`<span class="sub" style="display:inline-block;margin:1px 6px 1px 0${(c===x.res||(c.length===3&&x.res&&x.res.startsWith(c+'-')))?';color:var(--green);font-weight:700':''}">${c}×${u}口</span>`).join('')
      +`</div>`).join('');
    return `<div class="boat" style="flex-direction:column;align-items:flex-start;gap:4px">`+
      `<div style="display:flex;width:100%"><div style="flex:1"><b>${Object.keys(mk).length?'★':''}${VN[x.v]} ${x.r}R</b> <span class="sub">${+x.d.slice(4,6)}/${+x.d.slice(6)}${x.t?' '+x.t:''}・結果 ${x.res}・投資${yen(x.st)}円</span></div>`+
      `<b style="color:${hit?'var(--green)':'var(--red)'}">${hit?'的中':'外れ'} ${x.ret-x.st>=0?'+':''}${yen(x.ret-x.st)}円</b></div>`+
      (tk?`<details style="width:100%"><summary class="sub">買い目(${x.tk.length}点)を見る</summary><div style="margin-top:4px">${tk}</div></details>`:'')+
      `</div>`;
  }).join('') + `</div>`;
  $('out4').innerHTML = s;
  pnlCharts($('pnl4'), Object.keys(byDay).sort().map(d=>({d,...byDay[d]})));
}
fetch('/bets-data.json').then(r=>r.json()).then(j=>{D=j;render()});
fetch('/bets-upcoming.json').then(r=>r.json()).then(u=>renderUpcoming($('up'),u,{},VN,PLAN)).catch(()=>{});
document.addEventListener('change',e=>{if(e.target.id==='per4')render()});
"""

def ops_detail_page(plan_key, logic_card_html):
    """プラン別の詳細ページ(/ops/<plan>.html)。期間別の実績・日別回収率・レース一覧・ロジック解説"""
    opt = lambda pairs: "".join(f'<option value="{v}">{t}</option>' for v, t in pairs)
    sel = 'style="font-size:15px;padding:6px;border-radius:8px;border:1px solid var(--bd);background:var(--card);color:var(--tx);width:100%"'
    js = (DETAIL_JS.replace("__VENUES__", json.dumps(VENUES, ensure_ascii=False))
                   .replace("__SINCE__", json.dumps(PLAN_SINCE[plan_key]))
                   .replace("__PLAN__", json.dumps(plan_key)))
    js = UPCOMING_JS + CHART_JS + js
    label = ALL_PLAN_LABELS[plan_key]
    side = "out" if plan_key in ("pickura", "pick21", "pick21t", "pick2tan", "pick2", "pickgen", "pickoutfav") else "in"
    body = (_room_head(GROUP_COLOR[side], "antenna", label, "④説(買い方)・" + _plan_status(plan_key) + "・全コースの頭をまとめた記録")
            + '<div id="up"></div>'
            + '<div class="card" style="display:grid;grid-template-columns:1fr;gap:8px">'
            + f'<label class="sub">期間<select id="per4" {sel}>{opt([("d30", "直近30日"), ("d90", "直近90日"), ("all", "全期間")])}</select></label>'
            + '</div><p class="sub" id="n4"></p><div id="out4"><p class="sub">読み込み中…</p></div>'
            + logic_card_html
            + f'<script>{js}</script>')
    return page(label, body, "", f"/ops/{plan_key}.html", noindex=True)


def _pick2_logic_card():
    b = bet_mod
    steps = [
        ("① 対象レース", f'「1コースが逃げない」と予想(pressed)、かつ1コース1着確率(nige)が{b.PICK2_NIGE_MAX:.0%}未満のレースだけ'),
        ("② 頭候補", "2〜6コースのうち、モデルの確率が高い順に2艇(本命・次点)"),
        ("③ 目の絞り込み", f'本命・次点それぞれ、5分前時点のオッズが{b.PICK2_MIN_ODDS}〜{b.PICK2_MAX_ODDS}倍の目の中から、期待値'
                        f'(確率×オッズ)が一番高い目の{b.PICK2_EV_RATIO:.0%}以上ある目を拾う(頭ごと最低{b.PICK2_MIN_TICKETS}・最大'
                        f'{b.PICK2_MAX_TICKETS}点、レースによって点数は変わる)。確率が一番高い目だけを選ぶと市場も同じだけ安く'
                        f'値付けしていて妙味が薄いので、あえて確率そのものではなく期待値で絞っている'),
        ("④ 配分", f'③で選んだ目の中で、期待値に比例して予算(頭ごと{b.PICK2_HEAD_BUDGET:,}円、本命・次点で合計'
                  f'{b.PICK2_HEAD_BUDGET * 2:,}円)を配る(最低1口=100円)'),
        ("⑤ 見送り", f'本命・次点の両方がオッズ{b.PICK2_MIN_ODDS}〜{b.PICK2_MAX_ODDS}倍の目を持っている時だけ買う。'
                   f'どちらかでも無ければ、そのレースは見送り(片頭だけで無理に買うと弱い: 実オッズ検証で的中率14%・回収率65.7%)'),
    ]
    rows = "".join(f'<div class="boat"><div><b>{title}</b><br><span class="sub">{body}</span></div></div>' for title, body in steps)
    return (
        f'<div class="card"><b>イン以外(pick2)のロジック</b>{rows}</div>'
        '<div class="card"><p class="sub" style="margin:0">2025年1月〜2026年9月・実際の締切オッズ198レースで検証。本線だけ'
        '10,000円保証+紐は均等100円、という配分より、期待値の高い目に期待値比例で配る方が回収率が良く'
        '(nige<18%帯で99.1%→120.5%)、点数を固定5点にするより「一番良い目に対してどれだけ肉薄してるか」'
        'でレースごとに点数を変える方がわずかに良かったため、この形にしています。また片頭だけしか買えない'
        'レースは的中率14%・回収率65.7%と弱かったので、両頭揃う時だけ買うようにしています(nige<22%帯で'
        '111.2%→113.1%)'
        '(目安であり保証ではありません。パラメータは今後の検証で変わることがあります)。</p></div>')


def _pick2tan_logic_card():
    b = bet_mod
    steps = [
        ("① 頭候補", "2〜6コースのうち、モデルの1着確率が高い順に2艇(本命・次点)"),
        ("② 対象の目", f'本命・次点それぞれ、2連単の確率が一番高い目。その確率が{b.PICK2TAN_PROB_MIN:.0%}以上の時だけ'
                     '買う(外の艇がはっきり本命のレースだけ。1日7〜8点程度)'),
        ("③ 買い方", f'1レース{b.PICK2TAN_BUDGET:,}円。本命・次点の両方が対象なら半分ずつ'),
        ("なぜ絞るか", "市場は外の艇を買いかぶっていて、外の頭の2連単は全体で回収率69%。旧ロジック"
                     "(インが崩れそうなレース=1コース1着確率22%未満)は、市場も外を買い込むため64%と一番弱かった。"
                     "外の艇がはっきり本命の時(確率20%以上)だけは108%だった"),
    ]
    rows = "".join(f'<div class="boat"><div><b>{title}</b><br><span class="sub">{body}</span></div></div>' for title, body in steps)
    return (
        f'<div class="card"><b>外・2連単(pick2tan)のロジック</b>{rows}</div>'
        '<div class="card"><p class="sub" style="margin:0">2026年10月2日〜13日・締切前の実オッズがある1,307レースの'
        '外の頭2,614点で検証。確率20%以上の79点で的中24・回収率108%。サンプルが小さく偶然と区別できないため、'
        '本番で確かめる試験プランです(目安であり保証ではありません)。</p></div>')


def _pick21_logic_card():
    b = bet_mod
    steps = [
        ("対象レース", f'2コースの予想スタート(平均ST)が1コースより{b.PICK21_ST_GAP}秒以上速いレース(1日15〜20レース程度)'),
        ("買い方", f'2連単2-1(2コース頭・1コース2着)の1点に{b.PICK21_UNITS * 100:,}円'),
        ("説", "スタートで内の艇より速い艇が勝つ時(差し・まくり差し)、すぐ内の艇は2着に残りやすい"
              "(2着の内訳を市場と比べると実際÷市場1.30)。対象の約半分は1コースがF持ちで、スタートを慎重に行って"
              "差されても2着には残る。市場は「F持ちのインは崩れる」と見て2-1をあまり買っていない可能性"),
    ]
    rows = "".join(f'<div class="boat"><div><b>{title}</b><br><span class="sub">{body}</span></div></div>' for title, body in steps)
    return (f'<div class="card"><b>2差し1残し・2連単2-1(pick21)のロジック</b>{rows}</div>'
            '<div class="card"><p class="sub" style="margin:0">立説中の運用です。2026年10月の記録194レースで的中28・回収率191%'
            '(一番大きい3件を除いても113%、前半116%・後半231%)。3・4コースで同じ形(3-2・4-3)は残らなかった。'
            'いろいろ見た中から見つけた形なので、本番で確かめる。総合収支には含めていません。</p></div>')


def _pick21t_logic_card():
    b = bet_mod
    steps = [
        ("対象レース", f'2連単2-1(pick21)と同じ: 2コースの予想スタートが1コースより{b.PICK21_ST_GAP}秒以上速いレース'),
        ("買い方", f'3連単2-1-□。3着はモデルの確率上位3艇で、{"・".join(f"{u * 100:,}円" for u in b.PICK21T_UNITS)}'
                 f'(合計{sum(b.PICK21T_UNITS) * 100:,}円)'),
        ("なぜ3着3艇か", "2-1で決まった時の3着は3コース10回・4コース6回・5コース12回・6コース7回とばらけていて、"
                      "1点だと95%、2点168%、3点185%、流し4点167%だった"),
    ]
    rows = "".join(f'<div class="boat"><div><b>{title}</b><br><span class="sub">{body}</span></div></div>' for title, body in steps)
    return (f'<div class="card"><b>2差し1残し・3連単2-1-□(pick21t)のロジック</b>{rows}</div>'
            '<div class="card"><p class="sub" style="margin:0">立説中の運用です。2026年9月末〜10月の記録242レースで的中32・'
            '回収率185%(2連単2-1は191%)。同じレースで2連単版と比べるために並べて記録しています。総合収支には含めていません。</p></div>')


def _pickura_logic_card():
    b = bet_mod
    steps = [
        ("① 対象レース", "B級イン・2連単と同じ(1コースが本物のB級・F持ちでない・モデルの1着確率20%以上)"),
        ("② 頭", "オッズを使わず実績だけで作った1着確率の予想(選手のコース別成績・勝率・級・年齢・体重・モーター・ボート・"
                 f"平均ST・F・展示タイム・風・波)が、市場の1着確率の{b.PICKURA_RATIO}倍以上かつ{b.PICKURA_MIN_P:.0%}以上と見る"
                 "1コース以外の艇。何艇でも"),
        ("③ 買い目と配分", f"頭1艇につき2着5艇を、オッズの逆数に比例して{b.PICKURA_UNITS * 100:,}円(単勝を買うのと同じ形)。"
                         "2着ごとに、2連単と3連単(3着4点をオッズ配分した合成)のオッズが高い方で買う"
                         "(同じ結果に高い値段の券種を選ぶだけ。確定オッズで回収率+5〜10ポイント)"),
        ("④ 印(★)", "あとで確かめるため、絞り込み候補に入った頭に★印を付け、運用画面で印あり・なしを分けて集計する: モーター上位×単勝相当10〜20倍、"
                 "インの市場35%未満×比1.7〜2.0、4コース×風3m以上"),
    ]
    rows = "".join(f'<div class="boat"><div><b>{t}</b><br><span class="sub">{x}</span></div></div>' for t, x in steps)
    return (f'<div class="card"><b>B級イン・裏の穴(pickura)のロジック</b>{rows}</div>'
            '<div class="card"><p class="sub" style="margin:0">実績だけの予想は2026年5月までで学習し、6〜10月の確定オッズで確かめた。'
            'B級インのレースは市場がインも外の艇も級で見すぎる。6〜7月395点・回収率90%、8〜10月502点・95%で、'
            '頭の1着は両方の期間とも市場の見立ての1.26倍・1.28倍。条件をいろいろ試して選んだものではなく、最初に決めた形のまま'
            '両方の期間でそろったので、立説中の優先度1。凪のB級イン系3つは6〜7月で100%を割った(84%・74%・78%)。</p></div>')


def _pickoutfav_logic_card():
    b = bet_mod
    steps = [("① 頭", f"2〜6コースの艇で、市場の1着確率(3連単オッズから)が{b.OUTFAV_Q:.0%}以上、本予想の1着確率が市場より{b.OUTFAV_GAP * 100:.0f}ポイント以上高い艇"),
             ("② 買い目", "頭1艇につき4,000円を単勝と同じ形(2着5艇をオッズ配分、2着ごとに2連単と3連単の高い方)"),
             ("③ 位置づけ", "確定オッズで2〜5月85%・6〜10月90%。固い外の本命は市場も正しく値付けしていて、単独では勝てない。"
                           "場・女子戦などのラベルで勝てる小さな箱が見つかった時に決裁者が使えるよう、社員として記録している")]
    rows = "".join(f'<div class="boat"><div><b>{t}</b><br><span class="sub">{x}</span></div></div>' for t, x in steps)
    return f'<div class="card"><b>外の本命(pickoutfav)のロジック</b>{rows}</div>'


def _pickfav_logic_card():
    b = bet_mod
    steps = [("① 対象", "全レース(インの級で条件を変える)"),
             ("② 買い目", f"1コースが頭の2連単のうち、オッズ{b.FAV_ODDS[0]}倍超〜{b.FAV_ODDS[1]}倍で、本予想の目の確率が市場の目の確率"
                         f"(2連単オッズから出した確率)の、B級インなら{b.FAV_RATIO_B[0]}〜{b.FAV_RATIO_B[1]}倍、A級インなら{b.FAV_RATIO_A[0]}倍以上の目"),
             ("③ 配分", f"1目{b.FAV_UNITS * 100:,}円。目ごとに、2連単と3連単(3着4点をオッズ配分した合成)の高い方で買う(確定オッズで+2〜3ポイント)"),
             ("④ 見つけ方と確かめ", "本命寄り(オッズ20倍まで)の目を、頭のコース×インの級×オッズの帯×比の帯の網の目にして、6〜10月の確定オッズで"
                                   "105%以上・300件以上のマスを選び、まっさらな2〜5月で何も変えずに確かめた。"
                                   "B級イン: 934件・的中12%・112% → 650件・108%、A級イン: 1,617件・的中11%・108% → 1,136件・100%。"
                                   "1着は市場もよく分かっているが、2着の組み合わせの値段にはズレが残っている")]
    rows = "".join(f'<div class="boat"><div><b>{t}</b><br><span class="sub">{x}</span></div></div>' for t, x in steps)
    return f'<div class="card"><b>イン頭・軽視された2着(pickfav)のロジック</b>{rows}</div>'


def _pickgen_logic_card():
    b = bet_mod
    bands = "・".join(lab for _, _, lab in b.GEN_BANDS)
    steps = [("① 対象", "全レース"),
             ("② 頭", f"オッズを見ない実績だけの予想(実績予想くん2号)が、市場の1着確率の{b.GEN_RATIO}倍以上・{b.GEN_MIN_P:.0%}以上と見る艇(インも含む)。何艇でも"),
             ("③ 買い目", f"頭1艇につき{b.GEN_UNITS * 100:,}円を単勝と同じ形(2着5艇をオッズ配分、2着ごとに2連単と3連単の高い方)"),
             ("④ 印", f"比の帯({bands}倍)×インの級(A/B)の印を付ける。人が条件を選ばず、網の目で機械的に作った社員。"
                     "どの印の箱が勝てるかは、組織図の自信度(確定オッズの過去データ)で決まる")]
    rows = "".join(f'<div class="boat"><div><b>{t}</b><br><span class="sub">{x}</span></div></div>' for t, x in steps)
    return f'<div class="card"><b>一般職・市場が軽く見る艇(pickgen)のロジック</b>{rows}</div>'


def _sanka_logic_card(pk):
    b = bet_mod
    cond = (f"本予想のインの1着確率{b.SANKA_BIN_P:.0%}以上で、インがB級(B1・B2)" if pk == "sankabin"
            else f"本予想のインの1着確率{b.SANKA_GAP_P:.0%}以上で、市場(3連単オッズから出した1着確率)より{b.SANKA_GAP * 100:.0f}ポイント以上高い")
    ev = ("確定オッズで6/1〜8/9は186R・的中72%・回収率92%、8/10〜10/13は180R・的中70%・回収率91%" if pk == "sankabin"
          else "確定オッズで6/1〜8/9は1,432R・的中64%・回収率89%、8/10〜10/13は1,424R・的中65%・回収率88%")
    steps = [("① 対象レース", cond),
             ("② 買い目と配分", f"インの頭で、2着5艇をオッズの逆数に比例して{b.SANKA_UNITS * 100:,}円(単勝と同じ形)。2着ごとに2連単と3連単の高い方で買う"),
             ("③ 位置づけ", "参加枠。本番の決裁者・総合収支とは別に集計する。過去は2期間とも回収率9割前後で、平均すると1割前後負ける前提の、楽しむ用の買い目"),
             ("④ 過去の成績", ev)]
    rows = "".join(f'<div class="boat"><div><b>{t}</b><br><span class="sub">{x}</span></div></div>' for t, x in steps)
    return f'<div class="card"><b>{SANKA_LABELS[pk]}({pk})のロジック</b>{rows}</div>'


def _calm_logic_card(key, name, cond, evidence):
    b = bet_mod
    steps = [
        ("① 対象レース", "B級イン・2連単と同じ(1コースが本物のB級・F持ちでない・モデルの1着確率20%以上)に加えて、"
                       f"展示の時点の風速が{b.PICKBIN_CALM_WIND}m以下、かつ{cond}"),
        ("② 買い目", "1コース頭の2連単。2着は2連単オッズの人気上位3艇"),
        ("③ 配分", f"オッズの逆数に比例して{b.PICKBINX_UNITS * 100:,}円を配る(どの目が来ても払戻がほぼ同じになる)"),
    ]
    rows = "".join(f'<div class="boat"><div><b>{t}</b><br><span class="sub">{x}</span></div></div>' for t, x in steps)
    return (f'<div class="card"><b>{name}({key})のロジック</b>{rows}</div>'
            f'<div class="card"><p class="sub" style="margin:0">{evidence}</p></div>')


def _pickbinc_logic_card():
    return _calm_logic_card("pickbinc", "B級イン・凪で強敵なし",
                            f"1コース以外の艇の市場の1着確率(3連単オッズから計算)が全部{bet_mod.PICKBINX_RIVAL_MAX:.0%}未満",
                            "8/10〜10/13の確定オッズで、B級インの対象1,699レースに28個の条件を1つ・2つ組み合わせた734通りを試し、"
                            "前半(8/10〜9/5)で良かったものを後半(9/6〜10/13)で確かめた中で残ったもの。前半44R・回収率114%、"
                            "後半85R・107%、インの1着は市場の見立ての1.52倍・1.27倍。穏やかな水面で他に強い艇がいなければ、"
                            "B級のインでも逃げ切りやすいのに、市場は級で割り引いているという説。立説中の優先度1。")


def _pickbint_logic_card():
    return _calm_logic_card("pickbint", "B級イン・凪で展示1位", "1コースの展示タイムが6艇で一番速い(同タイムを含む)",
                            "B級イン・凪で強敵なしと同じ探し方で残ったもう1つ。前半98R・回収率118%(上位3件を除いても103%)、"
                            "後半164R・103%、インの1着は市場の見立ての1.37倍・1.28倍。立説中の優先度2。")


def _pickbinx_logic_card():
    b = bet_mod
    steps = [
        ("① 対象レース", "B級イン・2連単と同じ(1コースが本物のB級・F持ちでない・モデルの1着確率20%以上)に加えて、"
                       f"1コース以外の艇の市場の1着確率(3連単オッズから計算)が全部{b.PICKBINX_RIVAL_MAX:.0%}未満、"
                       "かつ1コースの予想スタートが6艇で一番速いレース"),
        ("② 買い目", "1コース頭の2連単。2着は2連単オッズの人気上位3艇"),
        ("③ 配分", f"オッズの逆数に比例して{b.PICKBINX_UNITS * 100:,}円を配る(どの目が来ても払戻がほぼ同じになる)"),
    ]
    rows = "".join(f'<div class="boat"><div><b>{t}</b><br><span class="sub">{x}</span></div></div>' for t, x in steps)
    return (f'<div class="card"><b>B級イン・絞り込み(pickbinx)のロジック</b>{rows}</div>'
            '<div class="card"><p class="sub" style="margin:0">8/10〜10/13の確定オッズで確かめた結果から。B級イン全体は'
            '回収率81%だったが、他に強い艇がいない時はインの1着が市場の1.2倍(前半・後半とも)で的中率も約6割。'
            'さらに1コースの予想スタートが一番速い時は1.44倍・1.29倍、回収率115%・106%(85レース、1日1〜2レース)。'
            '20個ほど試した条件のうち一番良かったものなので、本番では下がる前提で記録している。'
            '2着はAI上位2艇・2位厚めより、人気上位3艇をオッズに合わせて配分する方が安定していた。</p></div>')


def _pick6a_logic_card():
    b = bet_mod
    steps = [
        ("対象レース", "A級が6コースだけで、1〜5コースが全員B級のレース(1日1〜2レース程度)"),
        ("買い方", f'1コース頭の2連単で、2着は6コース以外のモデル上位2艇。2着1位に{b.PICK6A_UNITS[0] * 100:,}円・'
                 f'2位に{b.PICK6A_UNITS[1] * 100:,}円(合計{sum(b.PICK6A_UNITS) * 100:,}円)'),
        ("説", "市場は6コースのA級を買いかぶっていて、直近の実オッズでは1着16%と見ているが、6年分の実際は8.3%。"
              "そのぶんインのB級が割り引かれている(6年分の実際47.5%・市場40%)"),
    ]
    rows = "".join(f'<div class="boat"><div><b>{title}</b><br><span class="sub">{body}</span></div></div>' for title, body in steps)
    return (f'<div class="card"><b>6コースだけA級・2連単(pick6a)のロジック</b>{rows}</div>'
            '<div class="card"><p class="sub" style="margin:0">立説中の運用です。6年分の着順(約3,100レース)では説どおりだが、'
            '市場の見立ては直近17レース分しかなく未確認。総合収支には含めていません。</p></div>')


def _pickbin_logic_card():
    b = bet_mod
    steps = [
        ("対象レース", f'1コースが「本物の」B級で、モデルの1コース1着確率が{b.PICKBIN_HP_MIN:.0%}以上のレースだけ。'
                     'ただし1コースがF持ちのレースは除く'),
        ("F持ちを除く理由", "インがF持ちだとスタートを慎重に行く分勝ち切れない(実際48.8%)のに、市場はFなしと同じに"
                         "見ている(47%)。B級インでもF持ちは回収率60%(79R)、Fなしは138%(251R)だった"),
        ("嘘B級の除外", f'B級でも全国勝率{b.PICKBIN_FAKE_WIN}以上、または直近{b.PICKBIN_FAKE_MONTHS // 12}年の番組表で'
                     '1度でもA級だった選手(フライング休み明けなどで一時的にB級の実力者)は対象外'),
        ("買い方", f'1コース頭の2連単で、2着はモデルの確率上位2艇の2点。2着1位に{b.PICKBIN_UNITS[0] * 100:,}円・'
                 f'2位に{b.PICKBIN_UNITS[1] * 100:,}円(2位の方が配当が良く、回収率も高かったので厚め)'),
        ("2着から外す艇", "外枠(4〜6コース)のA級は2着候補から外し、残りの上位2艇にする。市場は外枠のA級を"
                       "買いすぎていて(6コースA級の1着率は実際3.1%に対し市場6.1%)、2着に置いた目は回収率69%と弱かった"),
        ("なぜB級インか", "市場はB級のインを割り引きすぎている。実オッズ1,659レースで、本物B級インの1着率は"
                       "実際38.4%に対し、オッズから逆算した市場の確率は29.5%だった(A級インは65.8%対59.0%)。"
                       "嘘B級は逆にモデルが勝率の高さから過大評価していたので除外している"),
    ]
    rows = "".join(f'<div class="boat"><div><b>{title}</b><br><span class="sub">{body}</span></div></div>' for title, body in steps)
    return (f'<div class="card"><b>B級イン・2連単(pickbin)のロジック</b>{rows}</div>'
            '<div class="card"><p class="sub" style="margin:0">2026年10月2日〜13日・締切前の実オッズ1,659レースで検証。'
            'モデル20%以上の214レースで実際の1着率39.3%(市場28.9%)。2着の指定は1艇105%・2艇(この配分)113%・'
            '3艇98%・全艇94%で、2艇が一番良かった(301レース、90%区間93〜134%)。外枠A級を2着から外すと117%'
            '(いくつか試した中で選んだ形なので、本番では少し下がる前提で見る)。'
            'サンプルが小さく、まだ偶然と区別できないため、本番で実績を貯めて確かめる試験プランです。'
            '目安であり保証ではありません。</p></div>')


def _escape_logic_card():
    b = bet_mod
    steps = [
        ("対象レース", f'1コース1着確率(nige)が{b.PICKIN_NIGE_MIN:.0%}以上のレースだけ'),
        ("頭候補", "2連単(3連単ではない)で、確率が高い順に1位・2位の2艇を比べる"),
        ("逆張り判定", f'市場のオッズ比(2位オッズ÷1位オッズ)が、モデルの確率比(1位確率÷2位確率)を'
                   f'{b.PICKIN_GAP_MIN:.1f}以上上回っていたら、「市場がモデルの確率差以上に1位へ寄せすぎている」'
                   f'と判断し、2位の1点に予算{b.PICKIN_BUDGET:,}円を全額集中(オッズ{b.PICKIN_MIN_ODDS}倍未満は見送り)'),
        ("なぜ2位の逆張りか", "確率1位をそのまま買う旧ロジックは、1コースが堅いレース(nige80%以上)の実オッズ"
                        "フルセンサス検証(1,130レース)で回収率87.2%と勝てなかった。市場とモデルの確率の"
                        "ズレが大きい時だけ2位に切り替えると、同条件で146.6%(一番大きい的中3件を除いても"
                        "110.2%)と明確に上回った"),
        ("見送り", f'gapが{b.PICKIN_GAP_MIN:.1f}未満、または2位のオッズが{b.PICKIN_MIN_ODDS}倍未満なら、'
                 'そのレースは買わない(条件が狭いため月10〜15件程度とかなり稀)'),
    ]
    rows = "".join(f'<div class="boat"><div><b>{title}</b><br><span class="sub">{body}</span></div></div>' for title, body in steps)
    return (f'<div class="card"><b>イン(逃げ切り)・逆張りのロジック</b>{rows}</div>'
            '<div class="card"><p class="sub" style="margin:0">2026年6月〜10月・nige80%以上の実オッズ'
            'フルセンサス1,130レースで検証(確率1位そのまま=87.2%→gap逆張りで2位に切替=146.6%、'
            '一番大きい的中3件を除いても110.2%)。0.70〜0.80%帯はまだ未検証。目安であり保証ではありません。'
            'パラメータは今後の検証で変わることがあります。</p></div>')


def venue_page(date, jcd, infos, preds, now):
    v = VENUES[jcd]
    items = ""
    cur_marked = False
    lres = live_result.load(date)
    for i, info in enumerate(infos):
        pred = preds.get(f"{jcd}-{info['race']:02d}")
        st = race_status(date, info, pred, now)
        badge = {"hot": '<span class="rst s-hot">予想公開中</span>', "wait": '<span class="rst s-wait">展示待ち</span>',
                 "done": '<span class="rst s-done">締切</span>'}[st]
        if st == "hot":
            x = _rank_of(date, jcd, info["race"], pred)
            if x:
                (rk, _, word, _), fav, _ = x
                badge = (f'<span class="sub" style="margin-left:auto;text-align:right;font-size:12px">{html.escape(hook(x[2])[0])}</span>'
                         f'<span class="rank rank-{rk}" style="width:26px;height:26px;font-size:14px;margin:0 0 0 8px">{rk}</span>')
        if st == "done":
            res = lres.get(f"{jcd}-{info['race']:02d}")
            x = res and res.get("combo3t") and _rank_of(date, jcd, info["race"], pred)
            if x:
                lab, ok = _judge(x[2], res)
                badge = (f'<span class="sub" style="margin-left:auto">{res["combo3t"]}</span>'
                         + (f'<span class="ok" style="margin-left:8px">{lab.replace(" 的中", "")}◎</span>' if ok else '<span class="ng" style="margin-left:8px">外れ</span>'))
        cur_id = ""
        if not cur_marked and st in ("hot", "wait"):
            cur_id = ' id="cur"'
            cur_marked = True
        items += (f'<a{cur_id} href="/{date}/{jcd}/{info["race"]:02d}.html"><span class="rno">{info["race"]}R</span>'
                  f'<span><span class="sub">{info["deadline"]}</span> {html.escape(info["rtype"])}</span>{badge}</a>')
        if i == 5:
            items += f"</div>{ad()}<div class='card list'>"
    head = (f'<h1>{v} {jp(date)}</h1><p class="sub">{html.escape(infos[0]["title"])}・{infos[0]["day"]}日目'
            f'・<a href="/venue/{SLUG[jcd]}.html" style="color:var(--ac)">{v}の特徴</a>'
            f'・<a href="/{date}/{jcd}/standings.html" style="color:var(--ac)">節間順位表{"・オリ展" if jcd in ORIG_JCD else ""}</a></p>')
    scroll = '<script>document.getElementById("cur")?.scrollIntoView({block:"center"})</script>'
    return page(f"{v} {jp(date)} 出走表・展開予想", head + f"<div class='card list'>{items}</div>" + scroll,
                f"{v}の全レースの出走表と1マーク展開予想", f"/{date}/{jcd}/")


ORIG_JCD = {"01"}   # オリジナル展示を保存している場(scripts/fetch_orig.py)
ORIG_KINDS = ("まわり足", "半周ラップ", "展示タイム", "直線タイム")


def _orig_for(jcd, date, start):
    """その節のオリジナル展示(保存した中で date 以前の一番新しいもの)。{選手名(空白なし): {種類: [枠]}}"""
    d = DATA / "orig_tenji" / jcd
    if not d.exists():
        return {}
    fs = sorted(f for f in d.glob("*.json") if start <= f.stem <= date)
    if not fs:
        return {}
    try:
        return json.loads(fs[-1].read_text()).get("racers", {})
    except Exception:
        return {}


def standings_page(date, jcd, info0, series, n_series, people):
    """節間順位表(全選手の得点率・着順・🔥⚔の印)と、オリジナル展示がある場はその一覧。people: {登番: (名前, 級)}"""
    v = VENUES[jcd]
    day = info0["day"]
    start = (dt.datetime.strptime(date, "%Y%m%d") - dt.timedelta(days=max(day, 1) - 1)).strftime("%Y%m%d")
    rows = ""
    order = sorted(series.items(), key=lambda kv: (kv[1]["pos"], -kv[1]["n"]))
    for tb, x in order:
        name, grade = people.get(tb, (tb, ""))
        tags = form_tags(x, n_series, dict(info0, rtype="予選"))
        rows += (f'<tr><td>{x["pos"]}</td><td style="text-align:left;white-space:nowrap">{html.escape(name)}{tags}'
                 f' <span class="sub" style="font-size:10.5px">{html.escape(str(grade))}</span></td>'
                 f'<td><b>{x["pt"]:.2f}</b></td><td>{x["n"]}</td><td style="text-align:left;font-size:12px;letter-spacing:-.02em">{html.escape(x["seq"])}</td></tr>')
    table = ('<div class="card"><b>節間順位表</b> <span class="sub">' + f'{day}日目の朝まで・{n_series}人</span>'
             '<div style="overflow-x:auto"><table class="tt" style="width:100%;border-collapse:collapse;font-size:13px;text-align:center;margin-top:4px">'
             '<tr class="sub"><th>位</th><th style="text-align:left">選手</th><th>平均点</th><th>走</th><th style="text-align:left">着順</th></tr>'
             + rows + '</table></div><p class="sub" style="margin:6px 0 0">平均点は1着10・2着8・3着6・4着4・5着2・6着1点の目安。'
             '🔥好調＝3走以上で平均7点以上か直近3走すべて2着以内。⚔勝負駆け＝3日目以降で準優の境目（目安18位）の前後。</p></div>') if rows else \
            '<div class="card"><b>節間順位表</b><p class="sub">まだこの節の成績がありません（初日）。</p></div>'
    orig = _orig_for(jcd, date, start) if jcd in ORIG_JCD else {}
    otab = ""
    if orig:
        def last(vals):
            xs = [x for x in (vals or []) if x is not None]
            return xs[-1] if xs else None
        def avg(vals):
            xs = [x for x in (vals or []) if x is not None]
            return sum(xs) / len(xs) if xs else None
        recs = []
        for nm, kv in orig.items():
            recs.append((nm, {k: (last(kv.get(k)), avg(kv.get(k))) for k in ORIG_KINDS}))
        best = {}
        for k in ORIG_KINDS:   # どれも小さいほど速い。直近の値で上位3人に色
            vals = sorted(x[1][k][0] for x in recs if x[1][k][0] is not None)
            best[k] = vals[2] if len(vals) >= 3 else (vals[-1] if vals else None)
        recs.sort(key=lambda x: (x[1]["まわり足"][0] is None, x[1]["まわり足"][0] or 0))
        def cell(k, vv):
            lv, av = vv
            if lv is None:
                return "<td>―</td>"
            hot = best.get(k) is not None and lv <= best[k]
            return (f'<td style="{"color:var(--hot);font-weight:700" if hot else ""}">{lv:.2f}'
                    f'<span class="sub" style="font-size:10px;display:block;line-height:1.1">{av:.2f}</span></td>')
        orows = "".join(f'<tr><td style="text-align:left;white-space:nowrap">{html.escape(nm)}</td>'
                        + "".join(cell(k, kv[k]) for k in ORIG_KINDS) + "</tr>" for nm, kv in recs)
        otab = ('<div class="card"><b>オリジナル展示</b> <span class="sub">直近の値（下の小さい数字は節間の平均）・速い順に上位3人を赤字</span>'
                '<div style="overflow-x:auto"><table class="tt" style="width:100%;border-collapse:collapse;font-size:12.5px;text-align:center;margin-top:4px">'
                '<tr class="sub"><th style="text-align:left">選手</th><th>まわり足</th><th>半周</th><th>展示</th><th>直線</th></tr>'
                + orows + f'</table></div><p class="sub" style="margin:6px 0 0">{v}公式サイトの選手・タイムデータより。どれも小さいほど速い。'
                'まわり足はターンの速さ、直線は伸び。並びはまわり足の速い順。</p></div>')
    body = (f'<h1>{v} 節間順位表</h1><p class="sub">{html.escape(info0["title"])}・{jp(date)} {day}日目'
            f'・<a href="/{date}/{jcd}/" style="color:var(--ac)">{v}のレース一覧に戻る</a></p>'
            + (('<div class="ptabs"><input type="radio" name="pt" id="pt1" checked><label for="pt1">順位表</label>'
                '<input type="radio" name="pt" id="pt2"><label for="pt2">オリ展</label>'
                f'<div class="pp pp1">{table}</div><div class="pp pp2">{otab}</div></div>') if otab else table))
    return page(f"{v} 節間順位表{'・オリ展' if otab else ''} {jp(date)}", body,
                f"{v}の節間順位（得点率・着順）{'とオリジナル展示（まわり足・直線）' if otab else ''}", f"/{date}/{jcd}/standings.html")


def _trifecta_matches(pred, combo3t):
    tri = pred.get("scene", {}).get("trifecta") if pred else None
    if not tri or not combo3t:
        return False
    waku = [b["waku"] for b in pred["boats"]]
    want = tuple(int(x) for x in combo3t.split("-"))
    top = tuple(waku[i] for i in tri[0][:3])
    return top == want


def _payout_html(date, payouts, preds):
    if not payouts:
        return ""
    rows = ""
    for p in payouts:
        jcd, race, combo, amt = p["jcd"], int(p["race"]), p["combo3t"], int(p["payout3t"])
        pred = preds.get(f"{jcd}-{race:02d}")
        badge = '<span class="rst s-hot">本命シナリオ的中！</span>' if _trifecta_matches(pred, combo) else ""
        rows += (f'<a href="/{date}/{jcd}/{race:02d}-result.html"><span class="rno" style="width:80px">{VENUES[jcd]} {race}R</span>'
                 f'<span>{combo} <b>{amt:,}円</b></span>{badge}</a>')
    return f"<h2>本日の高配当（万舟以上）</h2><div class='card list'>{rows}</div>"


def _with_live_payouts(payouts, date, thr=10000):
    """成績ファイルがまだのレースの万舟を、レース結果ページから取り込んだ結果で補う"""
    have = {(p["jcd"], int(p["race"])) for p in payouts}
    for k, v in live_result.load(date).items():
        jcd, race = k[:2], int(k[3:])
        if (jcd, race) not in have and v.get("payout3t") and v["payout3t"] >= thr:
            payouts.append(dict(jcd=jcd, race=race, combo3t=v["combo3t"], payout3t=v["payout3t"]))
    return sorted(payouts, key=lambda p: -p["payout3t"])


def _rank_of(date, jcd, race, pred):
    """レースの堅さのランク(S〜C)と本命の艇番。予想が出ていなければNone"""
    if not (pred and pred.get("version") == "final"):
        return None
    ck = (date, jcd, race, id(pred))
    if ck not in _RANK_CACHE:
        _RANK_CACHE[ck] = _rank_of_raw(date, jcd, race, pred)
    return _RANK_CACHE[ck]


_RANK_CACHE = {}


def _rank_of_raw(date, jcd, race, pred):
    vw = race_view_of(date, dict(jcd=jcd, race=race), pred)
    if not vw:
        return None
    p5 = sum(p for _, p in vw["top3"][:5])
    rk = next(x for x in RANKS if p5 >= x[1])
    fav = max(vw["boats"], key=lambda b: b["p1"])
    return rk, fav, vw


def _next_races_html(date, prog_day, preds, now, n=6):
    """トップの「次のレース」: 締切が近い順に、ランク・本命・おすすめの1点目"""
    rows = []
    for r in prog_day.drop_duplicates(["jcd", "race"]).itertuples():
        t = dl_dt(date, r.deadline)
        if t > now:
            rows.append((t, r.jcd, int(r.race), r.deadline))
    rows = sorted(rows)[:n]
    if not rows:
        return ""
    out = ""
    for t, j, race, dl in rows:
        x = _rank_of(date, j, race, preds.get(f"{j}-{race:02d}"))
        mins = int((t - now).total_seconds() // 60)
        if x:
            (rk, _, word, _), fav, vw = x
            badge = f'<span class="rank rank-{rk}">{rk}</span>'
            info = f'{hook(vw)[0]}・{vw["top3"][0][0]}'
        else:
            badge = '<span class="rank rank-w">展示<br>待ち</span>'
            op = (t - dt.timedelta(minutes=20)).strftime("%H:%M")
            pp = preds.get(f"{j}-{race:02d}")
            pv = race_view_of(date, dict(jcd=j, race=race), pp) if pp and pp.get("tri") else None
            info = f"見立て：{hook(pv)[0]}" if pv else f"{op}ごろ予想を公開"
        out += (f'<a class="nx" href="/{date}/{j}/{race:02d}.html">{badge}<span class="t"><b>{VENUES[j]} {race}R</b>'
                f'<span class="sub">{info}</span></span><span class="dl">{dl}<small data-dl="{t.isoformat()}">あと{mins}分</small></span></a>')
    return ('<h2>次のレース <span class="sub">S＝堅い 〜 C＝混戦・<a href="/today.html" style="color:var(--ac)">今日の注目</a></span></h2>'
            f'<div class="card" style="padding:2px 12px">{out}</div>')


def _judge(vw, res):
    """結果と予想の突き合わせ → (印の文字, 当たりか)"""
    c3, c2 = res.get("combo3t"), res.get("combo2t")
    fav = max(vw["boats"], key=lambda b: b["p1"])["waku"]
    if c3 in [c for c, _ in vw["top3"][:5]]:
        return "3連単5点 的中", True
    if c2 and c2 == vw["top2"][0][0]:
        return "2連単1番手 的中", True
    if c3 and c3.split("-")[0] == str(fav):
        return "本命1着", True
    return "外れ", False


def _recent_results_html(date, prog_day, preds, now, n=4):
    """トップの「さっきの結果」: 締切を過ぎたレースの結果と、予想が当たったか(外れも出す)"""
    live = live_result.load(date)
    rows = []
    for r in prog_day.drop_duplicates(["jcd", "race"]).itertuples():
        key = f"{r.jcd}-{int(r.race):02d}"
        res = live.get(key)
        if dl_dt(date, r.deadline) <= now and res and res.get("combo3t"):
            x = _rank_of(date, r.jcd, int(r.race), preds.get(key))
            if x:
                rows.append((r.deadline, r.jcd, int(r.race), res, x[2]))
    if not rows:
        return ""
    judged = [(dl, j, race, res, _judge(vw, res)) for dl, j, race, res, vw in rows]
    hit = sum(1 for *_, (_, ok) in judged if ok)
    out = ""
    best = ""
    if ENT:
        h5 = [(float(res.get("payout3t") or 0), j, race, res) for dl, j, race, res, (lab, ok) in judged if lab.startswith("3連単")]
        if h5:
            pay, j, race, res = max(h5)
            best = (f'<a class="ent-best" href="/{date}/{j}/{race:02d}-result.html"><div class="eb-h">本日の的中ハイライト</div><div class="eb-b"><span>'
                    f'<b>{VENUES[j]} {race}R</b><span class="s">3連単 {res["combo3t"]}（おすすめ5点で的中）</span></span>'
                    f'<span class="pay">{int(pay):,}円<small>100円あたりの払戻</small></span></div></a>')
        h5n = sum(1 for *_, (lab, ok) in judged if ok and lab.startswith("3連単"))
        best += (f'<div class="ent-score"><div class="sh">本日の戦績（おすすめ5点）</div><div><b>{len(judged)}</b><span>結果が出たレース</span></div><div><b>{h5n}</b><span>5点で的中</span></div>'
                 f'<div><b>{h5n / len(judged):.0%}</b><span>的中率</span></div></div>')
    for dl, j, race, res, (lab, ok) in sorted(judged, reverse=True)[:n]:
        pay = f'{int(res["payout3t"]):,}円' if res.get("payout3t") else ""
        short = {"3連単5点 的中": "3単<br>的中", "2連単1番手 的中": "2単<br>的中", "本命1着": "本命<br>1着"}
        mark = (f'<span class="ok">{short.get(lab, lab) if ENT else lab}</span>' if ok else f'<span class="ng">{lab}</span>')
        out += (f'<a class="res" href="/{date}/{j}/{race:02d}-result.html"><span class="t"><b>{VENUES[j]} {race}R</b> '
                f'<span class="sub">{res["combo3t"]} {pay}</span></span>{mark}</a>')
    return best + (f'<h2>さっきの結果 <span class="sub">今日 {len(judged)}レース中 {hit}レースで予想が的中・'
            '<a href="/record.html" style="color:var(--ac)">実績</a></span></h2>'
            f'<div class="card" style="padding:2px 12px">{out}</div>')


SLUG = {"01": "kiryu", "02": "toda", "03": "edogawa", "04": "heiwajima", "05": "tamagawa", "06": "hamanako", "07": "gamagori",
        "08": "tokoname", "09": "tsu", "10": "mikuni", "11": "biwako", "12": "suminoe", "13": "amagasaki", "14": "naruto",
        "15": "marugame", "16": "kojima", "17": "miyajima", "18": "tokuyama", "19": "shimonoseki", "20": "wakamatsu",
        "21": "ashiya", "22": "fukuoka", "23": "karatsu", "24": "omura"}


@functools.lru_cache(maxsize=1)
def _venue_stats():
    p = DATA / "venue_stats.json"
    return json.loads(p.read_text()) if p.exists() else {}


@functools.lru_cache(maxsize=1)
def rank_record():
    """的中実績: サイトに出した予想(締切前のオッズを混ぜたもの)を、結果と突き合わせた記録。
    {"all": {ランク: [レース数, 5点的中, 2連単1番手的中, 本命1着]}, 場コード: {...}, "since": 最初の日}"""
    out, since = {}, None
    for f in sorted((DATA / "odds_live").glob("*.json")):
        date = f.stem
        pp = DATA / "predictions" / f"{date}.json"
        if not pp.exists():
            continue
        preds = json.loads(pp.read_text())["races"]
        live = live_result.load(date)
        odds = race_view.load_odds(date)
        ents = _entries(date)
        for key, od in odds.items():
            res, pred = live.get(key), preds.get(key)
            if not res or not res.get("combo3t") or not pred or pred.get("version") != "final":
                continue
            try:
                lv = ents.get(key)
                v = race_view.view(pred, date, od, lv if isinstance(lv, dict) else None)
            except Exception:
                continue
            if not v:
                continue
            p5 = sum(p for _, p in v["top3"][:5])
            rk = next(x for x in RANKS if p5 >= x[1])[0]
            fav = max(v["boats"], key=lambda b: b["p1"])["waku"]
            row = [1, int(res["combo3t"] in [c for c, _ in v["top3"][:5]]), int(res.get("combo2t") == v["top2"][0][0]),
                   int(res["combo3t"].split("-")[0] == str(fav))]
            for g in ("all", key[:2]):
                a = out.setdefault(g, {}).setdefault(rk, [0, 0, 0, 0])
                for i, x in enumerate(row):
                    a[i] += x
            since = since or date
    out["since"] = since
    return out


def _record_table(rec):
    if not rec:
        return '<p class="sub">まだ記録がありません</p>'
    rows = ""
    for rk, _, word, hist in RANKS:
        a = rec.get(rk)
        if not a or not a[0]:
            continue
        n = a[0]
        rows += (f'<tr><td><span class="rank rank-{rk}" style="width:24px;height:24px;font-size:13px">{rk}</span></td><td>{n}</td>'
                 f'<td><b>{a[1] / n:.0%}</b> <span class="sub">({hist})</span></td><td>{a[2] / n:.0%}</td><td>{a[3] / n:.0%}</td></tr>')
    if not rows:
        return '<p class="sub">まだ記録がありません</p>'
    return ('<div style="overflow-x:auto"><table style="width:100%;border-collapse:collapse;font-size:13px;text-align:center;white-space:nowrap">'
            '<tr class="sub"><th></th><th>レース</th><th>3連単5点</th><th>2連単1点</th><th>本命1着</th></tr>' + rows + '</table></div>'
            '<p class="sub" style="margin:4px 0 0">( )内は過去データでの見込み。ランクが高いほど当たる、が予想どおりかを見る表です。</p>')


def _yoso_line(a):
    """予想(4,000円)の短い成績: レース・的中率・回収率"""
    return f'{a[0]}レース・的中{a[1] / a[0]:.0%}・回収率{a[3] / a[2]:.0%}' if a and a[0] else "まだなし"


def record_page():
    rec = rank_record()
    allr = rec.get("all", {})
    n5 = sum(a[0] for a in allr.values()) if allr else 0
    since = jp(rec["since"]) if rec.get("since") else "―"
    yr = yoso_record()
    ya = yr.get("all")
    venues = sorted(k[2:] for k in yr if k.startswith("場:"))
    body = ('<h1>的中実績</h1><p class="sub">各レースの「予想（4,000円）」（本線・抑え・穴）を、そのときのオッズのまま'
            f'レース結果と突き合わせた記録です。{jp(YOSO_SINCE)}から {_yoso_line(ya)}。毎日自動で更新します。</p>'
            '<h2>予想（4,000円）の成績 <span class="sub">ランク別</span></h2><div class="card">'
            '<p class="sub" style="margin:0 0 6px">堅いランクほどよく当たり、混戦ほど当たった時の払戻が大きくなります。</p>'
            + _yoso_record_table() + '</div>'
            '<h2>場ごと <span class="sub">予想（4,000円）</span></h2><div class="card g2 g3">'
            + "".join(f'<a class="cell" href="/venue/{SLUG[j]}.html"><b>{VENUES[j]}</b>'
                      f'<span class="sub">{_yoso_line(yr["場:" + j])}</span></a>' for j in venues)
            + '</div>'
            f'<h2>参考: 確率の上位5点 <span class="sub">{since}から {n5}レース</span></h2><div class="card">'
            '<p class="sub" style="margin:0 0 6px">予想した確率の高い3連単5点に、そのレースの答えが入っていたか。'
            '予想の確率そのものの当たり具合を見る表です（買い目ではありません）。</p>' + _record_table(allr) + '</div>' + ad())
    return page("的中実績", body, "競艇予想のランク別・場ごとの的中実績。予想した確率どおりに当たっているかを毎日公開。", "/record.html")


def _venue_lines(jcd, st):
    """場の特徴をひとことで(全国平均と比べて)"""
    allc = _venue_stats().get("_all", {}).get("course", [0.55, 0.13, 0.12, 0.1, 0.06, 0.02])
    c1 = st["course"][0][0]
    out = []
    if c1 >= allc[0] + 0.03:
        out.append(f"インが強い場（1コースの1着 {c1:.0%}、全国平均 {allc[0]:.0%}）")
    elif c1 <= allc[0] - 0.03:
        out.append(f"インが弱めの場（1コースの1着 {c1:.0%}、全国平均 {allc[0]:.0%}）")
    else:
        out.append(f"インの強さは全国並み（1コースの1着 {c1:.0%}）")
    best = max(range(1, 6), key=lambda k: st["course"][k][0] - allc[k])
    if st["course"][best][0] - allc[best] >= 0.01:
        out.append(f"{best + 1}コースが全国平均より勝てる（{st['course'][best][0]:.0%}）")
    km = {k: v for k, v in st["kimarite"].items() if k != "逃げ"}
    if km:
        k, v = max(km.items(), key=lambda kv: kv[1])
        out.append(f"イン以外の決まり手は「{k}」が多い（1着の{v:.0%}）")
    if st.get("manshu") is not None:
        out.append(f"万舟（3連単100倍以上）は {st['manshu']:.0%}、3連単の真ん中の配当は {st['pay_median']:,.0f}円")
    if st.get("lady_in") is not None and st.get("lady_races", 0) >= 50:
        out.append(f"女子戦ではインの1着 {st['lady_in']:.0%}")
    return out


TIDAL = {"03", "04", "06", "07", "08", "09", "10", "14", "15", "16", "17", "18", "19", "20", "22", "23", "24"}   # 潮の影響がある場(fetch_tide.VENUE_STATION)


@functools.lru_cache(maxsize=1)
def _venue_wind():
    """場ごと・風速ごとの1コースの1着の割合 {場: [(区分, 割合, レース数)]}"""
    fs = [DATA / "results" / f"{y}.parquet" for y in (2024, 2025, 2026)]
    fs = [f for f in fs if f.exists()]
    if not fs:
        return {}
    d = pd.concat([pd.read_parquet(f, columns=["date", "jcd", "race", "rank", "course", "wind"]) for f in fs])
    d = d[pd.to_numeric(d["rank"], errors="coerce") == 1].drop_duplicates(["date", "jcd", "race"])
    d = d.assign(w=pd.to_numeric(d.wind, errors="coerce"), inw=pd.to_numeric(d.course, errors="coerce") == 1).dropna(subset=["w"])
    d["b"] = pd.cut(d.w, [-1, 2, 4, 6, 99], labels=["0〜2m", "3〜4m", "5〜6m", "7m以上"])
    out = {}
    for (j, b), g in d.groupby(["jcd", "b"], observed=True):
        if len(g) >= 30:
            out.setdefault(j, []).append((str(b), float(g.inw.mean()), len(g)))
    return out


def _venue_water(jcd, st):
    """場の水面の説明(文章)と、風速ごとのインの強さ"""
    v = VENUES[jcd]
    allc = _venue_stats().get("_all", {}).get("course", [0.55])
    c1 = st["course"][0][0] if st else None
    txt = []
    if c1 is not None:
        if c1 >= allc[0] + 0.03:
            txt.append(f"{v}は1コースの1着が{c1:.0%}と全国平均（{allc[0]:.0%}）より高く、インを中心に組み立てやすい場です。"
                       "そのぶん本命の配当は低くなりやすいので、2着・3着の組み合わせで妙味を探すことになります。")
        elif c1 <= allc[0] - 0.03:
            txt.append(f"{v}は1コースの1着が{c1:.0%}と全国平均（{allc[0]:.0%}）より低く、外のコースの攻めが決まりやすい場です。"
                       "1コースの選手の力やスタートの速さを確かめてから、逃げを信じるかを決めたいところです。")
        else:
            txt.append(f"{v}の1コースの1着は{c1:.0%}で、全国平均（{allc[0]:.0%}）とほぼ同じです。"
                       "レースごとの選手の力関係や展示の気配がそのまま結果に出やすい場といえます。")
    if jcd in TIDAL:
        txt.append(f"{v}は海や河口の水面で、潮の満ち引きの影響を受けます。満潮と干潮で水位や流れが変わるので、"
                   'レースの時刻がどちらに近いかも予想のヒントになります（<a href="/guide/wind.html" style="color:var(--ac)">風・波・潮の話</a>）。')
    else:
        txt.append(f"{v}は潮の満ち引きの影響を受けない水面です。水面の変化は主に風と波で起きます。")
    rows = _venue_wind().get(jcd) or []
    tbl = ""
    if len(rows) >= 2:
        tbl = "".join(f'<div class="boat" style="padding:4px 0"><span style="width:6em;font-size:13px">風 {b}</span>'
                      f'<span style="flex:1;font-size:13px">1コースの1着 <b>{p:.0%}</b> <span class="sub">{n:,}レース</span></span>'
                      f'<span class="bar" style="width:90px"><i style="width:{p * 100 / 0.8:.0f}%"></i></span></div>' for b, p, n in rows)
        lo, hi = rows[0][1], rows[-1][1]
        txt.append(f"風が弱いとき（{rows[0][0]}）の1コースの1着は{lo:.0%}、強いとき（{rows[-1][0]}）は{hi:.0%}でした。"
                   + ("風が強くなるほどインが崩れやすい場です。" if hi <= lo - 0.05 else "風の強さによるインの崩れは比較的小さい場です。"))
    body = "".join(f"<p>{t}</p>" for t in txt)
    return (f'<h2>{v}の水面と風</h2><div class="card" style="font-size:14px">{body}'
            + (f'<p class="sub" style="margin:8px 0 2px">2024年〜・風速ごとの1コースの1着</p>{tbl}' if tbl else "") + '</div>')


PLACE = {"01": "群馬県みどり市", "02": "埼玉県戸田市", "03": "東京都江戸川区", "04": "東京都大田区", "05": "東京都府中市",
         "06": "静岡県湖西市", "07": "愛知県蒲郡市", "08": "愛知県常滑市", "09": "三重県津市", "10": "福井県坂井市",
         "11": "滋賀県大津市", "12": "大阪府大阪市", "13": "兵庫県尼崎市", "14": "徳島県鳴門市", "15": "香川県丸亀市",
         "16": "岡山県倉敷市", "17": "広島県廿日市市", "18": "山口県周南市", "19": "山口県下関市", "20": "福岡県北九州市",
         "21": "福岡県遠賀郡芦屋町", "22": "福岡県福岡市", "23": "佐賀県唐津市", "24": "長崎県大村市"}
SEASON = (("春（3〜5月）", (3, 4, 5)), ("夏（6〜8月）", (6, 7, 8)), ("秋（9〜11月）", (9, 10, 11)), ("冬（12〜2月）", (12, 1, 2)))


def _rank24(jcd, f, high=True):
    """24場の中で何番目か(f(st)が大きい順 or 小さい順)"""
    vs = {j: f(x) for j, x in _venue_stats().items() if j != "_all" and f(x) is not None}
    if jcd not in vs:
        return None
    return sorted(vs, key=lambda j: -vs[j] if high else vs[j]).index(jcd) + 1


def _rank_say(n, more, less):
    """24場の順位を「いちばん多い」「3番目に少ない」などに(nは多い順の順位)"""
    if n <= 12:
        return f"24場でいちばん{more}" if n == 1 else f"24場で{n}番目に{more}"
    m = 25 - n
    return f"24場でいちばん{less}" if m == 1 else f"24場で{m}番目に{less}"


def _season_rates(st):
    mon = {m: (p, n) for m, p, n in st.get("month", [])}
    out = []
    for name, ms in SEASON:
        n = sum(mon[m][1] for m in ms if m in mon)
        if n >= 300:
            out.append((name, sum(mon[m][0] * mon[m][1] for m in ms if m in mon) / n))
    return out if len(out) == 4 else None


def _lose_share(st, c):
    return dict((int(k), x) for k, x in st.get("lose_to", [])).get(c)


def _wind_drop(jcd):
    rows = _venue_wind().get(jcd) or []
    return rows[0][1] - rows[-1][1] if len(rows) >= 2 else None


def _venue_facts(jcd, st):
    """場の数字のうち、24場の中で目立つものだけを(目立ち度, 文章)で返す。
    全部の場に同じ項目を並べると似た文章になるので、その場で端に寄っている項目だけを書く"""
    out = []

    def add(f, mk, high=True):
        n = _rank24(jcd, f, high)
        if n is None:
            return
        e = abs(n - 12.5)
        if e >= 5.5:   # 24場の上下7場に入る時だけ
            out.append((e, mk(n, n <= 12)))

    # 1コースが負けた時に勝つコース(いちばん端に寄っているコースだけ)
    km = st.get("course_kimarite", {})
    best = None
    for c in (2, 3, 4, 5):
        n = _rank24(jcd, lambda x, c=c: _lose_share(x, c) or 0)
        if n is not None and (best is None or abs(n - 12.5) > abs(best[1] - 12.5)):
            best = (c, n)
    if best and abs(best[1] - 12.5) >= 5.5:
        c, n = best
        sh = _lose_share(st, c) or 0
        how = km.get(str(c))
        if n <= 12:
            t = (f"1コースが負けたレースのうち{sh:.0%}は{c}コースの勝ちで、{_rank_say(n, '多い', '少ない')}割合です。"
                 + (f"勝ち方は「{how[0]}」が{how[1]:.0%}。" if how else "") + f"インが危ないと見たら、まず{c}コースの頭を考えたい場です。")
        else:
            t = (f"1コースが負けた時に{c}コースが勝つのは{sh:.0%}だけで、{_rank_say(n, '多い', '少ない')}割合です。"
                 f"{c}コースの頭は、ほかの場より割り引いて考えられます。")
        out.append((abs(n - 12.5), t))
    pa = lambda x: (x.get("part") or {}).get("9〜12R", 0) - (x.get("part") or {}).get("1〜4R", 0)
    part = st.get("part") or {}
    if len(part) == 3:
        add(pa, lambda n, hi: (f"1〜4Rのインの1着は{part['1〜4R']:.0%}、9〜12Rは{part['9〜12R']:.0%}。前半と後半の差は{_rank_say(n, '大きい', '小さい')}です。"
                               + ("前半はインを疑い、後半は逃げを信じる、という時間帯での使い分けがよく効きます。" if hi else
                                  "前半のレースでもインが崩れにくく、時間帯で考え方を変える必要はあまりありません。")))
    sr = lambda x: (lambda r: max(y for _, y in r) - min(y for _, y in r) if r else None)(_season_rates(x))
    ss = _season_rates(st)
    if ss:
        hi_s, lo_s = max(ss, key=lambda x: x[1]), min(ss, key=lambda x: x[1])
        add(sr, lambda n, hi: (f"季節でインの強さが大きく変わる場で、{hi_s[0]}は{hi_s[1]:.0%}、{lo_s[0]}は{lo_s[1]:.0%}（差は{_rank_say(n, '大きい', '小さい')}）。"
                               f"{lo_s[0][:1]}は逃げの信頼度を一段下げて見たいところです。" if hi else
                               f"一年を通してインの強さがほとんど変わらない場です（いちばん高い{hi_s[0]}が{hi_s[1]:.0%}、低い{lo_s[0]}が{lo_s[1]:.0%}）。"))
    wd = st.get("wind_dir") or []
    if len(wd) >= 2:
        bw, ww = max(wd, key=lambda x: x[1]), min(wd, key=lambda x: x[1])
        add(lambda x: (lambda w: max(y[1] for y in w) - min(y[1] for y in w) if len(w) >= 2 else None)(x.get("wind_dir") or []),
            lambda n, hi: (f"風向きでインの強さが変わりやすく、{bw[0]}の風なら{bw[1]:.0%}、{ww[0]}の風だと{ww[1]:.0%}（差は{_rank_say(n, '大きい', '小さい')}）。展示前の風向きは必ず確かめたい場です。" if hi else
                           f"風向きによるインの強さの差は{_rank_say(n, '大きい', '小さい')}です。よく吹くのは「{wd[0][0]}」の風です。"))
    wdr = _wind_drop(jcd)
    if wdr is not None:
        rows = _venue_wind()[jcd]
        n = sorted((j for j in SLUG if _wind_drop(j) is not None), key=lambda j: -_wind_drop(j)).index(jcd) + 1
        if abs(n - 12.5) >= 5.5:
            out.append((abs(n - 12.5), f"風速{rows[-1][0]}の日はインの1着が{rows[-1][1]:.0%}まで下がり、風が弱い日（{rows[0][1]:.0%}）との差は{_rank_say(n, '大きい', '小さい')}です。強風の日は外の艇を厚めに。"
                        if n <= 12 else f"風速{rows[-1][0]}の日のインの1着は{rows[-1][1]:.0%}、風が弱い日は{rows[0][1]:.0%}で、風による下がり方は{_rank_say(n, '大きい', '小さい')}です。"))
    if st.get("st1") is not None:
        add(lambda x: x.get("st1"), lambda n, hi: (f"1コースの平均スタートは{st['st1']:.2f}で、{_rank_say(n, '速い', '遅い')}数字です。"
                                                  + ("インがスタートで後れを取りにくい場です。" if hi else "インがスタートで遅れることもあり、2・3コースの攻めが入りやすくなります。")), high=False)
    if st.get("maezuke") is not None:
        add(lambda x: x.get("maezuke"), lambda n, hi: (f"枠番どおりに入らない艇（前付けなど）が{st['maezuke']:.0%}と、{_rank_say(n, '多い', '少ない')}場です。展示の進入を見てから予想を組み直したいところです。" if hi else
                                                     f"枠番どおりに入らない艇は{st['maezuke']:.0%}で、{_rank_say(n, '多い', '少ない')}割合です。ほぼ枠なりで進入が決まる場です。"))
    if st.get("manshu") is not None:
        add(lambda x: x.get("manshu"), lambda n, hi: (f"3連単が100倍を超える万舟は{st['manshu']:.0%}で、{_rank_say(n, '多い', '少ない')}割合です。配当の真ん中は{st['pay_median']:,.0f}円です。"
                                                    + ("穴を狙う価値のある場です。" if hi else "本命どおりに決まりやすく、点数を絞った買い方と相性がよい場です。")))
    if st.get("lady_in") is not None and st.get("lady_races", 0) >= 100:
        add(lambda x: x.get("lady_in") if x.get("lady_races", 0) >= 100 else None,
            lambda n, hi: f"女子戦ではインの1着が{st['lady_in']:.0%}（{st['lady_races']:,}レース）で、{_rank_say(n, '高い', '低い')}数字です。")
    six = st["course"][5][1]
    add(lambda x: x["course"][5][1], lambda n, hi: (f"6コースが2着以内に入るのは{six:.0%}で、{_rank_say(n, '多い', '少ない')}割合です。"
                                                   + ("大外を最初から消すのは危ない場です。" if hi else "大外は3着までの押さえで十分なことが多い場です。")))
    out.sort(key=lambda x: -x[0])
    return [t for _, t in out[:5]]


def _venue_story(jcd, st):
    """場ごとに中身が変わる「予想のポイント」の文章"""
    v = VENUES[jcd]
    if not st or "month" not in st:
        return ""
    c1 = st["course"][0][0]
    n_in = _rank24(jcd, lambda x: x["course"][0][0])
    top = f"ボートレース{v}は{PLACE[jcd]}にあるボートレース場です。" if jcd in PLACE else ""
    ps = [top + f"{st['since'][:4]}年からの{st['races']:,}レースで、1コースの1着は{c1:.0%}。"
          + f"{_rank_say(n_in, '高く', '低く')}、" + ("インを軸に組み立てやすい場です。" if n_in <= 8 else
             "外のコースの攻めが届きやすい場です。" if n_in >= 17 else "インの強さは全国の真ん中あたりです。")]
    facts = _venue_facts(jcd, st)
    if facts:
        ps.append(f"ほかの場と比べて{v}で特に目立つのは、次の点です。")
    body = "".join(f"<p>{html.escape(t)}</p>" for t in ps)
    if facts:
        body += '<ul style="padding-left:18px">' + "".join(f"<li style='margin-bottom:6px'>{html.escape(t)}</li>" for t in facts) + "</ul>"
    return (f'<h2>{v}を予想するときのポイント</h2><div class="card" style="font-size:14px">{body}'
            f'<p class="sub" style="margin:8px 0 0">BOATRACE公式の競走成績（{st["since"][:4]}年〜）を当サイトで集計し、24場の中での順位を出しています。</p></div>')


def _venue_series(items, title="この場の節のまとめ"):
    if not items:
        return ""
    lis = "".join(f'<a href="{clean_url(u)}"><span>{html.escape(lab)}<br><span class="sub">優勝 {html.escape(w)}</span></span></a>' for u, lab, w in items[:6])
    return f'<h2>{title}</h2><div class="card list">{lis}</div><p class="sub"><a href="/series/" style="color:var(--ac)">節のまとめをもっと見る</a></p>'


def venue_home(jcd, date, prog_day, preds, now, recent=None, series=None):
    """場の常設ページ(/venue/場.html): 今日のレースとランク、場の特徴、この場での的中実績"""
    v = VENUES[jcd]
    st = _venue_stats().get(jcd)
    g = prog_day[prog_day.jcd == jcd].drop_duplicates("race").sort_values("race") if len(prog_day) else prog_day
    rows = ""
    for r in g.itertuples():
        x = _rank_of(date, jcd, int(r.race), preds.get(f"{jcd}-{int(r.race):02d}"))
        badge = (f'<span class="sub" style="margin-left:auto">本命{x[1]["waku"]}</span>'
                 f'<span class="rank rank-{x[0][0]}" style="width:26px;height:26px;font-size:14px;margin:0 0 0 8px">{x[0][0]}</span>') if x else             ('<span class="rst s-done">締切</span>' if now >= dl_dt(date, r.deadline) else '<span class="rst s-wait">展示待ち</span>')
        rows += (f'<a href="/{date}/{jcd}/{int(r.race):02d}.html"><span class="rno">{int(r.race)}R</span>'
                 f'<span><span class="sub">{r.deadline}</span> {html.escape(r.rtype)}</span>{badge}</a>')
    today = (f'<h2>{jp(date)}のレース</h2><div class="card list">{rows}</div>' if rows
             else f'<h2>今日のレース</h2><div class="card"><p class="sub" style="margin:0">{jp(date)}は{v}の開催はありません。</p></div>')
    feat = ""
    if st:
        lines = "".join(f"<li>{html.escape(t)}</li>" for t in _venue_lines(jcd, st))
        allc = _venue_stats().get("_all", {}).get("course", [0] * 6)
        bars = "".join(f'<div class="boat" style="padding:5px 0">{chip(k + 1)}<span style="flex:1;font-size:13px">1着 <b>{st["course"][k][0]:.0%}</b>'
                       f'<span class="sub">（全国{allc[k]:.0%}）・2着以内 {st["course"][k][1]:.0%}</span></span>'
                       f'<span class="bar" style="width:90px"><i style="width:{st["course"][k][0] * 100 / 0.7:.0f}%"></i></span></div>'
                       for k in range(6))
        feat = (f'<h2>{v}の特徴</h2><div class="card"><ul style="margin:0;padding-left:18px;font-size:14px">{lines}</ul></div>'
                f'<h2>コース別の成績 <span class="sub">{st["since"][:4]}年〜・{st["races"]:,}レース</span></h2><div class="card">{bars}</div>')
    rec = rank_record().get(jcd)
    ya = yoso_record().get("場:" + jcd)
    record = ((f'<h2>{v}での的中実績</h2><div class="card"><p style="margin:0">予想（4,000円）: <b>{_yoso_line(ya)}</b></p>'
               + (f'<p class="sub" style="margin:4px 0 0">当たった時の払戻の真ん中 {sorted(ya[4])[len(ya[4]) // 2]:,.0f}円</p>' if ya and ya[4] else "")
               + (f'<p class="sub" style="margin:10px 0 4px">参考: 確率の上位5点</p>{_record_table(rec)}' if rec else "") + '</div>')
              if (ya or rec) else "")
    rc = ""
    if recent:
        top = recent["top"]
        rc = (f'<h2>最近の{v} <span class="sub">直近30日・{recent["days"]}日間 {recent["n"]}レース</span></h2><div class="card"><ul style="margin:0;padding-left:18px;font-size:14px">'
              f'<li>1号艇の1着 {recent["w1"]:.0%}' + (f'（いつもは {st["course"][0][0]:.0%}）' if st else "") + '</li>'
              + (f'<li>万舟 {recent["manshu"]:.0%}</li>' if recent["manshu"] is not None else "")
              + (f'<li>一番の高配当 {jp(top[0])} {top[1]}R {top[2]} {top[3]:,}円</li>' if top else "") + '</ul></div>')
    faq = ""
    if st:
        c1 = st["course"][0][0]
        allc = _venue_stats().get("_all", {}).get("course", [0.55])
        faq = (f'<h2>{v}のよくある疑問</h2><div class="card" style="font-size:14px">'
               f'<p><b>{v}はインが強い？</b><br>1コースの1着は {c1:.0%} で、全国平均の {allc[0]:.0%} と比べて'
               f'{"強め" if c1 >= allc[0] + 0.03 else ("弱め" if c1 <= allc[0] - 0.03 else "ほぼ同じ")}です。</p>'
               + (f'<p><b>{v}は荒れる？</b><br>3連単が100倍以上になる万舟は {st["manshu"]:.0%}、配当の真ん中は {st["pay_median"]:,.0f}円です。</p>'
                  if st.get("manshu") is not None else "")
               + f'<p style="margin-bottom:0"><b>予想はいつ出る？</b><br>展示の進入が出たあと（締切の約20分前）に、1着・2着・3着の確率と堅さのランクを公開します。</p></div>')
    body = (f'<h1>{v}の競艇予想</h1><p class="sub">ボートレース{v}の今日のレースの予想（堅さのランクと本命）と、'
            f'コース別の成績などの特徴をまとめています。</p>' + today + _venue_story(jcd, st) + feat + _venue_water(jcd, st) + hub.motor_block(jcd, prog_day) + rc + record + _venue_series(series) + faq
            + '<p class="sub"><a href="/venue/" style="color:var(--ac)">ほかの場を見る</a>・<a href="/record.html" style="color:var(--ac)">全体の的中実績</a></p>' + ad())
    return page(f"{v}の競艇予想・特徴", body, f"ボートレース{v}の今日の予想と、コース別の勝率・決まり手・万舟率などの特徴。", f"/venue/{SLUG[jcd]}.html")


def venue_index():
    st = _venue_stats()
    items = "".join(f'<a href="/venue/{SLUG[j]}.html"><span class="rno" style="width:70px">{VENUES[j]}</span>'
                    + (f'<span class="sub">イン1着 {st[j]["course"][0][0]:.0%}・万舟 {st[j]["manshu"]:.0%}</span>' if j in st and st[j].get("manshu") is not None else "")
                    + '</a>' for j in sorted(SLUG))
    return page("全24場の特徴", f'<h1>全24場の特徴と予想</h1><div class="card list">{items}</div>{ad()}',
                "ボートレース全24場のインの強さ・万舟率と、今日の予想。", "/venue/")



def today_page(date, prog_day, preds, now):
    """今日の注目レース(/today.html): これからのSランク(堅い)と、🔥の艇がいるレース、今日のSランクの答え合わせ"""
    live = live_result.load(date)
    up_s, up_hot, done_s = [], [], []
    for r in prog_day.drop_duplicates(["jcd", "race"]).itertuples():
        j, race = r.jcd, int(r.race)
        x = _rank_of(date, j, race, preds.get(f"{j}-{race:02d}"))
        if not x:
            continue
        (rk, _, word, _), fav, vw = x
        t = dl_dt(date, r.deadline)
        hot = [b for b in vw["boats"] if b["heat"] > 0 and b["p1"] + b["p2"] >= 0.3]
        item = (r.deadline, j, race, rk, fav, vw, hot)
        if t > now:
            if rk == "S":
                up_s.append(item)
            elif hot:
                up_hot.append(item)
        elif rk == "S" and live.get(f"{j}-{race:02d}"):
            res = live[f"{j}-{race:02d}"]
            done_s.append((item, res["combo3t"] in [c for c, _ in vw["top3"][:5]], res["combo3t"]))

    def card(it, extra=""):
        dl, j, race, rk, fav, vw, hot = it
        picks = " ".join(f'<span>{c}</span>' for c, _ in vw["top3"][:5]) if rk in ("S", "A") else ""
        return (f'<a class="nx" href="/{date}/{j}/{race:02d}.html"><span class="rank rank-{rk}">{rk}</span><span class="t">'
                f'<b>{VENUES[j]} {race}R</b><span class="sub">本命{fav["waku"]}号艇（{_pct(fav["p1"])}）{extra}</span>'
                + (f'<span class="big5" style="margin:4px 0 0">{picks}</span>' if picks else "")
                + f'</span><span class="dl">{dl}</span></a>')
    s_html = "".join(card(it) for it in sorted(up_s)[:10]) or '<p class="sub" style="margin:8px 0">これからのSランクはありません</p>'
    h_html = "".join(card(it, ("・調子上昇 " if ENT else "・🔥") + "・".join(f'{b["waku"]}号艇' for b in it[6])) for it in sorted(up_hot)[:10]) \
        or f'<p class="sub" style="margin:8px 0">{"これからの該当レースはありません" if ENT else "これからの🔥はありません"}</p>'
    hit = sum(1 for _, ok, _ in done_s if ok)
    d_html = "".join(f'<div class="cell" style="display:flex;gap:6px;align-items:center"><span style="flex:1;min-width:0"><b>{VENUES[it[1]]} {it[2]}R</b>'
                     f'<span class="sub">結果 {c3}</span></span><b style="font-size:13px;color:{"var(--green)" if ok else "var(--sub)"}">{"的中" if ok else "はずれ"}</b></div>'
                     for it, ok, c3 in sorted(done_s))
    body = (f'<h1>今日の注目レース <span class="sub">{jp(date)}</span></h1>'
            '<p class="sub">これから締切のレースから、堅い（Sランク）レースのおすすめ5点と、普段より調子のいい艇（🔥）がいるレースを集めました。</p>'
            f'<h2>堅いレース（S）</h2><div class="card" style="padding:2px 12px">{s_html}</div>'
            f'<h2>{"調子のいい艇がいるレース" if ENT else "🔥の艇がいるレース"}</h2><div class="card" style="padding:2px 12px">{h_html}</div>'
            + (f'<h2>今日のSランクの答え合わせ <span class="sub">5点で{hit}/{len(done_s)}的中</span></h2><div class="card g2 g3">{d_html}</div>' if done_s else "")
            + '<div class="btnrow"><a href="/record.html">的中実績</a><a href="/">トップへ</a></div>' + ad())
    return page(f"今日の注目レース {jp(date)}", body, f"{jp(date)}の競艇の注目レース。堅いレースのおすすめ5点と、調子のいい艇。", "/today.html")


def grid_page(date, dates, prog_day, preds, now, path, payouts=None):
    tiles = ""
    hot_list = []
    for j in [f"{i:02d}" for i in range(1, 25)]:
        v = VENUES[j]
        g = prog_day[prog_day.jcd == j]
        if g.empty:
            tiles += f'<div class="tile none"><b>{v}</b></div>'
            continue
        infos = g.drop_duplicates("race").sort_values("race")
        dls = [dl_dt(date, x) for x in infos.deadline]
        hot = [r for r in infos.itertuples() if race_status(date, r._asdict(), preds.get(f"{j}-{r.race:02d}"), now) == "hot"]
        hot_list += [(r.deadline, j, r.race) for r in hot]
        ic = ""
        if max(infos.deadline) >= "19:00":
            ic = '<span class="tag" style="background:#3C3489">ナイター</span>'
        elif min(infos.deadline) <= "09:30":
            ic = '<span class="tag" style="background:#1D9E75">モーニング</span>'
        headb = ""
        if hot:
            cls, st = "hot", '<span class="hotb">予想公開中</span>'
            hp = preds.get(f"{j}-{hot[0].race:02d}")
            heads = hp["scene"]["head"] if hp else []
            if heads:
                w = hp["boats"][heads[0]]["waku"]
                headb = f'<span class="headb" style="background:{BC[w - 1]};color:{TC[w - 1]}">{w}</span>'
        elif now >= max(dls):
            cls, st = "done", '<span class="st">開催終了</span>'
        elif now < min(dls) - dt.timedelta(minutes=40):
            cls, st = "", f'<span class="st">1R {infos.deadline.iloc[0]}</span>'
        else:
            nxt = next((r for r, d in zip(infos.itertuples(), dls) if d > now), None)
            cls, st = "", f'<span class="st">{nxt.race}R展示待ち</span>' if nxt else ""
        tiles += (f'<a class="tile {cls}" href="/{date}/{j}/">{headb}<b>{v}</b><span class="d">{infos.day.iloc[0]}日目 {ic}</span>{st}</a>')
    i = dates.index(date)
    prev = f'<a href="/{dates[i - 1]}/">◀ 前日</a>' if i > 0 else '<span class="x">◀ 前日</span>'
    nxt = f'<a href="/{dates[i + 1]}/">翌日 ▶</a>' if i + 1 < len(dates) else '<span class="x">翌日 ▶</span>'
    body = (f'<div class="dnav">{prev}<b>{jp(date)}</b>{nxt}</div>'
            + _next_races_html(date, prog_day, preds, now)
            + _recent_results_html(date, prog_day, preds, now)
            + f'<h2>開催場 <span class="sub">場を選ぶと全レース</span></h2><div class="grid">{tiles}</div>'
            + (f'<details class="help"><summary>本日の高配当（万舟以上）を見る</summary>{_payout_html(date, payouts, preds)}</details>' if payouts else "")
            + '<div class="btnrow"><a href="/today.html">今日の注目</a><a href="/record.html">的中実績</a><a href="/venue/">場の特徴</a></div>'
            + '<h2>読み物 <span class="sub">データで見るボートレース</span></h2><div class="card list">'
            + "".join(f'<a href="/guide/{x["slug"]}.html"><span>{x["title"]}</span></a>' for x in articles.ARTICLES) + '</div>'
            + f'{ad()}{NUDGE_UPDATE}')
    return page(f"{jp(date)} 全24場の展開予想", body, "全24場のスタートスリット・1マーク展開予想を展示後に公開", path)


SHARE_JS = """<script>
async function png(id){const svg=document.getElementById(id).innerHTML;
const img=new Image();img.src=URL.createObjectURL(new Blob([svg],{type:'image/svg+xml'}));await img.decode();
const c=document.createElement('canvas');c.width=1200;c.height=675;c.getContext('2d').drawImage(img,0,0);
return new Promise(r=>c.toBlob(r,'image/png'))}
async function shareX(id){const t=document.getElementById(id+'-t').value;const b=await png(id);
const f=new File([b],id+'.png',{type:'image/png'});
try{await navigator.clipboard.writeText(t)}catch(e){}
if(navigator.canShare&&navigator.canShare({files:[f]})){try{await navigator.share({files:[f],text:t});return}catch(e){if(e.name==='AbortError')return}}
const a=document.createElement('a');a.href=URL.createObjectURL(b);a.download=f.name;a.click()}
async function copyT(id,btn){await navigator.clipboard.writeText(document.getElementById(id+'-t').value);btn.textContent='コピーしました'}
</script>"""


def share_page(days, stats):
    """X投稿用の隠しページ。仕掛け成功したレースの投稿文と画像を、配当が高い順に並べる。
    URLはGitHubのSecret(SHARE_KEY)で決まり、サイトのどこからもリンクしない"""
    items = []
    for date in days:
        pp = DATA / "predictions" / f"{date}.json"
        if not pp.exists():
            continue
        preds = json.loads(pp.read_text())["races"]
        ep = DATA / "entries" / f"{date}.json"
        ents = json.loads(ep.read_text()) if ep.exists() else {}
        live = live_result.load(date)
        for key, pred in preds.items():
            jcd, race = key[:2], int(key[3:])
            result = stats.race_result(jcd, date, race)
            if live.get(key):
                result = {**live[key], **(result or {})}
            k = share.successes(pred, result)
            if k is None:
                continue
            items.append((date, jcd, race, pred, result, ents.get(key), k))
    # 1号艇の逃げは当たって当然に見えるので万舟のときだけ。外からの仕掛け成功を先に出す
    pay = lambda x: x[4].get("payout3t") or 0
    out = sorted((x for x in items if x[6] != 0), key=lambda x: (x[0], pay(x)), reverse=True)
    nige = sorted((x for x in items if x[6] == 0 and pay(x) >= 10000), key=lambda x: (x[0], pay(x)), reverse=True)
    cards = ""
    for n, (date, jcd, race, pred, result, ent, k) in enumerate(out + nige):
        if n in (0, len(out)):
            cards += "<h2>外からの仕掛け成功</h2>" if n < len(out) else "<h2>1号艇の逃げ（万舟のみ）</h2>"
        v, cid = VENUES[jcd], f"c{n}"
        text = share.post_text(v, race, pred, result, ent, k)
        cards += (f'<div class="card"><b>{jp(date)} {v} {race}R</b> '
                  f'<span class="sub">{int(result.get("payout3t") or 0):,}円</span>'
                  f'<div id="{cid}" style="margin:8px 0">{share.card_svg(v, race, jp(date), pred, result, ent, k, CFG["base_url"])}</div>'
                  f'<textarea id="{cid}-t" rows="8" style="width:100%;font-size:14px">{html.escape(text)}</textarea>'
                  f'<div style="display:flex;gap:8px;margin-top:6px">'
                  f'<button onclick="shareX(\'{cid}\')" style="flex:2;padding:12px;font-weight:700;background:#000;color:#fff;border:0;border-radius:8px">画像つきでシェア</button>'
                  f'<button onclick="copyT(\'{cid}\',this)" style="flex:1;padding:12px;border-radius:8px">文をコピー</button></div></div>')
    if not cards:
        cards = '<div class="card lock"><b>まだ仕掛け成功のレースがありません</b><br><span class="sub">結果が出ると自動でここに並びます</span></div>'
    body = (f'<h1>X投稿用</h1><p class="sub">このページは運営者専用です（どこからもリンクしていません）。'
            f'「画像つきでシェア」で画像と文をXアプリに渡します。文が入らないときは貼り付けてください（コピー済み）。</p>'
            f'{cards}{SHARE_JS}')
    return page("X投稿用", body, "", "", noindex=True)


STATIC = {
    "about.html": ("運営者情報", "<h1>運営者情報</h1><div class='card'>{about}</div>"
                   "<h2>このサイトについて</h2><div class='card' style='font-size:14px'>"
                   "<p>ボートレース予想道場は、全24場の全レースについて、1マークでどんな展開になりそうかと、1着・2着・3着の確率をデータから出しているサイトです。</p>"
                   "<p>予想に使うのは、展示の進入・展示タイム・オリジナル展示、モーターの成績、選手のコース別の成績やスタート、風や波、潮などです。"
                   "展示が終わって進入がわかったあと、締切の約20分前に各レースの予想を公開します。</p>"
                   "<p>予想の作り方は<a href='/guide/method' style='color:var(--ac)'>当サイトの予想の作り方と堅さランク</a>で、"
                   "場ごとの傾向は<a href='/venue/' style='color:var(--ac)'>全24場の特徴</a>で説明しています。</p></div>"
                   "<h2>実績の公開</h2><div class='card' style='font-size:14px'><p style='margin:0'>出した予想は当たり外れにかかわらず記録し、"
                   "<a href='/record' style='color:var(--ac)'>的中実績</a>で外れも含めて公開しています。うまくいかなかった点は予想の作り方の見直しに使っています。</p></div>"
                   "<h2>データの出どころ</h2><div class='card' style='font-size:14px'><p style='margin:0'>出走表・競走成績・オッズなどの事実データは、BOATRACE公式の配信データをもとにしています。"
                   "集計や確率の計算は当サイトが独自に行っています。</p></div>"
                   "<h2>当サイトがしていないこと</h2><div class='card' style='font-size:14px'><ul style='margin:0;padding-left:18px'>"
                   "<li>舟券の購入代行や、自動での投票はしていません。</li><li>有料の予想の販売や、会員の勧誘はしていません。</li>"
                   "<li>的中や利益を約束するものではありません。</li></ul></div>"
                   "<h2>舟券を買うときは</h2><div class='card' style='font-size:14px'><p style='margin:0'>舟券の購入は20歳からです。無理のない範囲で楽しんでください。"
                   "のめり込みが心配なときは、お住まいの地域の精神保健福祉センターなどの相談窓口に相談できます。</p></div>"),
    "privacy.html": ("プライバシーポリシー", "<h1>プライバシーポリシー</h1><p class='sub'>最終更新：2026年12月29日</p>"
                     "<h2>広告について</h2><div class='card' style='font-size:14px'>"
                     "<p>当サイトでは、第三者配信の広告サービス（Google アドセンス）を利用しています。Google などの広告配信事業者は、"
                     "ユーザーの興味に応じた広告を表示するために、当サイトや他のサイトへの過去のアクセス情報にもとづいて Cookie を使用することがあります。</p>"
                     "<p>Google が広告 Cookie を使用することにより、Google やそのパートナーは、当サイトや他のサイトへのアクセス情報にもとづいて広告を表示できます。"
                     "パーソナライズ広告は、<a href='https://adssettings.google.com/' style='color:var(--ac)' rel='noopener'>Google の広告設定</a>で無効にできます。"
                     "詳しくは<a href='https://policies.google.com/technologies/ads?hl=ja' style='color:var(--ac)' rel='noopener'>Google の広告に関するポリシー</a>をご覧ください。</p>"
                     "<p style='margin:0'>Cookie により、氏名・住所・メールアドレスなど個人を特定する情報を当サイトが取得することはありません。ブラウザの設定で Cookie を無効にすることもできます。</p></div>"
                     "<h2>アクセス解析について</h2><div class='card' style='font-size:14px'><p style='margin:0'>サイトの改善のため、アクセス解析ツールを利用する場合があります。"
                     "データは匿名で集められ、個人を特定するものではありません。</p></div>"
                     "<h2>お問い合わせでいただいた情報</h2><div class='card' style='font-size:14px'><p style='margin:0'>お問い合わせでいただいたメールアドレスなどは、返信のためだけに使います。"
                     "法令にもとづく場合を除き、本人の同意なく第三者に渡すことはありません。</p></div>"
                     "<h2>このポリシーの変更</h2><div class='card' style='font-size:14px'><p style='margin:0'>内容は必要に応じて見直し、このページで新しい内容をお知らせします。</p></div>"),
    "disclaimer.html": ("免責事項", "<h1>免責事項</h1><div class='card' style='font-size:14px'><p>当サイトの予想は過去データから見た展開の傾向であり、着順や払戻を保証するものではありません。"
                        "当サイトの情報を利用した結果について、当サイトは責任を負いません。舟券の購入はご自身の判断でお願いします。</p>"
                        "<p>掲載する情報はできるだけ正確になるよう努めていますが、誤りや更新の遅れがある場合があります。出走表・オッズ・払戻などは、必ずBOATRACE公式の発表をご確認ください。</p>"
                        "<p>舟券の購入は20歳になってから。</p>"
                        "<p style='margin:0'>出走表・成績などの事実データはBOATRACE公式の配信データをもとにしています。節間の得点率は一般的な配点で計算した目安です。</p></div>"),
    "contact.html": ("お問い合わせ", "<h1>お問い合わせ</h1><div class='card' style='font-size:14px'><p>{contact}</p>"
                     "<p>予想やデータの誤りのご指摘、サイトへのご意見を歓迎しています。返信までに数日かかることがあります。</p>"
                     "<p style='margin:0'>個別のレースの予想のご相談や、舟券の購入のご依頼にはお応えしていません。</p></div>"),
}


def main():
    new_build_time()
    now = now_jst()
    today = f"{now:%Y%m%d}"
    lo = (now - dt.timedelta(days=DAYS_BACK)).strftime("%Y%m%d")
    progs = []
    for y in {lo[:4], today[:4], f"{now + dt.timedelta(days=1):%Y}"}:
        p = DATA / "programs" / f"{y}.parquet"
        if p.exists():
            progs.append(pd.read_parquet(p))
    prog = pd.concat(progs) if progs else pd.DataFrame(columns=["date"])
    hi = (now + dt.timedelta(days=1)).strftime("%Y%m%d")
    prog = prog[(prog.date >= lo) & (prog.date <= hi)]
    prog = apply_deadlines(prog)   # 当日に締切が変わった場(遅延など)
    dates = sorted(prog.date.unique())
    stats = Stats(load_results(period_start(lo) if dates else today))
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir()
    if ENT:
        _tk = today if today in dates else (dates[-1] if dates else None)
        if _tk:
            _tp = DATA / "predictions" / f"{_tk}.json"
            _TICKER[0] = _ticker_html(_tk, prog[prog.date == _tk], json.loads(_tp.read_text())["races"] if _tp.exists() else {})
    urls = ["/"]
    pick_hi, pick_lo = [], []
    for date in dates:
        pd_path = DATA / "predictions" / f"{date}.json"
        preds = json.loads(pd_path.read_text())["races"] if pd_path.exists() else {}
        bp = DATA / "bets" / f"{date}.json"
        bets = json.loads(bp.read_text()) if bp.exists() else {}
        live = live_result.load(date)   # 成績ファイルが出るまでのつなぎ(レース結果ページから取り込んだ結果)
        day = prog[prog.date == date]
        season = stats.season(date)
        payouts = _with_live_payouts(stats.big_payouts(date), date)
        for jcd, g in day.groupby("jcd"):
            infos = [dict(jcd=jcd, race=int(r), rtype=x.rtype.iloc[0], deadline=x.deadline.iloc[0], title=x.title.iloc[0],
                          day=int(x.day.iloc[0])) for r, x in g.groupby("race")]
            series, n_series = stats.series(jcd, date, infos[0]["day"])
            races = {i["race"] for i in infos}
            d = OUT / date / jcd
            d.mkdir(parents=True, exist_ok=True)
            for info in infos:
                x = g[g.race == info["race"]].sort_values("waku")
                boats = x.to_dict("records")
                pred = preds.get(f"{jcd}-{info['race']:02d}")
                base = f'{info["race"]:02d}'
                result = stats.race_result(jcd, date, info["race"])
                if live.get(f"{jcd}-{base}"):   # 成績ファイルが出るまでのつなぎ。2連単の配当はこちらにしかない
                    result = {**live[f"{jcd}-{base}"], **{k: x for k, x in (result or {}).items() if not (isinstance(x, float) and x != x)}}   # 成績ファイル側が空欄(NaN)なら速報の値を残す
                ready = result is not None
                (d / f"{base}.html").write_text(predict_page(date, info, pred, races, ready, boats, series, n_series))
                (d / f"{base}-entry.html").write_text(entry_page(date, info, boats, season, series, n_series, pred, races, ready))
                (d / f"{base}-slit.html").write_text(redirect_page(f"/{date}/{jcd}/{base}-turn.html"))   # スリットは展開タブに入れた
                (d / f"{base}-turn.html").write_text(turn_page(date, info, pred, races, ready))
                (d / f"{base}-odds.html").write_text(odds_page(date, info, pred, races, ready))
                (d / f"{base}-result.html").write_text(result_page(date, info, pred, races, result, boats))
                (d / f"{base}-bet.html").write_text(bet_page(date, info, pred, races, result, bets.get(f"{jcd}-{base}")))
                urls += [f"/{date}/{jcd}/{base}{s}.html" for s in ("", "-entry", "-turn", "-result")]
                ent = pick_entry(date, jcd, info, pred, now)
                if ent:
                    (pick_hi if ent[0] == "hi" else pick_lo).append(ent[1])
            (d / "index.html").write_text(venue_page(date, jcd, infos, preds, now))
            try:   # 節間順位表(とオリジナル展示)
                st0 = (dt.datetime.strptime(date, "%Y%m%d") - dt.timedelta(days=max(infos[0]["day"], 1) - 1)).strftime("%Y%m%d")
                pm = prog[(prog.jcd == jcd) & (prog.date >= st0) & (prog.date <= date)]
                people = {r.toban: (str(r.name).replace("\u3000", ""), r.grade) for r in pm.drop_duplicates("toban").itertuples()}
                (d / "standings.html").write_text(standings_page(date, jcd, infos[0], series, n_series, people))
            except Exception as e:
                print(f"節間順位表を作れませんでした({date} {jcd}): {e!r}")
            urls.append(f"/{date}/{jcd}/")
        (OUT / date).mkdir(exist_ok=True)
        (OUT / date / "index.html").write_text(grid_page(date, dates, day, preds, now, f"/{date}/", payouts))
        urls.append(f"/{date}/")
    top = today if today in dates else (dates[-1] if dates else None)
    if top:
        tp = DATA / "predictions" / f"{top}.json"
        preds = json.loads(tp.read_text())["races"] if tp.exists() else {}
        (OUT / "index.html").write_text(grid_page(top, dates, prog[prog.date == top], preds, now, "/",
                                                    _with_live_payouts(stats.big_payouts(top), top)))
    else:
        (OUT / "index.html").write_text(page("準備中", "<h1>準備中です</h1>", "", "/"))
    (OUT / "venue").mkdir(exist_ok=True)
    vday = prog[prog.date == top] if top else prog.iloc[0:0]
    vpreds = json.loads((DATA / "predictions" / f"{top}.json").read_text())["races"] if top and (DATA / "predictions" / f"{top}.json").exists() else {}
    try:   # 節のまとめ(終わった節)。場のページにも載せるので先に作る
        ser_urls, ser_by_v = _hub_cached("series", top or today, lambda o: hub.series_pages(o, page, chip, top or today, _venue_stats()))
        urls += ser_urls
    except Exception as e:
        print(f"節のまとめを作れませんでした: {e!r}")
        ser_by_v = {}
    for j in SLUG:
        (OUT / "venue" / f"{SLUG[j]}.html").write_text(venue_home(j, top or today, vday, vpreds, now, stats.recent(j, top or today), ser_by_v.get(j)))
        urls.append(f"/venue/{SLUG[j]}.html")
    (OUT / "venue" / "index.html").write_text(venue_index())
    (OUT / "guide").mkdir(exist_ok=True)   # 読み物(ずっと残る解説記事)
    (OUT / "guide" / "index.html").write_text(page("読み物", articles.index_body(), "ボートレース予想に役立つ知識を、実際のレースデータで解説。", "/guide/"))
    urls.append("/guide/")
    for a in articles.ARTICLES:
        (OUT / "guide" / f'{a["slug"]}.html').write_text(page(a["title"], articles.article_body(a, rank_record()) + ad(), a["desc"], f'/guide/{a["slug"]}.html'))
        urls.append(f'/guide/{a["slug"]}.html')
    rec_html = record_page()
    latest = sorted((x for v in ser_by_v.values() for x in v), key=lambda x: x[1][:5], reverse=True)[:6]
    if latest:   # 的中実績のページに、終わった節のまとめの新しいものを載せる
        rec_html = rec_html.replace("</main>", _venue_series(latest, "新しい節のまとめ") + "</main>", 1)
    (OUT / "record.html").write_text(rec_html)
    for name, fn in (("racer", lambda o: hub.racer_pages(o, page, chip, top or today, vday)), ("tool", lambda o: hub.tool_page(o, page, top or today))):
        try:   # 選手のページ・条件で集計する道具(1日1回作って使い回す)
            urls += _hub_cached(name, top or today, fn)
        except Exception as e:
            print(f"{name} のページで失敗: {e!r}")
    (OUT / "today.html").write_text(today_page(top or today, vday, vpreds, now))
    urls += ["/venue/", "/record.html", "/today.html"]
    (OUT / "bets-data.json").write_text(json.dumps([x for x in bets_records() if x["d"] >= DISPLAY_SINCE], ensure_ascii=False, separators=(",", ":")))
    quick_upcoming()
    (OUT / "nige-data.json").write_text(json.dumps(nige_records(), ensure_ascii=False, separators=(",", ":")))
    # 自分用(試験用買い目)のページは予想組織図にまとめた。サイトマップには入れない
    (OUT / "ops.html").write_text(org_home())
    (OUT / "org").mkdir(exist_ok=True)
    (OUT / "org" / "kessai.html").write_text(kessai_room())
    (OUT / "org" / "kessai-c.html").write_text(kessai_c_room())
    (OUT / "org" / "kessai-b.html").write_text(kessai_b_room())
    (OUT / "org" / "intern.html").write_text(intern_room())
    (OUT / "org" / "monitor.html").write_text(monitor_room())
    (OUT / "img").mkdir(exist_ok=True)
    for f in ("monitor.jpg", "monitor_face.jpg"):
        if (ROOT / "assets" / f).exists():
            shutil.copy(ROOT / "assets" / f, OUT / "img" / f)
    for x in ORG_INFO:
        (OUT / "org" / f'{x["id"]}.html').write_text(info_room(x, pick_hi, pick_lo))
    (OUT / "org" / "n").mkdir(exist_ok=True)
    nodes = _tree_nodes()
    for nd in nodes:
        (OUT / "org" / "n" / f"{nd}.html").write_text(node_room(nd, nodes))
    (OUT / "org" / "archive.html").write_text(archive_room())
    for old, to in (("bets.html", "/ops.html"), ("nige.html", "/org/nige.html"), ("pick.html", "/org/nige.html")):
        (OUT / old).write_text(redirect_page(to))   # 前のURLをブックマークしていても迷わないように
    (OUT / "ops").mkdir(exist_ok=True)
    for pk, logic_html in (("pick2", _pick2_logic_card()), ("pick2tan", _pick2tan_logic_card()), ("pickin", _escape_logic_card()),
                            ("pickbin", _pickbin_logic_card()), ("pick6a", _pick6a_logic_card()),
                            ("pick21", _pick21_logic_card()), ("pick21t", _pick21t_logic_card()),
                            ("pickbinx", _pickbinx_logic_card()), ("pickbinc", _pickbinc_logic_card()),
                            ("pickbint", _pickbint_logic_card()), ("pickura", _pickura_logic_card()),
                            ("pickgen", _pickgen_logic_card()), ("pickfav", _pickfav_logic_card()), ("pickoutfav", _pickoutfav_logic_card()), ("sankabin", _sanka_logic_card("sankabin")), ("sankagap", _sanka_logic_card("sankagap"))):
        (OUT / "ops" / f"{pk}.html").write_text(ops_detail_page(pk, logic_html))
    key = os.environ.get("SHARE_KEY")
    if key:   # 投稿用の隠しページ(今日と前日の仕掛け成功)。サイトマップには入れない
        (OUT / key).mkdir()
        (OUT / key / "index.html").write_text(share_page([today, f"{now - dt.timedelta(days=1):%Y%m%d}"], stats))
    for name, (title, body) in STATIC.items():
        (OUT / name).write_text(page(title, body.format(about=CFG.get("about", ""), contact=CFG.get("contact", "")), title, "/" + name))
        urls.append("/" + name)
    (OUT / "404.html").write_text(page("ページが見つかりません",
        '<h1>ページが見つかりません</h1><div class="card"><p>レースのページは、その日のうちだけ公開しています。'
        '終わったレースの結果や今日の予想は、こちらからどうぞ。</p></div>'
        '<div class="btnrow"><a href="/">今日のレース</a><a href="/today.html">今日の注目</a></div>'
        '<div class="btnrow"><a href="/venue/">場ごとの特徴</a><a href="/record.html">的中実績</a></div>', "", "/404.html", noindex=True))
    # サイトマップには、ずっと残るページだけを入れる(日付のページは翌日には消えるため)
    urls = [u for u in urls if not u[1:2].isdigit()]
    (OUT / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                                     + "".join(f"<url><loc>{CFG['base_url']}{clean_url(u)}</loc></url>" for u in urls) + "</urlset>")
    for name in CFG.get("gsc_files", []):   # Search Console の所有権の確認ファイル(消さない)
        (OUT / name).write_text(f"google-site-verification: {name}")
    (OUT / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {CFG['base_url']}/sitemap.xml\n")
    write_stamp()
    if CFG.get("ads_txt"):
        (OUT / "ads.txt").write_text(CFG["ads_txt"] + "\n")
    print(f"{len(urls)}ページ生成")
    _cache_save()


if __name__ == "__main__":
    main()
