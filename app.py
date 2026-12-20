import datetime as dt
import itertools
import os
from collections import defaultdict
from math import prod

import pandas as pd
import requests
import streamlit as st

st.set_page_config(page_title="⚡ ODD-HUNTER ｜ 複式組合 AI 體育決策中心", layout="wide")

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
    "🗻 富士組合 (3場7注 Patent)",
    "🗽 洋基組合 (4場11注 Yankee)",
    "⚡ 4 串 6 (4場6組2串1)",
]
CURRENCIES = {
    "新台幣 (TWD)": "NT$",
    "澳門幣 (MOP)": "MOP$",
    "港幣 (HKD)": "HK$",
    "美金 (USD)": "US$",
}
COLS = ["id", "match_id", "match", "time", "type", "pick", "odds", "prob", "ev", "home", "away", "label", "hs", "aws"]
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
    if mode ==
