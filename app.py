import datetime as dt
import itertools
import os
from collections import defaultdict
from math import prod

import pandas as pd
import plotly.express as px
import requests
import streamlit as st

st.set_page_config(page_title="⚡ ODD-HUNTER - AI 決策中心", layout="wide")

# 初始化購物車
if "cart" not in st.session_state:
    st.session_state.cart = {}

# ---------------------------- 常數設定 ----------------------------
TEAMS = {
    "Arsenal": "阿仙奴", "Leeds United": "列斯聯", "Chelsea": "車路士",
    "Bournemouth": "般尼茅夫", "Manchester United": "曼聯", "Tottenham Hotspur": "熱刺",
    "Liverpool": "利物浦", "Manchester City": "曼城", "Aston Villa": "阿士東維拉",
    "Newcastle United": "紐卡素", "West Ham United": "韋斯咸", "Fulham": "富咸",
    "Hull City": "侯城", "Ipswich Town": "葉士域治", "Brighton": "白禮頓",
    "Crystal Palace": "水晶宮", "Brentford": "賓福特", "Everton": "愛華頓",
    "Coventry City": "高雲地利", "Detroit Pistons": "底特律活塞",
    "Boston Celtics": "波士頓塞爾特人", "Real Madrid": "皇家馬德里", "Barcelona": "巴塞隆拿",
    "Atletico Madrid": "馬德里體育會", "Los Angeles Lakers": "洛杉磯湖人",
    "Golden State Warriors": "金州勇士", "Miami Heat": "邁阿密熱火",
    "Brooklyn Nets": "布魯克林網", "Phoenix Suns": "菲尼克斯太陽",
    "Los Angeles Dodgers": "洛杉磯道奇", "New York Yankees": "紐約洋基",
    "Atlanta Braves": "亞特蘭大勇士", "Houston Astros": "休士頓太空人",
    "Uni-President 7-Eleven Lions": "統一7-ELEVEn獅", "CTBC Brothers": "中信兄弟",
    "Rakuten Monkeys": "樂天桃猿", "Fubon Guardians": "富邦悍將",
    "Wei Chuan Dragons": "味全龍", "TSG Hawks": "台鋼雄鷹",
}

LEAGUES = {
    "⚽ 足球": {
        "英超 EPL": "soccer_epl", "西甲": "soccer_spain_la_liga",
        "意甲": "soccer_italy_serie_a", "德甲": "soccer_germany_bundesliga",
        "歐冠": "soccer_uefa_champs_league",
    },
    "🏀 籃球": {"NBA": "basketball_nba", "歐洲聯賽": "basketball_euroleague"},
    "⚾ 棒球": {"MLB": "baseball_mlb", "🇹🇼 中華職棒 CPBL": "custom_cpbl"},
    "🏒 冰球": {"NHL": "icehockey_nhl"},
    "🏈 美式足球": {"NFL": "americanfootball_nfl"},
}

MARKETS = ["不讓分", "讓分盤", "大小分"]
MODES = [
    "🎟️ 純 N 串 1",
    "🛡️ 2 串 1 容錯",
    "🎯 單場獨立",
    "🔱 Trixie (3場4注)",
    "🗻 富士組合 (3場7注 Patent)",
    "🗽 洋基組合 (4場11注 Yankee)",
    "🍀 Lucky 15 (4場15注)",
    "⚡ 4 串 6 (4場6組2串1)",
]
CURRENCIES = {
    "新台幣 (TWD)": "NT$",
    "澳門幣 (MOP)": "MOP$",
    "港幣 (HKD)": "HK$",
    "美金 (USD)": "US$",
}
COLS = [
    "id", "match_id", "match", "time", "type", "pick",
    "odds", "prob", "ev", "home", "away", "label", "hs", "aws",
    "commence_dt",
]
TZ = dt.timezone(dt.timedelta(hours=8))
LOG_PATH = "data/picks.csv"


# ---------------------------- 工具函式 ----------------------------
def cn(name: str) -> str:
    return f"{TEAMS.get(name, '')} {name}".strip()


def sn(name: str) -> str:
    return TEAMS.get(name, name)


def fair(prices: list[float]) -> list[float]:
    inv = [1 / p for p in prices]
    total = sum(inv)
    return [x / total for x in inv]


def format_countdown(commence_dt: dt.datetime, now_utc: dt.datetime) -> str:
    """計算並格式化距離開賽的剩餘時間"""
    diff = int((commence_dt - now_utc).total_seconds())
    if diff <= 0:
        return "已開賽"
    days, rem = divmod(diff, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, _ = divmod(rem, 60)
    if days > 0:
        return f"剩 {days} 天 {hours} 小時"
    if hours > 0:
        return f"剩 {hours} 小時 {minutes} 分"
    return f"🔥 剩 {minutes} 分（即將開賽）"


def build_tickets(items: list[dict], mode: str) -> tuple[list[tuple], str | None]:
    """統一處理複式組合拆單邏輯，回傳 (注單列表, 錯誤訊息)"""
    n = len(items)
    if n == 0:
        return [], "請在左側勾選適當場數！"

    if mode == "🎟️ 純 N 串 1":
        return [tuple(items)], None
    if mode == "🛡️ 2 串 1 容錯":
        if n < 2:
            return [], "⚠️ 2 串 1 容錯至少需要勾選 **2 場**賽事。"
        return list(itertools.combinations(items, 2)), None
    if mode == "🎯 單場獨立":
        return [(i,) for i in items], None

    # 3 場專屬組合
    if mode == "🔱 Trixie (3場4注)":
        if n != 3:
            return [], "⚠️ Trixie **專用 3 場賽事**！請調整勾選數量至 3 場。"
        return [c for r in (2, 3) for c in itertools.combinations(items, r)], None
    if mode == "🗻 富士組合 (3場7注 Patent)":
        if n != 3:
            return [], "⚠️ 富士組合 (Patent) **專用 3 場賽事**！請調整勾選數量至 3 場。"
        return [c for r in (1, 2, 3) for c in itertools.combinations(items, r)], None

    # 4 場專屬組合
    if mode == "🗽 洋基組合 (4場11注 Yankee)":
        if n != 4:
            return [], "⚠️ 洋基組合 (Yankee) **專用 4 場賽事**！請調整勾選數量至 4 場。"
        return [c for r in (2, 3, 4) for c in itertools.combinations(items, r)], None
    if mode == "🍀 Lucky 15 (4場15注)":
        if n != 4:
            return [], "⚠️ Lucky 15 **專用 4 場賽事**！請調整勾選數量至 4 場。"
        return [c for r in (1, 2, 3, 4) for c in itertools.combinations(items, r)], None
    if mode == "⚡ 4 串 6 (4場6組2串1)":
        if n != 4:
            return [], "⚠️ 4 串 6 **專用 4 場賽事**！請調整勾選數量至 4 場。"
        return list(itertools.combinations(items, 2)), None

    return [], "未知的下注模式"


def simulate_4pick_outcomes(items: list[dict], budget: float, curr_symbol: str) -> pd.DataFrame:
    """枚舉 4 場賽事命中 1/2/3/4 場的所有可能，計算 4串6、Yankee 與 Lucky 15 的派彩區間與保本狀態"""
    modes_cfg = [
        ("4 串 6 (6注)", "⚡ 4 串 6 (4場6組2串1)"),
        ("Yankee (11注)", "🗽 洋基組合 (4場11注 Yankee)"),
        ("Lucky 15 (15注)", "🍀 Lucky 15 (4場15注)"),
    ]
    rows = []
    for k in (1, 2, 3, 4):
        hit_combos = list(itertools.combinations(range(4), k))
        row = {"命中場數": f"中 {k} 場" if k < 4 else "全中 4 場"}
        for col_name, mode_name in modes_cfg:
            tickets, _ = build_tickets(items, mode_name)
            unit = budget / len(tickets)
            payouts = []
            for hits in hit_combos:
                hit_set = set(hits)
                total_p = sum(
                    unit * prod(items[idx]["odds"] for idx in tk_idx)
                    for tk_idx in (
                        [i for i, x in enumerate(items) if x in tk]
                        for tk in tickets
                    )
                    if all(idx in hit_set for idx in tk_idx)
                )
                payouts.append(total_p)

            lo, hi = min(payouts), max(payouts)
            if hi == 0:
                status = "❌ 0"
            elif lo >= budget:
                status = "🟢 必保本"
            elif hi >= budget:
                status = "🟡 有機會保本"
            else:
                status = "🔴 虧損"

            if abs(hi - lo) < 0.01:
                row[col_name] = f"{curr_symbol} {hi:,.2f} ({status})"
            else:
                row[col_name] = f"{curr_symbol} {lo:,.2f} ～ {hi:,.2f} ({status})"
        rows.append(row)
    return pd.DataFrame(rows)


def clear_cart():
    """清空購物車並同步重設所有 checkbox 狀態"""
    for k in list(st.session_state.cart.keys()):
        st.session_state.pop(f"chk_{k}", None)
    st.session_state.cart.clear()


def toggle_cart_item(item_id: str, record: dict):
    """Checkbox 狀態變更 callback：同一場賽事僅允許勾選單一玩法（自動替換舊選項）"""
    chk_key = f"chk_{item_id}"
    if st.session_state.get(chk_key, False):
        target_match = record["match_id"]
        for existing_id, existing_rec in list(st.session_state.cart.items()):
            if existing_id != item_id and existing_rec.get("match_id") == target_match:
                st.session_state.cart.pop(existing_id, None)
                st.session_state[f"chk_{existing_id}"] = False
                st.toast(
                    f"已將同場賽事選項替換為「{record['label']}」",
                    icon="🔄",
                )
        st.session_state.cart[item_id] = record
    else:
        st.session_state.cart.pop(item_id, None)


# ---------------------------- 資料載入 ----------------------------
def load_cpbl_mock() -> tuple[pd.DataFrame, str | None]:
    now_utc = dt.datetime.now(dt.timezone.utc)
    t1_dt = now_utc + dt.timedelta(hours=2, minutes=30)
    t2_dt = now_utc + dt.timedelta(minutes=45)
    t1_str = t1_dt.astimezone(TZ).strftime("%m-%d %H:%M")
    t2_str = t2_dt.astimezone(TZ).strftime("%m-%d %H:%M")

    rows = [
        ("cpbl1|不讓分|中信兄弟 勝 (主)", "cpbl1", "中信兄弟 (主) vs 統一7-ELEVEn獅 (客)", t1_str, "不讓分", "中信兄弟 勝 (主)", 1.75, 0.54, 0.05, "中信兄弟", "統一7-ELEVEn獅", "中信兄弟 獨贏", "中信兄弟", "統一7-ELEVEn獅", t1_dt),
        ("cpbl1|不讓分|統一7-ELEVEn獅 勝 (客)", "cpbl1", "中信兄弟 (主) vs 統一7-ELEVEn獅 (客)", t1_str, "不讓分", "統一7-ELEVEn獅 勝 (客)", 1.95, 0.46, -0.10, "中信兄弟", "統一7-ELEVEn獅", "統一獅 獨贏", "中信兄弟", "統一7-ELEVEn獅", t1_dt),
        ("cpbl1|讓分盤|中信兄弟 讓分 (-1.5)", "cpbl1", "中信兄弟 (主) vs 統一7-ELEVEn獅 (客)", t1_str, "讓分盤", "中信兄弟 讓分 (-1.5)", 2.15, 0.43, -0.07, "中信兄弟", "統一7-ELEVEn獅", "中信兄弟 讓 -1.5", "中信兄弟", "統一7-ELEVEn獅", t1_dt),
        ("cpbl1|讓分盤|統一7-ELEVEn獅 受讓 (+1.5)", "cpbl1", "中信兄弟 (主) vs 統一7-ELEVEn獅 (客)", t1_str, "讓分盤", "統一7-ELEVEn獅 受讓 (+1.5)", 1.65, 0.57, 0.04, "中信兄弟", "統一7-ELEVEn獅", "統一獅 受讓 +1.5", "中信兄弟", "統一7-ELEVEn獅", t1_dt),
        ("cpbl2|不讓分|樂天桃猿 勝 (主)", "cpbl2", "樂天桃猿 (主) vs 味全龍 (客)", t2_str, "不讓分", "樂天桃猿 勝 (主)", 1.80, 0.52, 0.04, "樂天桃猿", "味全龍", "樂天桃猿 獨贏", "樂天桃猿", "味全龍", t2_dt),
        ("cpbl2|不讓分|味全龍 勝 (客)", "cpbl2", "樂天桃猿 (主) vs 味全龍 (客)", t2_str, "不讓分", "味全龍 勝 (客)", 1.90, 0.48, -0.08, "樂天桃猿", "味全龍", "味全龍 獨贏", "樂天桃猿", "味全龍", t2_dt),
        ("cpbl2|大小分|大分 8.5", "cpbl2", "樂天桃猿 (主) vs 味全龍 (客)", t2_str, "大小分", "大分 8.5", 1.75, 0.54, 0.05, "樂天桃猿", "味全龍", "大分 8.5", "樂天桃猿", "味全龍", t2_dt),
        ("cpbl2|大小分|小分 8.5", "cpbl2", "樂天桃猿 (主) vs 味全龍 (客)", t2_str, "大小分", "小分 8.5", 1.95, 0.46, -0.10, "樂天桃猿", "味全龍", "小分 8.5", "樂天桃猿", "味全龍", t2_dt),
    ]
    return pd.DataFrame(rows, columns=COLS), None


@st.cache_data(ttl=120, show_spinner=False)
def load_odds(api_key: str, sport: str) -> tuple[pd.DataFrame | None, str | None]:
    if sport == "custom_cpbl":
        return load_cpbl_mock()
    if not api_key:
        return None, "未設定 ODDS_API_KEY，請檢查 Streamlit secrets 設定。"

    try:
        r = requests.get(
            f"https://api.the-odds-api.com/v4/sports/{sport}/odds/",
            params={"apiKey": api_key, "regions": "eu", "markets": "h2h,spreads,totals", "oddsFormat": "decimal"},
            timeout=10,
        )
        r.raise_for_status()
        data = r.json()
    except requests.RequestException as e:
        code = getattr(e.response, "status_code", None)
        if code in (404, 422):
            return None, "此聯賽目前不在 API 提供範圍，或尚未開季。"
        return None, f"連線失敗：{type(e).__name__}"

    if not data:
        return None, "目前暫無開盤數據"

    now_utc = dt.datetime.now(dt.timezone.utc)
    rows = []
    for m in data:
        commence_dt = dt.datetime.fromisoformat(m["commence_time"].replace("Z", "+00:00"))
        # 只保留尚未開賽（當下可下注）的賽事
        if commence_dt <= now_utc:
            continue

        home, away, mid = m["home_team"], m["away_team"], m["id"]
        home_cn, away_cn = cn(home), cn(away)
        home_sn, away_sn = sn(home), sn(away)
        title = f"{home_cn} (主) vs {away_cn} (客)"
        t = commence_dt.astimezone(TZ).strftime("%m-%d %H:%M")

        agg = defaultdict(lambda: [[], 0.0])
        for bk in m.get("bookmakers", []):
            for mk in bk.get("markets", []):
                outs = mk.get("outcomes", [])
                if not outs or any(o["price"] <= 1 for o in outs):
                    continue
                for o, p in zip(outs, fair([o["price"] for o in outs])):
                    bucket = agg[(mk["key"], o["name"], o.get("point"))]
                    bucket[0].append(p)
                    bucket[1] = max(bucket[1], o["price"])

        res = {k: (sum(v[0]) / len(v[0]), v[1]) for k, v in agg.items()}
        draw = res.get(("h2h", "Draw", None), (0.0, 0.0))[0]

        def add_row(typ: str, pick: str, odds: float, p: float, label: str):
            rows.append((
                f"{mid}|{typ}|{pick}", mid, title, t, typ, pick,
                round(odds, 2), round(p, 4), round(p * odds - 1, 3),
                home_cn, away_cn, label, home_sn, away_sn,
                commence_dt,
            ))

        for (mk, name, pt), (p, o) in res.items():
            if mk == "h2h":
                if name == "Draw":
                    add_row("不讓分", "全場和局", o, p, "和局")
                else:
                    add_row("不讓分", f"{cn(name)} 勝 ({'主' if name == home else '客'})", o, p, f"{sn(name)} 獨贏")
                    if draw and (p + draw) > 0:
                        add_row("雙重機會", f"🛡️ {cn(name)} 勝或和", 0.95 / (p + draw), p + draw, f"{sn(name)} 不敗")
            elif mk == "spreads" and pt is not None:
                pt_val = pt or 0
                add_row("讓分盤", f"{cn(name)} 讓分 ({pt_val:+g})", o, p, f"{sn(name)} {'受讓' if pt_val > 0 else '讓'} {pt_val:+g}")
            elif mk == "totals" and pt is not None:
                side = "大" if name == "Over" else "小"
                add_row("大小分", f"{side}分 {pt}", o, p, f"{side}分 {pt}")

    if not rows:
        return None, "目前暫無尚未開賽的可下注賽事"

    return pd.DataFrame(rows, columns=COLS), None


def load_log() -> pd.DataFrame:
    cols = ["match_id", "sport", "commence", "first_seen", "home", "away", "market", "team", "point", "odds", "prob", "ev", "result"]
    if not os.path.exists(LOG_PATH):
        return pd.DataFrame(columns=cols)
    return pd.read_csv(LOG_PATH, dtype={"result": str}).fillna({"result": ""})


# ---------------------------- UI 元件 ----------------------------
def track_panel():
    log = load_log()
    done = log[log.result.isin(["贏", "輸"])]
    n = len(done)
    wins = (done.result == "贏").sum()
    roi = ((done.odds - 1).where(done.result == "贏", -1)).mean() if n else None

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("已記錄推薦", len(log))
    c2.metric("已結算", n)
    c3.metric("命中率", f"{wins / n:.0%}" if n else "—")
    c4.metric("平注報酬率", f"{roi:+.1%}" if n else "—")

    caption = "資料由 GitHub Actions 每日自動收集與結算，推薦於開賽前記錄、不事後修改。"
    if n < 30:
        caption += " ⚠️ 樣本數低於 30，數字參考價值有限。"
    st.caption(caption)

    st.download_button(
        "⬇️ 下載完整紀錄 (CSV)",
        log.to_csv(index=False).encode("utf-8-sig"),
        "picks.csv",
        use_container_width=True,
    )
    if not log.empty:
        st.dataframe(log.iloc[::-1].head(30), use_container_width=True, hide_index=True)


def pick_card(df: pd.DataFrame, league: str):
    c = df[(df.type == "不讓分") & (df.odds >= 1.3) & ~df.pick.str.contains("和局")]
    if c.empty:
        return
    r = c.loc[c.prob.idxmax()]
    st.markdown(f"""
<div style="background:#0f172a;border:1px solid #1e3a34;border-radius:18px;padding:18px;margin-bottom:12px">
  <div style="display:flex;justify-content:space-between;align-items:center">
    <b style="color:#fbbf24;font-size:18px">👑 今日 AI 首選</b>
    <span style="background:#064e3b;color:#34d399;padding:4px 10px;border-radius:99px;font-size:12px">● 即時開盤</span>
  </div>
  <div style="margin:12px 0 8px">
    <span style="background:#422006;color:#fbbf24;padding:3px 10px;border-radius:99px;font-size:12px">⭐ 每日一推</span>
    <span style="background:#052e2b;color:#34d399;padding:3px 10px;border-radius:99px;font-size:12px">{r.type}</span>
  </div>
  <div style="color:#94a3b8;font-size:13px">{league} · {r.time}</div>
  <div style="display:flex;justify-content:space-between;align-items:center;margin:10px 0;color:#f1f5f9;font-size:17px;font-weight:700">
    <div style="flex:1"><small style="color:#94a3b8;font-weight:400">客場</small><br>{r.away}</div>
    <div style="color:#64748b;padding:0 8px">VS</div>
    <div style="flex:1;text-align:right"><small style="color:#94a3b8;font-weight:400">主場</small><br>{r.home}</div>
  </div>
  <hr style="border-color:#1e293b">
  <div style="color:#94a3b8;font-size:13px">AI 推薦(獨贏)</div>
  <div style="color:#34d399;font-size:18px;font-weight:700;margin:4px 0 12px">{r.pick}</div>
  <div style="display:flex;gap:24px">
    <div><small style="color:#94a3b8">賠率</small><br><b style="color:#f1f5f9;font-size:22px">{r.odds}</b></div>
    <div style="flex:1"><small style="color:#94a3b8">共識機率</small><br>
      <b style="color:#f1f5f9;font-size:22px">{r.prob:.0%}</b>
      <div style="background:#1e293b;border-radius:99px;height:6px;margin-top:6px">
        <div style="width:{r.prob * 100:.0f}%;height:6px;border-radius:99px;background:linear-gradient(90deg,#34d399,#38bdf8)"></div>
      </div></div>
  </div>
</div>""", unsafe_allow_html=True)


def betslip(items: list[dict], mode: str, budget: float, curr_symbol: str):
    c1, c2 = st.columns([3, 1])
    with c1:
        st.write(f"已選擇 **{len(items)}** 項賽事")
    with c2:
        st.button("🗑️ 清空注單", key="clear_cart_btn", on_click=clear_cart)

    tickets, err = build_tickets(items, mode)
    if err:
        return st.warning(err)

    unit = budget / len(tickets)
    st.markdown(f"**{mode}**：共 **{len(tickets)} 注** ｜ 每注 {curr_symbol} {unit:,.2f} (總預算 {curr_symbol} {budget:,.2f})")

    ticket_rows = []
    for n, tk in enumerate(tickets, 1):
        o = prod(i["odds"] for i in tk)
        p = prod(i["prob"] for i in tk)
        ticket_rows.append({
            "編號": f"#{n}",
            "組合": " + ".join(i["label"] for i in tk),
            "賠率": round(o, 2),
            "過關率": f"{p:.1%}",
            "命中派彩": f"{curr_symbol} {unit * o:,.2f}",
        })
    st.dataframe(pd.DataFrame(ticket_rows), use_container_width=True, hide_index=True)

    # 4串6 vs Yankee vs Lucky 15 命中場數模擬表格
    if len(items) == 4 and any(k in mode for k in ("Yankee", "4 串 6", "Lucky 15")):
        st.markdown("---")
        st.subheader("📊 4串6 vs Yankee vs Lucky 15 派彩與保本模擬表")
        st.caption(f"總預算 **{curr_symbol} {budget:,.2f}** 平均分配至各注。區間顯示「最差組合（命中最低賠率） ～ 最佳組合（命中最高賠率）」：")

        sim_df = simulate_4pick_outcomes(items, budget, curr_symbol)
        st.dataframe(sim_df, use_container_width=True, hide_index=True)

        st.markdown("""
- **🟢 必保本**：就算命中賠率最低的那幾場，派彩依然 >= 總預算。
- **🟡 有機會保本**：視命中的場次賠率而定，高賠過關可保本獲利。
- **🔴 虧損**：該命中場數下，所有組合派彩皆低於總預算。
        """)


@st.fragment(run_every="60s")
def board(df: pd.DataFrame, mode: str, budget: float, curr_symbol: str):
    now_utc = dt.datetime.now(dt.timezone.utc)

    # 1. 自動清理購物車內已開賽的過期注單
    expired_items = []
    for item_id, record in list(st.session_state.cart.items()):
        cdt = record.get("commence_dt")
        if cdt is not None and cdt <= now_utc:
            expired_items.append(record.get("label") or record.get("pick", item_id))
            st.session_state.cart.pop(item_id, None)
            st.session_state.pop(f"chk_{item_id}", None)

    if expired_items:
        msg = f"已自動移除 {len(expired_items)} 筆已開賽的過期注單：{'、'.join(expired_items)}"
        st.warning(f"⏰ {msg}")
        st.toast(msg, icon="⏰")

    # 2. 過濾尚未開賽的賽事
    active_df = df[df["commence_dt"] > now_utc]

    # 取得購物車中已勾選的 match_id 集合，方便標示狀態
    selected_matches = {rec["match_id"] for rec in st.session_state.cart.values()}

    left, right = st.columns([7, 5])

    with left:
        if active_df.empty:
            st.warning("目前無尚未開賽的可下注選項")
        for match_id, g in active_df.groupby("match_id", sort=False):
            f = g.iloc[0]
            countdown = format_countdown(f.commence_dt, now_utc)
            badge = " ｜ ✅ 已選" if match_id in selected_matches else ""
            with st.expander(f"🏆 {f.match} ｜ ⏰ {f.time} ｜ ⏳ {countdown}{badge}", expanded=True):
                for typ, tg in g.groupby("type", sort=False):
                    st.markdown(f"**【{typ}】**")
                    for r in tg.to_dict("records"):
                        item_id = r["id"]
                        st.checkbox(
                            f"{r['pick']} | 賠率 {r['odds']} (機率 {r['prob']:.0%})",
                            value=item_id in st.session_state.cart,
                            key=f"chk_{item_id}",
                            on_change=toggle_cart_item,
                            args=(item_id, r),
                        )

    with right:
        st.subheader("🧾 複式組合自選投注單")
        cart_items = list(st.session_state.cart.values())
        if cart_items:
            betslip(cart_items, mode, budget, curr_symbol)
        else:
            st.info("👈 請在左側勾選賽事，即可進行 Trixie、富士組合、Yankee、Lucky 15 與 4 串 6 的試算！")


def custom_odds_input_panel(curr_symbol: str):
    st.subheader("✍️ 實體賠率手動輸入與試算")
    st.caption("輸入開盤賠率，快速進行過關率與預期收益試算：")

    col1, col2 = st.columns(2)
    with col1:
        match_name = st.text_input("賽事名稱", "中信兄弟 vs 統一獅")
        pick_name = st.text_input("選擇項目", "中信兄弟 獨贏")
    with col2:
        tslc_odds = st.number_input("實體賠率", min_value=1.01, value=1.75, step=0.05)
        custom_budget = st.number_input("投注金額", min_value=10, value=1000, step=100)

    est_prob = 1 / tslc_odds
    est_payout = custom_budget * tslc_odds

    st.success(f"""
📌 **【{match_name}】 ➔ {pick_name}**
- **實體賠率**：`{tslc_odds:.2f}` ｜ **估計隱含勝率**：`{est_prob:.1%}`
- **投注金額**：`{curr_symbol} {custom_budget:,.2f}`
- 💰 **命中預計派彩**：`{curr_symbol} {est_payout:,.2f}`
    """)


def analytics_panel(df: pd.DataFrame):
    st.subheader("🧮 盤口統計分析：EV 與共識機率分佈")

    if df.empty:
        st.info("目前無可分析的賽事數據。")
        return

    # 1. 頂部關鍵指標
    ev_pos = df[df["ev"] > 0]
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("總盤口數", len(df))
    c2.metric("正 EV 選項數", len(ev_pos))
    c3.metric("最高 EV", f"{df['ev'].max():+.3f}")
    c4.metric("平均共識機率", f"{df['prob'].mean():.1%}")

    st.markdown("---")

    # 2. 圖表一與二：EV 排行與各玩法平均機率
    col_left, col_right = st.columns(2)
    with col_left:
        st.markdown("#### 📈 期望值 (EV) 最高前 15 名")
        top_ev = df.sort_values("ev", ascending=False).head(15).copy()
        top_ev["項目"] = top_ev["label"] + " (" + top_ev["type"] + ")"
        st.bar_chart(top_ev.set_index("項目")["ev"], color="#34d399")

    with col_right:
        st.markdown("#### 🎯 各玩法平均共識機率 (%)")
        prob_by_type = (df.groupby("type")["prob"].mean() * 100).round(1)
        st.bar_chart(prob_by_type, color="#38bdf8")

    # 3. 圖表三：Plotly Express 互動式散佈圖
    st.markdown("#### 🔍 共識機率 vs EV 散佈分佈（滑鼠懸停查看詳情）")
    st.caption("往右上角分佈的點代表同時具備較高的共識機率與較佳的期望值 (EV)。")

    scatter_df = df.copy()
    scatter_df["機率 (%)"] = (scatter_df["prob"] * 100).round(1)

    fig = px.scatter(
        scatter_df,
        x="機率 (%)",
        y="ev",
        color="type",
        size="odds",
        size_max=20,
        hover_name="match",
        custom_data=["time", "type", "label", "odds", "prob", "ev"],
        labels={"type": "玩法", "ev": "期望值 (EV)", "機率 (%)": "共識機率 (%)"},
        template="plotly_dark",
    )

    fig.update_traces(
        hovertemplate=(
            "<b>%{hovertext}</b><br>"
            "⏰ 開賽：%{customdata[0]}<br>"
            "🎯 玩法：%{customdata[1]}｜%{customdata[2]}<br>"
            "💰 賠率：<b>%{customdata[3]:.2f}</b><br>"
            "📊 共識機率：<b>%{customdata[4]:.1%}</b><br>"
            "📈 EV：<b>%{customdata[5]:+.3f}</b>"
            "<extra></extra>"
        )
    )

    fig.add_hline(
        y=0,
        line_dash="dash",
        line_color="#94a3b8",
        annotation_text="EV = 0（基準線）",
        annotation_position="bottom right",
    )
    fig.update_layout(height=480, legend_title_text="玩法")
    st.plotly_chart(fig, use_container_width=True)

    # 4. 正 EV 精選明細表
    if not ev_pos.empty:
        st.markdown("#### 💎 正 EV (EV > 0) 選項清單")
        show_cols = ["match", "time", "type", "label", "odds", "prob", "ev"]
        ev_table = ev_pos.sort_values("ev", ascending=False)[show_cols].copy()
        ev_table.columns = ["賽事", "開賽時間", "玩法", "選項", "賠率", "共識機率", "EV"]
        ev_table["共識機率"] = ev_table["共識機率"].map(lambda x: f"{x:.1%}")
        ev_table["EV"] = ev_table["EV"].map(lambda x: f"{x:+.3f}")
        st.dataframe(ev_table, use_container_width=True, hide_index=True)
    else:
        st.info("目前尚未發現正 EV (EV > 0) 的選項。")


# ---------------------------- 主程式 ----------------------------
if not st.session_state.get("ok"):
    _, c, _ = st.columns([1, 2, 1])
    with c:
        st.title("🔒 登入")
        with st.form("login_form"):
            pwd = st.text_input("密碼", type="password")
            submitted = st.form_submit_button("登入", use_container_width=True)
            if submitted:
                app_pwd = st.secrets.get("APP_PASSWORD")
                if app_pwd and pwd == app_pwd:
                    st.session_state.ok = True
                    st.rerun()
                st.error("密碼錯誤或尚未設定 APP_PASSWORD")
    st.stop()

sb = st.sidebar
if sb.button("🔒 登出", use_container_width=True):
    st.session_state.ok = False
    st.rerun()

curr_name = sb.selectbox("💱 選擇顯示幣值", list(CURRENCIES.keys()), index=0)
curr_symbol = CURRENCIES[curr_name]

cat = sb.selectbox("體育項目", LEAGUES)
league = sb.selectbox("聯賽", LEAGUES[cat])
mode = sb.radio("下注模式", MODES)
min_p = sb.slider("機率門檻 (%)", 40, 90, 50, 5) / 100
opts = MARKETS + (["雙重機會"] if "足球" in cat else [])
shown = sb.multiselect("顯示玩法(空=全部)", opts) or opts
budget = sb.number_input(f"總資金 ({curr_symbol})", 10, value=1000, step=100)

if sb.button("🔄 刷新數據", use_container_width=True):
    load_odds.clear()
    st.rerun()

st.title("⚡ ODD-HUNTER - AI 決策中心")
st.caption(f"📡 整合即時參考盤口 ｜ 當前貨幣單位：**{curr_name} ({curr_symbol})**")

with st.spinner("抓取數據中..."):
    df_all, err = load_odds(st.secrets.get("ODDS_API_KEY", ""), LEAGUES[cat][league])
if err:
    st.error(err)
    st.stop()

pick_card(df_all, league)
t1, t3, t2, t4, t5 = st.tabs(["📋 盤口與注單", "🤖 AI 推薦", "✍️ 手動賠率試算", "📊 公開戰績", "🧮 統計分析"])

with t1:
    board(df_all[(df_all.prob >= min_p) & df_all.type.isin(shown)], mode, budget, curr_symbol)

with t3:
    st.caption("AI 推薦：每場取共識機率達 70% 以上的選項")
    high_prob = df_all[df_all.prob >= 0.7]
    if high_prob.empty:
        st.info("目前無共識機率達 70% 以上的賽事選項。")
    for _, g in high_prob.groupby("match_id", sort=False):
        st.markdown(f"#### 🏆 {g.iloc[0].match} ⏰ {g.iloc[0].time}")
        for r in g.itertuples():
            st.success(f"**{r.pick}** ｜ 賠率 `{r.odds}` ｜ 機率 `{r.prob:.1%}` ｜ EV `{r.ev:+.3f}`")

with t2:
    custom_odds_input_panel(curr_symbol)

with t4:
    track_panel()

with t5:
    analytics_panel(df_all[(df_all.prob >= min_p) & df_all.type.isin(shown)])
