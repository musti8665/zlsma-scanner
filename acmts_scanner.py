#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Gate.io Futures TestNet — Adaptive Engine v6.8.0
==================================================
+ SCORE_ST (41 symbols × 3 TF)
+ P3_SAFE8 (dynamic top-50 × 2 TF: 30m + 4h)
+ All exit/cool-down/SL-arm fixes
+ 429 backoff + Telegram rate limit + SL-check cache (NEW)
"""

import os, sys, json, time, requests, html
import numpy as np
import pandas as pd
from datetime import datetime, timezone
from gate_api import ApiClient, Configuration, FuturesApi
from gate_api.models import (FuturesOrder, FuturesPriceTriggeredOrder,
                              FuturesInitialOrder, FuturesPriceTrigger)

# ============================================================
# API & TELEGRAM — از محیط
# ============================================================
API_KEY    = os.environ.get("GATE_API_KEY", "")
API_SECRET = os.environ.get("GATE_API_SECRET", "")
GATE_HOST  = os.environ.get("GATE_HOST", "https://api-testnet.gateapi.io/api/v4")
TG_TOKEN   = os.environ.get("TG_TOKEN", "")
TG_CHAT_ID = os.environ.get("TG_CHAT_ID", "")

def tg_esc(s): return html.escape(str(s), quote=False)

# ============================================================
# TELEGRAM RATE LIMIT + DEDUP
# ============================================================
_tg_state = {"last_send": 0, "blocked_until": 0, "dedup": {}}
TG_MIN_INTERVAL = 1.5
TG_DEDUP_WINDOW = 300

def send_telegram(text, dedup_key=None):
    if not TG_TOKEN or not TG_CHAT_ID: return
    now = time.time()

    if now < _tg_state["blocked_until"]:
        return

    if dedup_key:
        last = _tg_state["dedup"].get(dedup_key, 0)
        if now - last < TG_DEDUP_WINDOW:
            print(f"  [TG] dedup suppressed: {dedup_key}")
            return
        _tg_state["dedup"][dedup_key] = now
        if len(_tg_state["dedup"]) > 200:
            cutoff = now - TG_DEDUP_WINDOW
            _tg_state["dedup"] = {k: v for k, v in _tg_state["dedup"].items() if v > cutoff}

    since_last = now - _tg_state["last_send"]
    if since_last < TG_MIN_INTERVAL:
        time.sleep(TG_MIN_INTERVAL - since_last)

    try:
        r = requests.post(
            f"https://api.telegram.org/bot{TG_TOKEN}/sendMessage",
            json={"chat_id": TG_CHAT_ID, "text": text, "parse_mode": "HTML",
                  "disable_web_page_preview": True},
            timeout=10)
        _tg_state["last_send"] = time.time()
        if r.status_code == 429:
            try: ra = int(r.json().get("parameters", {}).get("retry_after", 30))
            except: ra = 30
            _tg_state["blocked_until"] = time.time() + min(ra, 300)
            print(f"  [TG] 429 — blocked {min(ra, 300)}s")
            return
    except Exception as e:
        print(f"  [TG] {e}")

if "testnet" not in GATE_HOST.lower():
    print("❌ SAFETY: not testnet"); sys.exit(99)

print("🧪 GATE TESTNET — Engine v6.8.0 + SCORE_ST + P3_SAFE8")

# ============================================================
# RISK & GENERAL
# ============================================================
RISK_PCT             = 0.02
ATR_MULT_SL_BASE     = 2.5
ATR_MULT_TP_BASE     = 7.5
MAX_CONTRACTS        = 90_000
LEVERAGE             = 10
MAX_MARGIN_PCT       = 0.18
MAX_TOTAL_MARGIN_PCT = 0.40
MAX_PER_SYMBOL_PCT   = 0.18
COOLDOWN_HOURS       = 4
USE_CLOSED_BARS_ONLY = True
MIN_BARS             = 120
DAILY_LOSS_PCT       = 0.05
CANDLE_CACHE_TTL     = 600       # ← افزایش یافته
ORDER_RETRIES        = 3
V17_SUPPRESS_SHORT_IN_BTC_BULL = True
RSI_BLOCK_STRATS     = {"FILTER", "PORTFOLIO"}
RSI_LONG_BLOCK       = 82
RSI_SHORT_BLOCK      = 18
TREND_ENTRY_EMA_FILTER = True
SL_TP_EXPIRATION_SECS = 2592000  # 30 روز

STATE_FILE          = "state.json"
COOLDOWN_FILE       = "cooldown.json"
STRATEGY_STATS_FILE = "strategy_stats.json"
POSITION_META_FILE  = "position_meta.json"

MAX_HOLDING_HOURS     = {"15m": 24, "30m": 48, "1h": 60, "4h": 144, "1d": 336}
MAX_HOLDING_HOURS_BY_GROUP = {"P3_SAFE8": {"30m": 36, "4h": 600}}
V17_MAX_HOLDING_HOURS = 720
TF_SECONDS            = {"5m": 300, "15m": 900, "30m": 1800, "1h": 3600,
                          "4h": 14400, "1d": 86400}
COOLDOWN_HOURS_BY_GROUP = {"P3_SAFE8": {"30m": 3, "4h": 40}}

STRATEGY_GROUPS = ["ORIGINAL", "VESPA", "FILTER", "PORTFOLIO", "V17",
                   "SCORE_ST", "P3_SAFE8"]
TREND_GROUPS    = {"ORIGINAL", "VESPA", "V17", "SCORE_ST", "P3_SAFE8"}
MEAN_GROUPS     = {"FILTER", "PORTFOLIO"}

def get_cooldown_hours(group, tf):
    if group in COOLDOWN_HOURS_BY_GROUP:
        return COOLDOWN_HOURS_BY_GROUP[group].get(tf, COOLDOWN_HOURS)
    return COOLDOWN_HOURS

def get_max_holding_hours(group, tf):
    if group in MAX_HOLDING_HOURS_BY_GROUP:
        return MAX_HOLDING_HOURS_BY_GROUP[group].get(tf, MAX_HOLDING_HOURS.get(tf, 72))
    if group == "V17":
        return V17_MAX_HOLDING_HOURS
    return MAX_HOLDING_HOURS.get(tf, 72)

# ============================================================
# SCORE CONSTANTS
# ============================================================
HIGHER_TF_MAP = {"5m": "15m", "15m": "1h", "30m": "1h",
                 "1h": "4h",  "4h": "1d",  "1d": None}

SCORE_ST_PROFILE = {
    "H1":     {"ema_fast": 5, "ema_slow": 20, "thr": 0.002},
    "Vol":    {"period": 10, "ratio": 2.0},
    "ADX":    {"period": 6, "tiers": (30, 25, 20)},
    "RSI":    {"period": 9, "zone_low": 48, "zone_high": 68},
    "MACD":   {"fast": 8, "slow": 17, "signal": 9},
    "BTC":    {"ema_fast": 5, "ema_slow": 15},
    "Candle": {"body_ratio": 0.8},
    "weights": {"H1": 30, "Vol": 20, "ADX": 15, "RSI": 15,
                "MACD": 10, "BTC": 5, "Candle": 5},
}

SCORE_ST_TF_CONFIGS = {
    "30m": {"min_score": 80, "sl_mult": 2.0, "tp_mult": 4.5, "weight": 0.10, "mode": "PROD"},
    "1h":  {"min_score": 60, "sl_mult": 2.5, "tp_mult": 5.5, "weight": 0.05, "mode": "EXPLORE"},
    "4h":  {"min_score": 70, "sl_mult": 3.0, "tp_mult": 6.5, "weight": 0.10, "mode": "PROD"},
}

SCORE_ST_SYMBOLS = [
    "INIT/USDT","HOME/USDT","USAR/USDT","ICNT/USDT","AIOT/USDT",
    "SOXS/USDT","CRWV/USDT","ICP/USDT","FARTCOIN/USDT","ETHFI/USDT",
    "SOXL/USDT","IREN/USDT","AVAX/USDT","LTC/USDT","CRCL/USDT",
    "NG/USDT","ZEC/USDT","APT/USDT","CAP/USDT","ZHIPU/USDT",
    "ETC/USDT","AVGO/USDT","EWY/USDT","MSTR/USDT","DELL/USDT",
    "SKYAI/USDT","BTW/USDT","BCH/USDT","SHIB/USDT","MRVL/USDT",
    "PUMP/USDT","PEPE/USDT","ONDO/USDT","FIL/USDT","CBRS/USDT",
    "SNDK/USDT","SUI/USDT","XLM/USDT","OPENAI/USDT","BE/USDT",
    "DRAM/USDT",
]

SCORE_ST_CONFIGS = []
for _sym in SCORE_ST_SYMBOLS:
    for _tf, _cfg in SCORE_ST_TF_CONFIGS.items():
        SCORE_ST_CONFIGS.append({
            "symbol": _sym, "timeframe": _tf,
            "entry_strategy": "SCORE_ST",
            "entry_params": {
                "st_period": 14, "st_mult": 3.0,
                "min_score": _cfg["min_score"],
                "weight":    _cfg["weight"],
                "mode":      _cfg["mode"],
            },
            "exit_strategy": "NONE", "exit_params": {},
            "atr_mult_sl": _cfg["sl_mult"],
            "atr_mult_tp": _cfg["tp_mult"],
        })

# ============================================================
# P3_SAFE8
# ============================================================
P3_PROFILE = {
    "H1":     {"ema_fast": 3, "ema_slow": 15, "thr": 0.002},
    "Vol":    {"period": 7, "ratio": 2.0},
    "ADX":    {"period": 6, "tiers": (30, 25, 20)},
    "RSI":    {"period": 9, "zone_low": 48, "zone_high": 68},
    "MACD":   {"fast": 12, "slow": 17, "signal": 9},
    "BTC":    {"ema_fast": 5, "ema_slow": 15},
    "Candle": {"body_ratio": 0.8},
    "weights": {"H1": 30, "Vol": 20, "ADX": 15, "RSI": 15,
                "MACD": 10, "BTC": 5, "Candle": 5},
}

P3_TF_CONFIGS = {
    "30m": {"min_score": 95, "sl_mult": 2.0, "tp_mult": 4.5, "weight": 0.10, "mode": "PROD"},
    "4h":  {"min_score": 80, "sl_mult": 4.5, "tp_mult": 6.5, "weight": 0.10, "mode": "PROD"},
}

P3_MAX_SYMBOLS    = 50
P3_MIN_VOLUME_24H = 1000
_p3_symbols_cache = {"ts": 0, "symbols": []}

def get_p3_symbols():
    now = time.time()
    if now - _p3_symbols_cache["ts"] < 86400 and _p3_symbols_cache["symbols"]:
        return _p3_symbols_cache["symbols"]
    try:
        r = requests.get(f"{GATE_HOST}/futures/usdt/tickers", timeout=15)
        if r.status_code != 200:
            return _p3_symbols_cache["symbols"] or []
        data = r.json()
        pairs_all, pairs_filtered = [], []
        for d in data:
            c = d.get("contract", "")
            if c.endswith("_USDT"):
                try:
                    vol = float(d.get("volume_24h_settle") or d.get("volume_24h_quote") or 0)
                    sym = c.replace("_USDT", "/USDT")
                    pairs_all.append((sym, vol))
                    if vol > P3_MIN_VOLUME_24H:
                        pairs_filtered.append((sym, vol))
                except: pass
        pairs_all.sort(key=lambda x: x[1], reverse=True)
        pairs_filtered.sort(key=lambda x: x[1], reverse=True)
        if len(pairs_filtered) >= 10:
            symbols = [p[0] for p in pairs_filtered[:P3_MAX_SYMBOLS]]
        else:
            symbols = [p[0] for p in pairs_all[:P3_MAX_SYMBOLS]]
        _p3_symbols_cache = {"ts": now, "symbols": symbols}
        print(f"  📋 P3 watchlist: {len(symbols)} symbols")
        return symbols
    except Exception as e:
        print(f"  ⚠️ P3 symbols: {e}")
        return _p3_symbols_cache["symbols"] or []

def build_p3_configs():
    configs = []
    for sym in get_p3_symbols():
        for tf, cfg in P3_TF_CONFIGS.items():
            configs.append({
                "symbol": sym, "timeframe": tf,
                "entry_strategy": "P3_SAFE8",
                "entry_params": {
                    "st_period": 20, "st_mult": 3.0,
                    "min_score": cfg["min_score"],
                    "weight":    cfg["weight"],
                    "mode":      cfg["mode"],
                },
                "exit_strategy": "NONE", "exit_params": {},
                "atr_mult_sl": cfg["sl_mult"],
                "atr_mult_tp": cfg["tp_mult"],
            })
    return configs

# ============================================================
# EXIT PROFILES
# ============================================================
EXIT_TREND = {
    "conf_exit_full": 75, "conf_exit_partial": 60,
    "protect_R": {"15m": 0.65, "30m": 0.75, "1h": 0.85, "4h": 1.0, "1d": 1.15},
    "be_R": 1.0, "be_buf_R": 0.10,
    "k0": 2.35, "k_min": 1.0, "k_max": 3.4, "giveback_decay": 0.50,
    "tight_after_mfe": 1.65, "tight_k": 1.25,
    "giveback_force_base": 1.35,
    "scales": [
        {"tag": "s1", "R": 1.10, "portion": 0.30},
        {"tag": "s2", "R": 1.80, "portion": 0.28},
        {"tag": "s3", "R": 2.90, "portion": 0.22},
    ],
    "stag_age_h": {"15m": 3, "30m": 5, "1h": 7, "4h": 18, "1d": 40},
    "age_soft_h": {"15m": 12, "30m": 20, "1h": 30, "4h": 70, "1d": 180},
    "min_R_soft": 0.30, "vel_bars": 6, "stag_delta_R": 0.10,
}

EXIT_MEAN = {
    "conf_exit_full": 65, "conf_exit_partial": 50,
    "protect_R": {"15m": 0.55, "30m": 0.6, "1h": 0.7, "4h": 0.85, "1d": 1.0},
    "be_R": 0.85, "be_buf_R": 0.08,
    "k0": 1.9, "k_min": 0.85, "k_max": 2.8, "giveback_decay": 0.65,
    "tight_after_mfe": 1.2, "tight_k": 1.05,
    "giveback_force_base": 0.90,
    "scales": [
        {"tag": "s1", "R": 0.95, "portion": 0.35},
        {"tag": "s2", "R": 1.55, "portion": 0.30},
        {"tag": "s3", "R": 2.40, "portion": 0.20},
    ],
    "stag_age_h": {"15m": 2, "30m": 4, "1h": 5, "4h": 12, "1d": 28},
    "age_soft_h": {"15m": 8, "30m": 14, "1h": 22, "4h": 48, "1d": 120},
    "min_R_soft": 0.25, "vel_bars": 5, "stag_delta_R": 0.08,
}

GB_TF_SCALE = {"15m": 0.85, "30m": 0.90, "1h": 0.95, "4h": 1.05, "1d": 1.10}

# ============================================================
# STRATEGY CONFIGS
# ============================================================
ORIGINAL_CONFIGS = [
    {"symbol": "ADA/USDT", "timeframe": "1h", "entry_strategy": "Supertrend",
     "entry_params": {"period": 14, "mult": 4.0}, "entry_filter_type": "VWMA", "entry_filter_period": 100,
     "exit_strategy": "Volume", "exit_params": {"vol_mult": 1.5, "ma_period": 30}},
    {"symbol": "OP/USDT", "timeframe": "1h", "entry_strategy": "Supertrend",
     "entry_params": {"period": 14, "mult": 5.0}, "entry_filter_type": "TSI", "entry_filter_period": 25,
     "exit_strategy": "QQE", "exit_params": {"rsi_period": 14, "smooth": 7, "factor": 5.0},
     "exit_filter_type": "HMA", "exit_filter_period": 20},
    {"symbol": "COMP/USDT", "timeframe": "1h", "entry_strategy": "Supertrend",
     "entry_params": {"period": 14, "mult": 3.0}, "entry_filter_type": "VWMA", "entry_filter_period": 100,
     "exit_strategy": "Supertrend", "exit_params": {"period": 14, "mult": 4.0}},
    {"symbol": "BCH/USDT", "timeframe": "1h", "entry_strategy": "QQE",
     "entry_params": {"rsi_period": 14, "smooth": 7, "factor": 5.0}, "entry_filter_type": "VWMA", "entry_filter_period": 14,
     "exit_strategy": "Supertrend", "exit_params": {"period": 14, "mult": 3.0},
     "exit_filter_type": "TSI", "exit_filter_period": 25},
    {"symbol": "LINK/USDT", "timeframe": "1h", "entry_strategy": "DEMA_CROSS",
     "entry_params": {"fast": 8, "slow": 21}, "exit_strategy": "TMA_CROSS", "exit_params": {"fast": 6, "slow": 19}},
    {"symbol": "SOL/USDT", "timeframe": "1h", "entry_strategy": "Supertrend",
     "entry_params": {"period": 14, "mult": 3.0}, "entry_filter_type": "VWMA", "entry_filter_period": 50,
     "exit_strategy": "Supertrend", "exit_params": {"period": 20, "mult": 5.0}},
    {"symbol": "DOGE/USDT", "timeframe": "1h", "entry_strategy": "TMA_CROSS",
     "entry_params": {"fast": 2, "slow": 5}, "entry_filter_type": "VWMA", "entry_filter_period": 7,
     "exit_strategy": "TMA_CROSS", "exit_params": {"fast": 8, "slow": 21}},
    {"symbol": "AVAX/USDT", "timeframe": "1h", "entry_strategy": "Supertrend",
     "entry_params": {"period": 14, "mult": 3.0}, "entry_filter_type": "TSI", "entry_filter_period": 25,
     "exit_strategy": "Supertrend", "exit_params": {"period": 20, "mult": 5.0}},
    {"symbol": "NEAR/USDT", "timeframe": "30m", "entry_strategy": "Supertrend",
     "entry_params": {"period": 14, "mult": 4.0}, "entry_filter_type": "VWMA", "entry_filter_period": 100,
     "exit_strategy": "Supertrend", "exit_params": {"period": 14, "mult": 3.0}},
]

VESPA_CONFIGS = [
    {"symbol": s, "timeframe": "4h", "entry_strategy": "VESPA", "entry_params": p,
     "exit_strategy": "VESPA", "exit_params": p}
    for s, p in [
        ("FET/USDT",  {"vlen": 16, "vsm": 8, "fast": 13, "slow": 36, "thr": 0.028}),
        ("INJ/USDT",  {"vlen": 16, "vsm": 8, "fast": 20, "slow": 50, "thr": 0.028}),
        ("AVAX/USDT", {"vlen": 30, "vsm": 12, "fast": 13, "slow": 36, "thr": 0.028}),
        ("ADA/USDT",  {"vlen": 16, "vsm": 8, "fast": 20, "slow": 50, "thr": 0.028}),
        ("BCH/USDT",  {"vlen": 20, "vsm": 12, "fast": 18, "slow": 45, "thr": 0.028}),
        ("ETH/USDT",  {"vlen": 40, "vsm": 12, "fast": 13, "slow": 36, "thr": 0.028}),
    ]
]

def _filt(sym, ftype, **kw):
    ep = {"filter_type": ftype, **kw}
    return {"symbol": sym, "timeframe": "4h", "entry_strategy": "FILTER", "entry_params": ep,
            "exit_strategy": "FILTER", "exit_params": dict(ep)}

FILTER_CONFIGS = [
    _filt("BCH/USDT", "ATR_ST", atr_period=10, st_mult=2.0, atr_filter=1.0, sens="NS"),
    _filt("COMP/USDT", "ATR_RSI", atr_period=10, rsi_period=7, rsi_ob=75, rsi_os=25, atr_mult=1.0, sens="NS"),
    _filt("RUNE/USDT", "ATR_ST", atr_period=10, st_mult=2.0, atr_filter=1.3, sens="VVVS"),
    _filt("AAVE/USDT", "ATR_ST", atr_period=10, st_mult=3.0, atr_filter=1.0, sens="VVS"),
    _filt("UNI/USDT", "ATR_RSI", atr_period=14, rsi_period=7, rsi_ob=65, rsi_os=35, atr_mult=1.0, sens="NS"),
    _filt("IMX/USDT", "ATR_RSI", atr_period=10, rsi_period=14, rsi_ob=75, rsi_os=25, atr_mult=1.0, sens="NS"),
    _filt("SNX/USDT", "ATR_RSI", atr_period=10, rsi_period=7, rsi_ob=65, rsi_os=35, atr_mult=1.0, sens="NS"),
    _filt("DOGE/USDT", "ATR_ST", atr_period=14, st_mult=3.0, atr_filter=0.7, sens="VS"),
    _filt("AVAX/USDT", "ATR_ST", atr_period=14, st_mult=2.5, atr_filter=1.0, sens="VS"),
    _filt("MAGIC/USDT", "ATR_RSI", atr_period=10, rsi_period=7, rsi_ob=75, rsi_os=25, atr_mult=1.0, sens="NS"),
    _filt("APT/USDT", "ATR_ADX", atr_period=10, adx_period=20, adx_thresh=30, atr_mult=1.0, sens="VVVVS"),
    _filt("NEO/USDT", "ATR_ADX", atr_period=10, adx_period=14, adx_thresh=30, atr_mult=1.0, sens="VVS"),
    _filt("ETH/USDT", "ATR_ST", atr_period=10, st_mult=3.0, atr_filter=0.7, sens="VVVVS"),
    _filt("SOL/USDT", "ATR_ADX", atr_period=10, adx_period=14, adx_thresh=20, atr_mult=1.0, sens="VVS"),
    _filt("ENS/USDT", "ATR_ST", atr_period=14, st_mult=2.0, atr_filter=1.0, sens="VVS"),
    _filt("OP/USDT", "ATR_ST", atr_period=14, st_mult=2.5, atr_filter=0.7, sens="VVVVS"),
    _filt("LINK/USDT", "ATR_ST", atr_period=10, st_mult=2.0, atr_filter=1.0, sens="S"),
    _filt("FIL/USDT", "ATR_ADX", atr_period=10, adx_period=20, adx_thresh=30, atr_mult=1.0, sens="S"),
]

PORTFOLIO_CONFIGS = [
    {"symbol": "HBAR/USDT", "timeframe": "4h", "entry_strategy": "PORTFOLIO",
     "entry_params": {"side": "BOTH", "entry_filters": ("qqe", "macd", "kijun"),
         "filter_params": {"qqe": {"qqe_rsi": 7, "qqe_sf": 1, "qqe_th": 50},
                           "macd": {"macd_fast": 2, "macd_sig": 2, "macd_slow": 8},
                           "kijun": {"kijun_p": 50}}},
     "exit_strategy": "NONE", "exit_params": {}, "atr_mult_sl": 2.5, "atr_mult_tp": 5.0},
    {"symbol": "FLOKI/USDT", "timeframe": "4h", "entry_strategy": "PORTFOLIO",
     "entry_params": {"side": "BOTH", "entry_filters": ("cov", "hma", "kijun"),
         "filter_params": {"cov": {"cov_n": 20}, "hma": {"hma_fast": 20, "hma_slow": 50}, "kijun": {"kijun_p": 50}}},
     "exit_strategy": "NONE", "exit_params": {}, "atr_mult_sl": 2.5, "atr_mult_tp": 5.0},
    {"symbol": "SEI/USDT", "timeframe": "4h", "entry_strategy": "PORTFOLIO",
     "entry_params": {"side": "BOTH", "entry_filters": ("cov", "hma", "kijun"),
         "filter_params": {"cov": {"cov_n": 20}, "hma": {"hma_fast": 20, "hma_slow": 50}, "kijun": {"kijun_p": 50}}},
     "exit_strategy": "NONE", "exit_params": {}, "atr_mult_sl": 2.5, "atr_mult_tp": 5.0},
    {"symbol": "MINA/USDT", "timeframe": "4h", "entry_strategy": "PORTFOLIO",
     "entry_params": {"side": "BOTH", "entry_filters": ("cov", "hma", "kijun"),
         "filter_params": {"cov": {"cov_n": 20}, "hma": {"hma_fast": 20, "hma_slow": 50}, "kijun": {"kijun_p": 50}}},
     "exit_strategy": "NONE", "exit_params": {}, "atr_mult_sl": 2.5, "atr_mult_tp": 5.0},
    {"symbol": "ETH/USDT", "timeframe": "4h", "entry_strategy": "PORTFOLIO",
     "entry_params": {"side": "BOTH", "entry_filters": ("qqe", "hma", "kijun"),
         "filter_params": {"qqe": {"qqe_rsi": 7, "qqe_sf": 1, "qqe_th": 50},
                           "hma": {"hma_fast": 20, "hma_slow": 50}, "kijun": {"kijun_p": 50}}},
     "exit_strategy": "NONE", "exit_params": {}, "atr_mult_sl": 2.5, "atr_mult_tp": 5.0},
]

def _v17(sym, sub, sub_p, w):
    return {"symbol": sym, "timeframe": "1d", "entry_strategy": "V17",
            "entry_params": {"sub_strategy": sub, "sub_params": sub_p, "weight": w,
                             "require_btc_regime": True, "require_weekly": True},
            "exit_strategy": "NONE", "exit_params": {},
            "atr_mult_sl": 3.0, "atr_mult_tp": 20.0, "use_tp": False}

V17_CONFIGS = [
    _v17("CRO/USDT", "Bollinger", {"bb_len": 20, "bb_std": 2.0, "trend_len": 200}, 0.191),
    _v17("ELF/USDT", "Donchian", {"donchian_len": 20, "exit_len": 10, "trend_len": 200}, 0.099),
    _v17("LRC/USDT", "MACD", {"fast": 12, "slow": 26, "signal": 9, "trend_len": 200}, 0.110),
    _v17("VET/USDT", "MACD", {"fast": 12, "slow": 26, "signal": 9, "trend_len": 200}, 0.152),
    _v17("GT/USDT", "Donchian", {"donchian_len": 20, "exit_len": 10, "trend_len": 200}, 0.075),
    _v17("BTC/USDT", "Donchian", {"donchian_len": 20, "exit_len": 10, "trend_len": 200}, 0.048),
    _v17("BTT/USDT", "MACD", {"fast": 12, "slow": 26, "signal": 9, "trend_len": 200}, 0.097),
    _v17("BNB/USDT", "MACD", {"fast": 12, "slow": 26, "signal": 9, "trend_len": 200}, 0.133),
    _v17("STX/USDT", "SmartB&H", {"trend_len": 200}, 0.048),
    _v17("ONE/USDT", "MACD", {"fast": 12, "slow": 26, "signal": 9, "trend_len": 200}, 0.048),
]

STATIC_CONFIGS = (ORIGINAL_CONFIGS + VESPA_CONFIGS + FILTER_CONFIGS
                  + PORTFOLIO_CONFIGS + V17_CONFIGS + SCORE_ST_CONFIGS)

print(f"📊 Static: ORIGINAL={len(ORIGINAL_CONFIGS)} VESPA={len(VESPA_CONFIGS)} "
      f"FILTER={len(FILTER_CONFIGS)} PORTFOLIO={len(PORTFOLIO_CONFIGS)} "
      f"V17={len(V17_CONFIGS)} SCORE_ST={len(SCORE_ST_CONFIGS)} "
      f"→ STATIC={len(STATIC_CONFIGS)}")

# ============================================================
# CLIENT & CACHE
# ============================================================
config = Configuration(key=API_KEY, secret=API_SECRET, host=GATE_HOST)
futures_api = FuturesApi(ApiClient(config))

_contracts_cache, _specs_cache = {}, {}
_equity_cache, _available_cache = {}, {}
_candles_cache = {}
_btc_daily_cache = {"ts": 0, "df": None}
_positions_cache = {"ts": 0, "data": None}
_account_ok = False

for f in (STATE_FILE, COOLDOWN_FILE, STRATEGY_STATS_FILE, POSITION_META_FILE):
    if not os.path.exists(f):
        with open(f, "w") as fp: json.dump({}, fp)

def load_json(fp):
    try:
        with open(fp) as f: return json.load(f)
    except: return {}

def save_json(fp, d):
    try:
        with open(fp, "w") as f: json.dump(d, f, indent=2)
    except Exception as e:
        print(f"  ⚠️ save {fp}: {e}")

def save_position_meta(contract, meta):
    m = load_json(POSITION_META_FILE) or {}
    m[contract] = meta
    save_json(POSITION_META_FILE, m)

def get_position_meta(contract):
    m = load_json(POSITION_META_FILE) or {}
    return m.get(contract, {})

def clear_position_meta(contract):
    m = load_json(POSITION_META_FILE) or {}
    if contract in m:
        del m[contract]
        save_json(POSITION_META_FILE, m)

def set_cooldown(contract):
    cd = load_json(COOLDOWN_FILE) or {}
    cd[contract] = time.time()
    save_json(COOLDOWN_FILE, cd)

# ============================================================
# API HEALTH / 429 BACKOFF
# ============================================================
_api_health = {
    "429_count": 0,
    "429_last_ts": 0,
    "backoff_until": 0,
    "alerted": False,
    "consecutive_errors": 0,
}

def _api_health_on_429(retry_after=5):
    now = time.time()
    _api_health["429_count"] += 1
    _api_health["429_last_ts"] = now
    base = min(int(retry_after) if retry_after else 5, 60)
    wait = min(base * (2 ** min(_api_health["429_count"] - 1, 5)), 180)
    _api_health["backoff_until"] = now + wait
    if _api_health["429_count"] >= 5 and not _api_health["alerted"]:
        _api_health["alerted"] = True
        try:
            send_telegram(
                f"⚠️ <b>Gate.io rate limit</b>\n"
                f"  {_api_health['429_count']}× 429\n"
                f"  Backoff: {wait:.0f}s\n"
                f"  <i>Strategy continues with cached data</i>")
        except: pass
    print(f"  ⏳ 429 #{_api_health['429_count']} — backoff {wait:.0f}s")
    return wait

def _api_health_on_success():
    now = time.time()
    if _api_health["429_count"] > 0 and now - _api_health["429_last_ts"] > 300:
        _api_health["429_count"] = 0
        _api_health["alerted"] = False
        print("  ✅ API health reset")
    _api_health["consecutive_errors"] = 0

# ============================================================
# INDICATORS
# ============================================================
def atr(df, p=14):
    h, l, c = df["high"], df["low"], df["close"]
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1/p, adjust=False).mean()

def rsi(s, p=14):
    d = s.diff()
    g = d.clip(lower=0).ewm(alpha=1/p, adjust=False).mean()
    lo = (-d.clip(upper=0)).ewm(alpha=1/p, adjust=False).mean()
    return 100 - 100 / (1 + g / lo.replace(0, np.nan))

def ema(s, p): return s.ewm(span=int(p), adjust=False).mean()
def sma(s, p): return s.rolling(int(p)).mean()

def wma(s, p):
    p = int(p); w = np.arange(1, p + 1)
    return s.rolling(p).apply(lambda x: np.dot(x, w) / w.sum(), raw=True)

def hma(s, p):
    p = max(2, int(p))
    return wma(2 * wma(s, max(p // 2, 1)) - wma(s, p), max(1, int(np.sqrt(p))))

def dema(s, p):
    e1 = ema(s, p); return 2 * e1 - ema(e1, p)

def tma(s, p):
    p = int(p); h = (p + 1) // 2 if p % 2 else p // 2 + 1
    return s.rolling(h).mean().rolling(h).mean()

def vwma(close, volume, p):
    return (close * volume).rolling(p).sum() / volume.rolling(p).sum()

def supertrend(df, period=10, mult=3.0):
    h, l, c = df["high"].values, df["low"].values, df["close"].values
    a = atr(df, period).values
    hl2 = (h + l) / 2.0
    up, lo = hl2 + mult * a, hl2 - mult * a
    n = len(c)
    fu, fl = np.full(n, np.nan), np.full(n, np.nan)
    trend = np.ones(n, dtype=int)
    for i in range(int(period), n):
        if np.isnan(up[i]): continue
        if np.isnan(fu[i - 1]):
            fu[i], fl[i] = up[i], lo[i]
            trend[i] = 1 if c[i] > fl[i] else -1
            continue
        fu[i] = up[i] if (up[i] < fu[i - 1] or c[i - 1] > fu[i - 1]) else fu[i - 1]
        fl[i] = lo[i] if (lo[i] > fl[i - 1] or c[i - 1] < fl[i - 1]) else fl[i - 1]
        trend[i] = (-1 if c[i] < fl[i] else 1) if trend[i - 1] == 1 else (1 if c[i] > fu[i] else -1)
    return pd.Series(trend, index=df.index)

def qqe(df, rsi_p=14, smooth=5, factor=4.236):
    c = df["close"]; r = rsi(c, rsi_p)
    rma = r.ewm(span=smooth, adjust=False).mean()
    atr_r = rma.diff().abs().ewm(alpha=1 / (2 * rsi_p - 1), adjust=False).mean()
    dar = atr_r * factor
    n = len(c)
    trend = np.zeros(n, dtype=int); trend[0] = 1
    lb, sb = np.full(n, np.nan), np.full(n, np.nan)
    lb[0], sb[0] = rma.iloc[0] - dar.iloc[0], rma.iloc[0] + dar.iloc[0]
    rn, dn = rma.values, dar.values
    for i in range(1, n):
        nl, ns = rn[i] - dn[i], rn[i] + dn[i]
        lb[i] = max(lb[i - 1], nl) if (rn[i - 1] > lb[i - 1] and rn[i] > lb[i - 1]) else nl
        sb[i] = min(sb[i - 1], ns) if (rn[i - 1] < sb[i - 1] and rn[i] < sb[i - 1]) else ns
        if rn[i] > sb[i - 1]: trend[i] = 1
        elif rn[i] < lb[i - 1]: trend[i] = -1
        else: trend[i] = trend[i - 1]
    return pd.Series(trend, index=df.index)

def tsi(s, long=25, short=13):
    m = s.diff(); am = m.abs()
    sm = m.ewm(span=long, adjust=False).mean().ewm(span=short, adjust=False).mean()
    sa = am.ewm(span=long, adjust=False).mean().ewm(span=short, adjust=False).mean()
    return 100 * (sm / sa)

def adx(df, n=14):
    high, low, close = df["high"], df["low"], df["close"]
    up, dn = high.diff(), -low.diff()
    plus = up.where((up > dn) & (up > 0), 0.0)
    minus = dn.where((dn > up) & (dn > 0), 0.0)
    tr = pd.concat([high - low, (high - close.shift()).abs(),
                    (low - close.shift()).abs()], axis=1).max(axis=1)
    atr_ = tr.ewm(alpha=1/n, adjust=False).mean()
    pdi = 100 * plus.ewm(alpha=1/n, adjust=False).mean() / atr_.replace(0, np.nan)
    mdi = 100 * minus.ewm(alpha=1/n, adjust=False).mean() / atr_.replace(0, np.nan)
    dx = 100 * (pdi - mdi).abs() / (pdi + mdi).replace(0, np.nan)
    return dx.ewm(alpha=1/n, adjust=False).mean()

def _wma_np(a, n):
    w = np.arange(n, 0, -1).astype(float)
    o = np.full(len(a), np.nan)
    if len(a) >= n: o[n - 1:] = np.convolve(a, w, "valid") / w.sum()
    return o

def hma_series(s, n):
    a = s.values.astype(float)
    h = max(int(n / 2), 1); r = max(int(np.sqrt(n)), 1)
    d = 2 * _wma_np(a, h) - _wma_np(a, n)
    o = np.full(len(a), np.nan)
    if len(a) - n + 1 >= r:
        o[n + r - 2:] = np.convolve(d[n - 1:], np.arange(r, 0, -1).astype(float),
                                     "valid") / np.arange(r, 0, -1).sum()
    return pd.Series(o, index=s.index)

def vespa_nv(df, L=20, S=12):
    o, c, h, l, v = df["open"], df["close"], df["high"], df["low"], df["volume"].fillna(1)
    g = o - c.shift(1); b = (c - o).abs(); w = (h - l) - b
    up = c > o
    bull = w + np.where(up, b, 0) + g.clip(lower=0)
    bear = w + np.where(up, 0, b) + (-g).clip(lower=0)
    r = bull + bear
    bs = np.where(r > 0, bull / r, 0.5)
    dem = pd.Series(_wma_np(_wma_np((bs * v).values, L), S), index=df.index)
    sup = pd.Series(_wma_np(_wma_np(((1 - bs) * v).values, L), S), index=df.index)
    return dem - sup

def io_pat(df):
    oo = ((df["high"] >= df["high"].shift(1)) & (df["low"] <= df["low"].shift(1)) &
          (df["high"].shift(1) >= df["high"].shift(2)) & (df["low"].shift(1) <= df["low"].shift(2)))
    ii = ((df["high"] <= df["high"].shift(1)) & (df["low"] >= df["low"].shift(1)) &
          (df["high"].shift(1) <= df["high"].shift(2)) & (df["low"].shift(1) >= df["low"].shift(2)))
    ioi = ((df["high"] <= df["high"].shift(1)) & (df["low"] >= df["low"].shift(1)) &
           (df["high"].shift(1) >= df["high"].shift(2)) & (df["low"].shift(1) <= df["low"].shift(2)))
    return oo.fillna(False), ii.fillna(False), ioi.fillna(False)

def sniper_signals(df, mild_ob, maj_ob, mild_os, maj_os):
    ap = (df["high"] + df["low"] + df["close"]) / 3
    esa = ema(ap, 20); d = ema((ap - esa).abs(), 20)
    ci = (ap - esa) / (0.015 * d.replace(0, np.nan))
    wt1 = ema(ci, 30); wt2 = sma(wt1, 2)
    cross = ((wt1 > wt2) & (wt1.shift(1) <= wt2.shift(1))) | \
            ((wt1 < wt2) & (wt1.shift(1) >= wt2.shift(1)))
    long1 = (wt1 < mild_os) & (wt1 > maj_os); short1 = (wt1 > mild_ob) & (wt1 < maj_ob)
    long2 = wt1 < maj_os; short2 = wt1 > maj_ob
    lng = ((long1 & cross) | (long2 & cross)).fillna(False)
    sht = ((short1 & cross) | (short2 & cross)).fillna(False)
    both = lng & sht
    return (lng & ~both), (sht & ~both)

SENS_MAP = {
    "VVVVS": dict(mild_ob=10, maj_ob=25, mild_os=-10, maj_os=-25),
    "VVVS":  dict(mild_ob=15, maj_ob=32, mild_os=-18, maj_os=-35),
    "VVS":   dict(mild_ob=20, maj_ob=40, mild_os=-28, maj_os=-45),
    "VS":    dict(mild_ob=25, maj_ob=48, mild_os=-38, maj_os=-50),
    "S":     dict(mild_ob=30, maj_ob=55, mild_os=-50, maj_os=-55),
    "NS":    dict(mild_ob=42, maj_ob=65, mild_os=-60, maj_os=-68),
}

def atr_percentile(atr_s, look=100):
    if atr_s is None or len(atr_s) < 20: return 0.5
    w = atr_s.iloc[-look:] if len(atr_s) >= look else atr_s
    return float((w <= float(atr_s.iloc[-1])).mean())

def adaptive_sl_tp_mult(df, base_sl=ATR_MULT_SL_BASE, base_tp=ATR_MULT_TP_BASE):
    a = atr(df, 14)
    pct = atr_percentile(a, 100)
    scale = 0.85 + 0.30 * pct
    return base_sl * scale, base_tp * scale, float(a.iloc[-1]), pct

def _macd_h(c, f=12, s=26, g=9):
    m = ema(c, f) - ema(c, s)
    return m - m.ewm(span=g, adjust=False).mean()

# ============================================================
# SCORE ENGINE
# ============================================================
def compute_score_live(df, direction, contract, tf, profile=None):
    if direction == 0: return 0
    if profile is None: profile = SCORE_ST_PROFILE
    n = len(df)
    if n < 50: return 0
    i = n - 1
    close, high, low = df["close"].values, df["high"].values, df["low"].values
    open_, vol = df["open"].values, df["volume"].values
    score = 0.0
    w = profile["weights"]

    h1p = profile["H1"]
    h1_thr = float(h1p.get("thr", 0.002))
    higher = HIGHER_TF_MAP.get(tf)
    if higher is not None:
        htf = fetch_candles(contract, higher, 200)
        if htf is not None and len(htf) >= 60:
            e20 = float(ema(htf["close"], h1p["ema_fast"]).iloc[-1])
            e50 = float(ema(htf["close"], h1p["ema_slow"]).iloc[-1])
            diff = (e20 - e50) / e50 if e50 > 0 else 0.0
            if direction == 1:
                if   diff >  h1_thr: score += w["H1"]
                elif diff > -h1_thr: score += w["H1"] * 0.5
            else:
                if   diff < -h1_thr: score += w["H1"]
                elif diff <  h1_thr: score += w["H1"] * 0.5

    vp = profile["Vol"]
    vma = float(np.mean(vol[max(0, i - vp["period"] + 1):i + 1]))
    if vma > 0:
        vr = vol[i] / vma
        if   vr >= vp["ratio"]:        score += w["Vol"]
        elif vr >= vp["ratio"] * 0.85: score += w["Vol"] * 0.75
        elif vr >= vp["ratio"] * 0.70: score += w["Vol"] * 0.40

    ap = profile["ADX"]["period"]
    tiers = profile["ADX"].get("tiers", (30, 25, 20))
    if i >= ap + 20:
        av = float(adx(df.iloc[max(0, i - 80):i + 1], ap).iloc[-1])
        if   av >= tiers[0]: score += w["ADX"]
        elif av >= tiers[1]: score += w["ADX"] * 0.67
        elif av >= tiers[2]: score += w["ADX"] * 0.33

    rp = profile["RSI"]
    if i >= rp["period"] + 10:
        r = float(rsi(df["close"].iloc[max(0, i - rp["period"] - 20):i + 1],
                      rp["period"]).iloc[-1])
        zl, zh = rp["zone_low"], rp["zone_high"]
        if direction == 1:
            if   zl <= r <= zh:        score += w["RSI"]
            elif zl - 10 <= r < zl:    score += w["RSI"] * 0.5
            elif zh < r <= zh + 10:    score += w["RSI"] * 0.5
        else:
            if   100 - zh <= r <= 100 - zl:        score += w["RSI"]
            elif 100 - zh - 10 <= r < 100 - zh:    score += w["RSI"] * 0.5
            elif 100 - zl < r <= 100 - zl + 10:    score += w["RSI"] * 0.5

    mp = profile["MACD"]
    if i >= mp["slow"] + 20:
        mh = float(_macd_h(df["close"].iloc[max(0, i - mp["slow"] - 30):i + 1],
                           mp["fast"], mp["slow"], mp["signal"]).iloc[-1])
        if   direction ==  1 and mh > 0: score += w["MACD"]
        elif direction == -1 and mh < 0: score += w["MACD"]

    bp = profile["BTC"]
    if contract != "BTC_USDT":
        btc = get_btc_daily()
        if btc is not None and len(btc) >= 60:
            b_e20 = float(ema(btc["close"], bp["ema_fast"]).iloc[-1])
            b_e50 = float(ema(btc["close"], bp["ema_slow"]).iloc[-1])
            if   direction ==  1 and b_e20 > b_e50: score += w["BTC"]
            elif direction == -1 and b_e20 < b_e50: score += w["BTC"]
    else:
        score += w["BTC"]

    cp = profile["Candle"]
    rng = high[i] - low[i]
    if rng > 0 and abs(close[i] - open_[i]) / rng >= cp["body_ratio"]:
        score += w["Candle"]

    return score

def get_score_signal(df, contract, tf, params, profile):
    st = supertrend(df, params.get("st_period", 14), params.get("st_mult", 3.0))
    n = len(df)
    if n < 2: return 0, 0
    st_last, st_prev = int(st.iloc[-1]), int(st.iloc[-2])
    if st_last == st_prev: return 0, 0
    direction = 1 if st_last == 1 else -1
    score = compute_score_live(df, direction, contract, tf, profile=profile)
    if score < params.get("min_score", 70): return 0, score
    return direction, score

# ============================================================
# SIGNAL HELPERS
# ============================================================
def apply_filter_mask(df, params):
    ftype = params.get("filter_type", "ATR_ST")
    atr_s = atr(df, params.get("atr_period", 14))
    if ftype == "ATR_ST":
        st = supertrend(df, params.get("atr_period", 14), params.get("st_mult", 2.5))
        vol_ok = atr_s >= atr_s.rolling(50).mean() * params.get("atr_filter", 1.0)
        return ((st == 1) & vol_ok).fillna(False), ((st == -1) & vol_ok).fillna(False)
    if ftype == "ATR_RSI":
        rv = rsi(df["close"], params.get("rsi_period", 14))
        vol_ok = atr_s >= atr_s.rolling(50).mean() * params.get("atr_mult", 1.0)
        return ((rv < params.get("rsi_os", 30)) & vol_ok).fillna(False), \
               ((rv > params.get("rsi_ob", 70)) & vol_ok).fillna(False)
    if ftype == "ATR_ADX":
        av = adx(df, params.get("adx_period", 14))
        strong = av >= params.get("adx_thresh", 25)
        vol_ok = atr_s >= atr_s.rolling(50).mean() * params.get("atr_mult", 1.0)
        return (strong & vol_ok & (df["close"] > df["close"].shift(1))).fillna(False), \
               (strong & vol_ok & (df["close"] < df["close"].shift(1))).fillna(False)
    return pd.Series(False, index=df.index), pd.Series(False, index=df.index)

def get_filter_signals(df, params):
    sens = SENS_MAP.get(params.get("sens", "S"), SENS_MAP["S"])
    ls, ss = sniper_signals(df, **sens)
    lf, sf = apply_filter_mask(df, params)
    L, S = ls & lf, ss & sf
    sig = np.zeros(len(df), dtype=int)
    sig[(L & ~L.shift(1).fillna(False)).values] = 1
    sig[(S & ~S.shift(1).fillna(False)).values] = -1
    return sig

def get_portfolio_signals(df, params):
    close = df["close"]; cv = close.values
    e200 = ema(close, 200).values
    filters = params.get("entry_filters", ("qqe", "macd", "kijun"))
    fp = params.get("filter_params", {})
    longs, shorts = [], []
    for fname in filters:
        if fname == "qqe":
            p = fp.get("qqe", {}); r = rsi(close, p.get("qqe_rsi", 7))
            rma = r.ewm(span=2 * p.get("qqe_sf", 1) - 1, adjust=False).mean()
            hi = float(p.get("qqe_th", 50)); lo = 100 - hi
            l = (r > rma) & (r.shift(1) <= rma.shift(1)) & (r > hi)
            s = (r < rma) & (r.shift(1) >= rma.shift(1)) & (r < lo)
        elif fname == "macd":
            p = fp.get("macd", {})
            m = ema(close, p.get("macd_fast", 2)) - ema(close, p.get("macd_slow", 8))
            sg = m.ewm(span=p.get("macd_sig", 2), adjust=False).mean()
            l = (m > sg) & (m.shift(1) <= sg.shift(1)); s = (m < sg) & (m.shift(1) >= sg.shift(1))
        elif fname == "kijun":
            p = fp.get("kijun", {})
            k = (df["high"].rolling(p.get("kijun_p", 50)).max() +
                 df["low"].rolling(p.get("kijun_p", 50)).min()) / 2
            l = close > k; s = close < k
        elif fname == "cov":
            p = fp.get("cov", {}); n = p.get("cov_n", 20)
            ma = close.rolling(n).mean(); sd = close.rolling(n).std()
            cov = sd / (ma + 1e-10); med = cov.rolling(n * 3).median()
            l = cov < med; s = cov >= med
        elif fname == "hma":
            p = fp.get("hma", {})
            hf, hs = hma(close, p.get("hma_fast", 20)), hma(close, p.get("hma_slow", 50))
            l = hf > hs; s = hf < hs
        else:
            continue
        longs.append(l.fillna(False).values); shorts.append(s.fillna(False).values)
    if not longs: return np.zeros(len(df), dtype=int)
    L = np.stack(longs, 0).sum(0) >= len(longs) // 2 + 1
    S = np.stack(shorts, 0).sum(0) >= len(shorts) // 2 + 1
    with np.errstate(invalid="ignore"):
        L = L & (cv > e200); S = S & (cv < e200)
    side = params.get("side", "BOTH")
    if side == "LONG": S[:] = False
    if side == "SHORT": L[:] = False
    sig = np.zeros(len(df), dtype=int)
    Lp = np.concatenate([[False], L[:-1]]); Sp = np.concatenate([[False], S[:-1]])
    sig[L & ~Lp] = 1; sig[S & ~Sp] = -1
    return sig

def resolve_contract(symbol):
    alt = f"{symbol.split('/')[0]}_USDT"
    for c in get_contracts():
        if c.name == alt: return alt
    return None

def get_contracts():
    if "usdt" not in _contracts_cache:
        try: _contracts_cache["usdt"] = futures_api.list_futures_contracts("usdt")
        except: _contracts_cache["usdt"] = []
    return _contracts_cache["usdt"]

def get_contract_specs(contract):
    if contract in _specs_cache: return _specs_cache[contract]
    for c in get_contracts():
        if c.name == contract:
            sp = {
                "quanto_multiplier": float(c.quanto_multiplier),
                "order_size_min": int(c.order_size_min),
                "order_size_max": int(c.order_size_max),
                "order_price_round": float(getattr(c, "order_price_round", 0.0001) or 0.0001),
            }
            _specs_cache[contract] = sp
            return sp
    return {"quanto_multiplier": 1.0, "order_size_min": 1,
            "order_size_max": MAX_CONTRACTS, "order_price_round": 0.0001}

def round_to_tick(p, t):
    return p if t <= 0 else round(p / t) * t

def drop_forming(df, tf):
    if df is None or len(df) < 3 or not USE_CLOSED_BARS_ONLY: return df
    sec = TF_SECONDS.get(tf, 3600)
    try:
        if time.time() < int(df.index[-1].timestamp()) + sec - 1:
            return df.iloc[:-1].copy()
    except: pass
    return df

def fetch_candles(contract, tf, limit=400):
    key = (contract, tf)
    now = time.time()

    if now < _api_health["backoff_until"]:
        if key in _candles_cache:
            return _candles_cache[key][1]
        return None

    if key in _candles_cache:
        ts, df = _candles_cache[key]
        if now - ts < CANDLE_CACHE_TTL:
            return df
        if _api_health["429_count"] >= 3 and df is not None:
            return df

    try:
        r = requests.get(
            f"{GATE_HOST}/futures/usdt/candlesticks",
            params={"contract": contract, "interval": tf, "limit": limit},
            timeout=15)

        if r.status_code == 429:
            ra = 5
            try: ra = int(r.headers.get("Retry-After", 5))
            except: pass
            _api_health_on_429(retry_after=ra)
            if key in _candles_cache:
                return _candles_cache[key][1]
            return None

        if r.status_code != 200:
            _api_health["consecutive_errors"] += 1
            if key in _candles_cache:
                return _candles_cache[key][1]
            return None

        _api_health_on_success()
        data = r.json()
        if not data or len(data) < 80: return None

        df = pd.DataFrame(data)
        df["t"] = pd.to_datetime(df["t"].astype(int), unit="s", utc=True)
        df = df.set_index("t").sort_index()
        for col in ["o", "h", "l", "c", "v"]: df[col] = df[col].astype(float)
        df = df.rename(columns={"o": "open", "h": "high", "l": "low",
                                 "c": "close", "v": "volume"})
        df = drop_forming(df, tf)
        if df is None or len(df) < MIN_BARS: return None
        _candles_cache[key] = (now, df)
        return df

    except Exception as e:
        _api_health["consecutive_errors"] += 1
        print(f"  ⚠️ fetch {contract} {tf}: {e}")
        if key in _candles_cache:
            return _candles_cache[key][1]
        return None

def get_btc_daily():
    global _btc_daily_cache
    now = time.time()
    if _btc_daily_cache["df"] is not None and now - _btc_daily_cache["ts"] < 1800:
        return _btc_daily_cache["df"]
    c = resolve_contract("BTC/USDT")
    if not c: return None
    d = fetch_candles(c, "1d", 500)
    if d is not None: _btc_daily_cache = {"ts": now, "df": d}
    return d

def get_ma_cross(df, ma, fast, slow):
    c = df["close"]
    fn = {"WMA": wma, "DEMA": dema, "TMA": tma, "HMA": hma}.get(ma, ema)
    f, s = fn(c, fast), fn(c, slow)
    sig = np.zeros(len(df), dtype=int)
    sig[(f > s) & (f.shift(1) <= s.shift(1))] = 1
    sig[(f < s) & (f.shift(1) >= s.shift(1))] = -1
    return sig

def get_vespa_signals(df, params):
    vlen, vsm = params.get("vlen", 20), params.get("vsm", 12)
    fast, slow = params.get("fast", 16), params.get("slow", 40)
    thr, vwp = params.get("thr", 0.028), params.get("vw_period", 100)
    NV = vespa_nv(df, vlen, vsm)
    HF, HS = hma_series(df["close"], fast), hma_series(df["close"], slow)
    OO, II, IOI = io_pat(df)
    VW = (df["close"] * df["volume"]).rolling(vwp).sum() / df["volume"].rolling(vwp).sum()
    try:
        htf = df.resample("1D").agg({"open": "first", "high": "max", "low": "min",
                                     "close": "last", "volume": "sum"}).dropna()
        NVH = vespa_nv(htf, max(5, vlen // 2), max(3, vsm // 2)).reindex(df.index, method="ffill") \
              if len(htf) > 20 else pd.Series(0.0, index=df.index)
    except: NVH = pd.Series(0.0, index=df.index)
    L = (NV > thr) & (HF > HS) & (II | IOI) & (df["close"] > VW) & (NVH > thr * 0.65)
    S = (NV < -thr) & (HF < HS) & OO & (df["close"] < VW) & (NVH < -thr * 0.65)
    sig = np.zeros(len(df), dtype=int)
    sig[(L & ~L.shift(1).fillna(False)).values] = 1
    sig[(S & ~S.shift(1).fillna(False)).values] = -1
    return sig

def get_strategy_signals(df, strat_type, params):
    if strat_type == "PORTFOLIO": return get_portfolio_signals(df, params)
    if strat_type == "VESPA": return get_vespa_signals(df, params)
    if strat_type == "FILTER": return get_filter_signals(df, params)
    if strat_type == "V17": return get_v17_entry_signal(df, params, params.get("_btc_df"))
    if strat_type in ("WMA_CROSS", "DEMA_CROSS", "TMA_CROSS", "HMA_CROSS"):
        return get_ma_cross(df, strat_type.replace("_CROSS", ""), params["fast"], params["slow"])
    close = df["close"]
    sig = np.zeros(len(df), dtype=int)
    if strat_type == "MACD":
        macd = ema(close, params["fast"]) - ema(close, params["slow"])
        sg = macd.ewm(span=params["signal"], adjust=False).mean()
        hist = macd - sg
        st = supertrend(df, 10, 3.0)
        sig[((hist > 0) & (hist.shift(1) <= 0) & (st == 1)).values] = 1
        sig[((hist < 0) & (hist.shift(1) >= 0) & (st == -1)).values] = -1
    elif strat_type == "QQE":
        q = qqe(df, params["rsi_period"], params["smooth"], params["factor"])
        sig[((q == 1) & (q.shift(1) == -1)).values] = 1
        sig[((q == -1) & (q.shift(1) == 1)).values] = -1
    elif strat_type == "Supertrend":
        st = supertrend(df, params["period"], params["mult"])
        sig[((st == 1) & (st.shift(1) == -1)).values] = 1
        sig[((st == -1) & (st.shift(1) == 1)).values] = -1
    elif strat_type == "Volume":
        vma = df["volume"].rolling(params["ma_period"]).mean()
        vok = df["volume"] > params["vol_mult"] * vma
        b = (vok & (close > close.shift(1))).fillna(False)
        s = (vok & (close < close.shift(1))).fillna(False)
        sig[(b & ~b.shift(1).fillna(False)).values] = 1
        sig[(s & ~s.shift(1).fillna(False)).values] = -1
    elif strat_type == "SmartB&H":
        t = sma(close, int(params.get("trend_len", 200)))
        b = (close > t).fillna(False); s = (close < t).fillna(False)
        sig[(b & ~b.shift(1).fillna(False)).values] = 1
        sig[(s & ~s.shift(1).fillna(False)).values] = -1
    elif strat_type == "Bollinger":
        bl, bs = int(params.get("bb_len", 20)), float(params.get("bb_std", 2.0))
        mid = close.rolling(bl).mean(); upper = mid + bs * close.rolling(bl).std()
        t = sma(close, int(params.get("trend_len", 200)))
        b = ((close > upper) & (close > t)).fillna(False)
        s = ((close < mid) | (close < t)).fillna(False)
        sig[(b & ~b.shift(1).fillna(False)).values] = 1
        sig[(s & ~s.shift(1).fillna(False)).values] = -1
    elif strat_type == "Donchian":
        n = int(params.get("donchian_len", 20))
        up = df["high"].rolling(n).max().shift(1)
        dn = df["low"].rolling(n).min().shift(1)
        t = sma(close, int(params.get("trend_len", 200)))
        b = ((close > up) & (close > t)).fillna(False)
        s = ((close < dn) | (close < t)).fillna(False)
        sig[(b & ~b.shift(1).fillna(False)).values] = 1
        sig[(s & ~s.shift(1).fillna(False)).values] = -1
    return sig

def get_v17_entry_signal(df, params, btc_df):
    sub_sig = get_strategy_signals(df, params.get("sub_strategy", "Donchian"),
                                   params.get("sub_params", {})).copy()
    if params.get("require_btc_regime", True) and btc_df is not None:
        try:
            btc_bull = (btc_df["close"] > btc_df["close"].rolling(200).mean()).reindex(
                df.index, method="ffill").fillna(True).values
            sub_sig[(sub_sig == 1) & (~btc_bull)] = 0
            if V17_SUPPRESS_SHORT_IN_BTC_BULL:
                sub_sig[(sub_sig == -1) & btc_bull] = 0
        except: pass
    if params.get("require_weekly", True):
        try:
            w = df["close"].resample("W").last()
            wb = (w > w.rolling(20).mean()).reindex(df.index, method="ffill").fillna(True).values
            sub_sig[(sub_sig == 1) & (~wb)] = 0
        except: pass
    return sub_sig

def compute_filter_val(df, ftype, period):
    if not ftype or ftype == "NONE": return None
    c = df["close"]
    if ftype == "HMA": return hma(c, period)
    if ftype == "DEMA": return dema(c, period)
    if ftype == "VWMA": return vwma(c, df["volume"], period)
    if ftype == "TSI": return tsi(c)
    return None

def apply_filter(sig, close, fval, ftype):
    if fval is None or not ftype or ftype == "NONE": return sig
    ca = np.asarray(close); fa = np.asarray(fval if not hasattr(fval, "values") else fval.values)
    bull, bear = (fa > 0, fa < 0) if ftype == "TSI" else (ca > fa, ca < fa)
    out = sig.copy()
    out[(sig == 1) & (~bull)] = 0
    out[(sig == -1) & (~bear)] = 0
    return out

def get_last_signal(df, strat, params, ftype="NONE", fperiod=0):
    raw = get_strategy_signals(df, strat, params)
    if ftype and ftype != "NONE":
        raw = apply_filter(raw, df["close"], compute_filter_val(df, ftype, fperiod), ftype)
    return int(raw[-1]) if len(raw) else 0

def find_since_idx(df, entry_ts_ms):
    if not entry_ts_ms or entry_ts_ms <= 0 or df is None or len(df) == 0:
        return max(0, len(df) - 1)
    try:
        entry_dt = pd.to_datetime(int(entry_ts_ms), unit="ms", utc=True)
        idx = int(df.index.searchsorted(entry_dt, side="right")) - 1
        return int(max(0, min(idx, len(df) - 1)))
    except: return max(0, len(df) - 1)

# ============================================================
# STATE ENCODING
# ============================================================
def parse_state(val):
    parts = str(val).split("|")
    my_key = "|".join(parts[:3]) if len(parts) >= 3 else val
    entry_ts = int(parts[3]) if len(parts) > 3 and str(parts[3]).lstrip("-").isdigit() else 0
    entry_price = float(parts[4]) if len(parts) > 4 else 0.0
    size = int(float(parts[5])) if len(parts) > 5 else 0
    mfe_R = float(parts[6]) if len(parts) > 6 else 0.0
    scaled = parts[7] if len(parts) > 7 else ""
    be_set = parts[8] == "1" if len(parts) > 8 else False
    return my_key, entry_ts, entry_price, size, mfe_R, scaled, be_set

def encode_state(my_key, entry_ts, entry_price, size, mfe_R=0.0, scaled="", be_set=False):
    return f"{my_key}|{int(entry_ts)}|{entry_price}|{int(size)}|{float(mfe_R):.4f}|{scaled}|{1 if be_set else 0}"

def scaled_set(s): return set(x for x in str(s).split("+") if x)
def scaled_join(ss): return "+".join(sorted(ss))

def get_strategy_group(tag):
    for g in ("VESPA", "FILTER", "PORTFOLIO", "V17", "SCORE_ST", "P3_SAFE8"):
        if g in tag: return g
    return "ORIGINAL"

# ============================================================
# CONFIDENCE ENGINE
# ============================================================
def _clamp(x, a, b): return float(max(a, min(b, x)))
def _tf(m, tf, d): return m.get(tf, d) if isinstance(m, dict) else d
def _R(entry, px, a, long):
    if a <= 0 or entry <= 0: return 0.0
    return (px - entry) / a if long else (entry - px) / a

def _swings(arr, L=3, R=2, mode="low"):
    a = np.asarray(arr, float); out = []
    for i in range(L, len(a) - R):
        w = a[i - L:i + R + 1]
        if mode == "low" and a[i] <= w.min(): out.append(i)
        if mode == "high" and a[i] >= w.max(): out.append(i)
    return out

def _structure_break_15m_confirm(contract, pos, entry_ts_ms):
    if not contract or not entry_ts_ms or entry_ts_ms <= 0: return False, 0.0
    try:
        df15 = fetch_candles(contract, "15m", 200)
        if df15 is None or len(df15) < 30: return False, 0.0
        i0_15 = find_since_idx(df15, entry_ts_ms)
        if i0_15 >= len(df15) - 3: return False, 0.0
        long = pos > 0
        px15 = float(df15["close"].iloc[-1])
        if long:
            sw = _swings(df15["low"].values[i0_15:], 3, 2, "low")
            if len(sw) >= 2:
                lvl = float(df15["low"].iloc[i0_15 + sw[-1]])
                if px15 < lvl: return True, 10.0
        else:
            sw = _swings(df15["high"].values[i0_15:], 3, 2, "high")
            if len(sw) >= 2:
                lvl = float(df15["high"].iloc[i0_15 + sw[-1]])
                if px15 > lvl: return True, 10.0
    except: pass
    return False, 0.0

def calculate_exit_confidence(df, pos, entry, mfe, R, gb, since_idx, tf, group, atr_s,
                              contract=None, entry_ts_ms=0, btc_df=None):
    p = EXIT_TREND if group in TREND_GROUPS else EXIT_MEAN
    long = pos > 0
    close, high, low, vol = df["close"], df["high"], df["low"], df["volume"]
    px = float(close.iloc[-1]); a = float(atr_s.iloc[-1])
    i0 = int(max(0, min(since_idx, len(df) - 1)))
    score, max_score = 0.0, 0.0
    details, veto_reason = [], None

    body_last = abs(float(close.iloc[-1]) - float(df["open"].iloc[-1]))
    vol_ma = float(vol.rolling(20).mean().iloc[-1]) if len(vol) > 20 else 1.0
    vol_last = float(vol.iloc[-1]) if len(vol) > 0 else 1.0
    is_choppy = (body_last < 0.25 * a) and (vol_last < 0.8 * vol_ma) and (R > 0)

    gb_base = p["giveback_force_base"]
    gb_min = gb_base * GB_TF_SCALE.get(tf, 1.0)
    if mfe >= 1.35 and gb >= gb_min:
        gb_score = min(25.0, 15.0 + (gb - gb_min) / max(gb_min, 0.1) * 15.0)
        score += gb_score; details.append(f"gb:{gb_score:.0f}/25")
    max_score += 25.0

    struct_broken = False
    if long:
        sw = _swings(low.values[i0:], 3, 2, "low")
        if len(sw) >= 2:
            lvl = float(low.iloc[i0 + sw[-1]])
            if px < lvl: struct_broken = True
    else:
        sw = _swings(high.values[i0:], 3, 2, "high")
        if len(sw) >= 2:
            lvl = float(high.iloc[i0 + sw[-1]])
            if px > lvl: struct_broken = True

    if struct_broken:
        score += 25.0; details.append("struct:25/25")
    else:
        details.append("struct:0/25")
        if mfe >= 1.35 and gb >= gb_min and not is_choppy:
            veto_reason = "structure_intact_veto"
    max_score += 25.0

    if tf == "1h" and contract:
        sb15, s15_score = _structure_break_15m_confirm(contract, pos, entry_ts_ms)
        if sb15:
            score += s15_score; details.append(f"struct15m:+{s15_score:.0f}/10")
        max_score += 10.0

    mom_score = 0.0
    rs = rsi(close, 14)
    r0, r1 = float(rs.iloc[-1]), float(rs.iloc[-2])
    h = _macd_h(close); h0, h1 = float(h.iloc[-1]), float(h.iloc[-2])
    if long:
        if r1 >= 65 and r0 < r1 - 3: mom_score += 10.0
        if h1 > 0 and h0 < h1 * 0.7: mom_score += 10.0
        if r0 < 45: mom_score += 5.0
    else:
        if r1 <= 35 and r0 > r1 + 3: mom_score += 10.0
        if h1 < 0 and h0 > h1 * 0.7: mom_score += 10.0
        if r0 > 55: mom_score += 5.0
    score += mom_score; max_score += 25.0
    if mom_score > 0: details.append(f"mom:{mom_score:.0f}/25")

    ema_score = 0.0
    e8, e21 = ema(close, 8), ema(close, 21)
    if long:
        if px < float(e21.iloc[-1]): ema_score += 10.0
        if float(e8.iloc[-1]) < float(e21.iloc[-1]) and float(e8.iloc[-2]) >= float(e21.iloc[-2]): ema_score += 10.0
    else:
        if px > float(e21.iloc[-1]): ema_score += 10.0
        if float(e8.iloc[-1]) > float(e21.iloc[-1]) and float(e8.iloc[-2]) <= float(e21.iloc[-2]): ema_score += 10.0
    score += ema_score; max_score += 20.0
    if ema_score > 0: details.append(f"ema:{ema_score:.0f}/20")

    vol_score = 0.0
    if len(vol) > 30:
        vr = vol_last / vol_ma if vol_ma > 0 else 1.0
        o = float(df["open"].iloc[-1]); c = float(close.iloc[-1])
        hi = float(high.iloc[-1]); lo = float(low.iloc[-1])
        rng = max(hi - lo, 1e-12); body = abs(c - o)
        if long and vr >= 1.5 and c < o and body / rng >= 0.5: vol_score = 15.0
        elif (not long) and vr >= 1.5 and c > o and body / rng >= 0.5: vol_score = 15.0
    score += vol_score; max_score += 15.0
    if vol_score > 0: details.append(f"vol:{vol_score:.0f}/15")

    btc_score = 0.0
    if btc_df is not None and len(btc_df) > 50:
        b_px = float(btc_df["close"].iloc[-1])
        b_e20 = float(ema(btc_df["close"], 20).iloc[-1])
        b_e50 = float(ema(btc_df["close"], 50).iloc[-1])
        if long and b_px < b_e20 < b_e50: btc_score = 10.0
        elif (not long) and b_px > b_e20 > b_e50: btc_score = 10.0
    score += btc_score; max_score += 10.0
    if btc_score > 0: details.append(f"btc:{btc_score:.0f}/10")

    max_score += 5.0
    if entry_ts_ms and entry_ts_ms > 0:
        age_h = (time.time() * 1000 - entry_ts_ms) / 3.6e6
        t_soft = p["age_soft_h"].get(tf, 28)
        if age_h >= t_soft and R < 0.25:
            score += 5.0; details.append("time:5/5")

    confidence = (score / max_score * 100.0) if max_score > 0 else 0.0
    if veto_reason:
        confidence = min(confidence, 55.0)
        details.append(f"VETO({veto_reason})")

    return confidence, details, veto_reason, is_choppy

def exit_engine_v6_high_conf(df, pos, entry_px, entry_ts_ms, since_idx, tf="1h",
                             group="ORIGINAL", atr_s=None, scaled=None,
                             be_set=False, mfe_state=0.0, contract=None, btc_df=None):
    p = EXIT_TREND if group in TREND_GROUPS else EXIT_MEAN
    scaled = set(scaled or [])
    if pos == 0 or df is None or len(df) < 50: return None
    long = pos > 0
    close, high, low = df["close"], df["high"], df["low"]
    px = float(close.iloc[-1]); entry = float(entry_px)
    if atr_s is None: atr_s = atr(df, 14)
    a = float(atr_s.iloc[-1])
    if a <= 0 or entry <= 0: return None

    i0 = int(max(0, min(since_idx, len(df) - 1)))
    peak, trough = float(high.iloc[i0:].max()), float(low.iloc[i0:].min())
    R = _R(entry, px, a, long)
    Rpk = _R(entry, peak if long else trough, a, long)
    mfe = max(Rpk, float(mfe_state or 0))
    gb = max(0.0, mfe - R)
    age = ((time.time() * 1000 - entry_ts_ms) / 3.6e6) if entry_ts_ms else 0.0

    conf, conf_details, veto, is_choppy = calculate_exit_confidence(
        df, pos, entry, mfe, R, gb, since_idx, tf, group, atr_s,
        contract=contract, entry_ts_ms=entry_ts_ms, btc_df=btc_df)

    if is_choppy and R > 0 and conf < p["conf_exit_full"]:
        k = max(p["k_min"], p["tight_k"])
        if long:
            new_trail = max(peak - k * a, entry + p["be_buf_R"] * a)
            if new_trail > entry and px > new_trail:
                return {"action": "move_sl", "new_sl": float(new_trail), "tag": "chop_trail",
                        "mfe": round(mfe, 4), "R": round(R, 4)}
        else:
            new_trail = min(trough + k * a, entry - p["be_buf_R"] * a)
            if new_trail < entry and px < new_trail:
                return {"action": "move_sl", "new_sl": float(new_trail), "tag": "chop_trail",
                        "mfe": round(mfe, 4), "R": round(R, 4)}

    if conf >= p["conf_exit_full"]:
        return f"v6.6_exit_conf (conf={conf:.0f}% mfe={mfe:.2f} gb={gb:.2f} | {' '.join(conf_details)})"
    elif conf >= p["conf_exit_partial"] and R >= 0.5:
        return {"action": "scale", "portion": 0.50, "tag": "conf_partial",
                "R": round(R, 3), "mfe": round(mfe, 3), "score": round(conf, 1)}

    protect = _tf(p["protect_R"], tf, 0.8)
    stag_age = _tf(p["stag_age_h"], tf, 6)
    apct = atr_percentile(atr_s, 100)
    vol_f = _clamp(0.85 + 0.35 * apct, 0.75, 1.35)
    k = p["k0"] * vol_f * np.exp(-p["giveback_decay"] * max(0.0, gb - 0.12))
    if mfe >= p["tight_after_mfe"]: k = min(k, p["tight_k"])
    if age > stag_age: k *= 0.88
    k = _clamp(k, p["k_min"], p["k_max"])

    for lvl in p["scales"]:
        if lvl["tag"] in scaled: continue
        if R >= float(lvl["R"]):
            if group in TREND_GROUPS and R < float(lvl["R"]) + 0.15 and conf < 50: continue
            return {"action": "scale", "portion": float(lvl["portion"]), "tag": lvl["tag"],
                    "R": round(R, 3), "mfe": round(mfe, 3), "score": round(conf, 1)}

    if (not be_set) and R >= p["be_R"]:
        new_sl = entry + p["be_buf_R"] * a if long else entry - p["be_buf_R"] * a
        if (long and px > new_sl) or ((not long) and px < new_sl):
            return {"action": "move_sl", "new_sl": float(new_sl), "tag": "breakeven",
                    "R": round(R, 3), "mfe": round(mfe, 3)}

    return {"action": "hold", "mfe": round(mfe, 4), "R": round(R, 4), "score": round(conf, 1)}

# ============================================================
# EXCHANGE HELPERS
# ============================================================
def list_positions_cached(force=False):
    global _positions_cache
    now = time.time()
    if not force and _positions_cache["data"] is not None and now - _positions_cache["ts"] < 4:
        return _positions_cache["data"]
    try:
        data = list(futures_api.list_positions("usdt"))
        _positions_cache = {"ts": now, "data": data}
        return data
    except: return _positions_cache["data"] or []

def get_position_info(contract):
    for p in list_positions_cached():
        if p.contract == contract and int(p.size) != 0:
            ot = int(p.open_time) if getattr(p, "open_time", None) else None
            if ot and ot < 1e12: ot *= 1000
            return {"size": int(p.size), "entry_price": float(p.entry_price),
                    "mark_price": float(p.mark_price),
                    "unrealised_pnl": float(p.unrealised_pnl), "open_time": ot}
    return None

def margin_of_position(p):
    try:
        sz = abs(int(p.size))
        if sz == 0: return 0.0
        specs = get_contract_specs(p.contract)
        return (sz * specs["quanto_multiplier"] * float(p.mark_price)) / LEVERAGE
    except: return 0.0

def estimate_open_margin():
    return sum(margin_of_position(p) for p in list_positions_cached() if int(p.size) != 0)

def estimate_symbol_margin(contract):
    for p in list_positions_cached():
        if p.contract == contract: return margin_of_position(p)
    return 0.0

def set_leverage(contract, lev):
    try: futures_api.update_position_leverage("usdt", contract, str(lev))
    except: pass

def place_market_order(contract, size):
    last_err = None
    for i in range(ORDER_RETRIES):
        try:
            futures_api.create_futures_order(
                "usdt", FuturesOrder(contract=contract, size=size, price="0",
                                     tif="ioc", reduce_only=False))
            print(f"  🧪 {'LONG' if size > 0 else 'SHORT'} {contract} {abs(size)}")
            list_positions_cached(force=True)
            return True
        except Exception as e:
            last_err = e; time.sleep(0.4 * (i + 1))
    print(f"  ❌ order: {last_err}")
    return False

def close_position_market(contract):
    for i in range(ORDER_RETRIES):
        try:
            futures_api.create_futures_order(
                "usdt", FuturesOrder(contract=contract, size=0, price="0", tif="ioc",
                                     reduce_only=True, close=True))
            print(f"  🧪 CLOSE {contract}")
            list_positions_cached(force=True)
            return
        except Exception as e:
            if i == ORDER_RETRIES - 1: print(f"  ❌ close: {e}")
            time.sleep(0.3 * (i + 1))

def place_reduce_only(contract, signed_size):
    for i in range(ORDER_RETRIES):
        try:
            futures_api.create_futures_order(
                "usdt", FuturesOrder(contract=contract, size=int(signed_size),
                                     price="0", tif="ioc", reduce_only=True))
            list_positions_cached(force=True)
            return True
        except Exception as e:
            if i == ORDER_RETRIES - 1: print(f"  ⚠️ partial: {e}")
            time.sleep(0.3 * (i + 1))
    return False

def cancel_price_orders(contract):
    try:
        for o in futures_api.list_price_triggered_orders("usdt", status="open"):
            init = getattr(o, "initial", None)
            if getattr(init, "contract", None) == contract:
                try: futures_api.cancel_price_triggered_order("usdt", o.id)
                except: pass
    except Exception as e:
        print(f"  ⚠️ cancel: {e}")

_sl_check_cache = {"ts": 0, "contracts": set()}

def _get_active_trigger_contracts():
    now = time.time()
    if now - _sl_check_cache["ts"] < 30:
        return _sl_check_cache["contracts"]
    try:
        orders = futures_api.list_price_triggered_orders("usdt", status="open")
        contracts = set()
        for o in orders:
            init = getattr(o, "initial", None)
            c = getattr(init, "contract", None)
            if c: contracts.add(c)
        _sl_check_cache["ts"] = now
        _sl_check_cache["contracts"] = contracts
        return contracts
    except:
        return _sl_check_cache["contracts"]

def has_active_sl(contract):
    return contract in _get_active_trigger_contracts()

def place_sl_tp(contract, side, sl, tp, entry,
                expiration_secs=SL_TP_EXPIRATION_SECS, place_tp=True):
    tick = get_contract_specs(contract)["order_price_round"]
    sl, tp, entry = round_to_tick(sl, tick), round_to_tick(tp, tick), float(entry)
    if side == "long":
        if sl >= entry: sl = round_to_tick(entry - max(tick, entry * 0.001), tick)
        if place_tp and tp <= entry:
            tp = round_to_tick(entry + max(tick, entry * 0.001), tick)
            if tp <= entry: place_tp = False
    else:
        if sl <= entry: sl = round_to_tick(entry + max(tick, entry * 0.001), tick)
        if place_tp and tp >= entry:
            tp = round_to_tick(entry - max(tick, entry * 0.001), tick)
            if tp >= entry: place_tp = False
    auto = "close_long" if side == "long" else "close_short"
    otype = "close-long-position" if side == "long" else "close-short-position"
    items = [("SL", sl, 2 if side == "long" else 1)]
    if place_tp:
        items.append(("TP", tp, 1 if side == "long" else 2))
    for kind, price, rule in items:
        try:
            futures_api.create_price_triggered_order("usdt", FuturesPriceTriggeredOrder(
                initial=FuturesInitialOrder(contract=contract, size=0, price="0",
                                            tif="ioc", reduce_only=True, close=True,
                                            auto_size=auto),
                trigger=FuturesPriceTrigger(strategy_type=0, price_type=0,
                                            price=f"{price:.10f}",
                                            rule=rule, expiration=expiration_secs),
                order_type=otype))
            print(f"  🧪 {kind} {contract} @ {price:.6f}")
        except Exception as e:
            print(f"  ⚠️ {kind}: {e}")

def wait_position(contract, tries=8, delay=0.25):
    for _ in range(tries):
        p = get_position_info(contract)
        if p and p.get("entry_price"): return p
        time.sleep(delay)
    return get_position_info(contract)

# ============================================================
# STATS
# ============================================================
def record_trade(strategy, symbol, side, entry, exit_px, pnl, reason,
                 sl_price=0.0, tp_price=0.0, size=0, entry_ts=0,
                 contract="", strat_tag=""):
    stats = load_json(STRATEGY_STATS_FILE) or {}
    if strategy not in stats:
        stats[strategy] = {"trades": 0, "wins": 0, "losses": 0, "pnl": 0.0,
                           "gross_win": 0.0, "gross_loss": 0.0,
                           "best": 0.0, "worst": 0.0, "history": []}
    s = stats[strategy]
    s["trades"] = s.get("trades", 0) + 1
    s["pnl"]    = s.get("pnl", 0.0) + pnl
    if pnl > 0:
        s["wins"] = s.get("wins", 0) + 1
        s["gross_win"] = s.get("gross_win", 0.0) + pnl
    else:
        s["losses"] = s.get("losses", 0) + 1
        s["gross_loss"] = s.get("gross_loss", 0.0) + pnl
    s["best"] = max(s.get("best", 0.0), pnl)
    s["worst"] = min(s.get("worst", 0.0), pnl)
    s["history"].append({
        "symbol": symbol, "side": side, "entry": entry, "exit": exit_px,
        "pnl": pnl, "reason": str(reason)[:200],
        "time": datetime.now(timezone.utc).isoformat(),
        "sl": sl_price, "tp": tp_price, "size": size,
        "entry_ts": entry_ts, "contract": contract, "tag": strat_tag,
    })
    s["history"] = s["history"][-200:]
    save_json(STRATEGY_STATS_FILE, stats)

def today_realized_pnl():
    stats = load_json(STRATEGY_STATS_FILE) or {}
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    total = 0.0
    for s in stats.values():
        for t in s.get("history", []):
            if str(t.get("time", "")).startswith(today):
                total += float(t.get("pnl") or 0)
    return total

def check_closed_positions():
    state = load_json(STATE_FILE)
    if not state: return
    posmap = {p.contract: int(p.size) for p in list_positions_cached(force=True)}
    rm = []
    for contract, val in list(state.items()):
        if contract in posmap and posmap[contract] != 0: continue
        key, entry_ts, entry, *_ = parse_state(val)
        parts = key.split("|")
        strat_tag = parts[2] if len(parts) > 2 else ""
        group     = get_strategy_group(strat_tag)
        symbol    = parts[0] if parts else contract
        meta = get_position_meta(contract) or {}

        pnl, exit_px, side = 0.0, 0.0, "?"
        has_data = False
        try:
            closes = futures_api.list_position_close("usdt", contract=contract, limit=20)
            if closes:
                has_data = True
                pnl = sum(float(c.pnl) for c in closes)
                exit_px = float(getattr(closes[0], "fill_price", 0) or 0)
                csz = getattr(closes[0], "size", None)
                if csz is not None: side = "LONG" if int(csz) > 0 else "SHORT"
        except Exception as e:
            print(f"  ⚠️ close fetch {contract}: {e}")

        if not has_data:
            print(f"  ⚠️ no close data for {contract} — cleanup, no stats")
            clear_position_meta(contract)
            rm.append(contract)
            continue

        record_trade(group, symbol, side, entry, exit_px, pnl, "SL_TP_auto",
                     sl_price=meta.get("sl", 0.0), tp_price=meta.get("tp", 0.0),
                     size=meta.get("size", 0), entry_ts=entry_ts,
                     contract=contract, strat_tag=meta.get("strat_tag", strat_tag))
        clear_position_meta(contract)
        rm.append(contract)
    for c in rm: del state[c]
    if rm: save_json(STATE_FILE, state)

# ============================================================
# TELEGRAM REPORTS
# ============================================================
def send_entry_signal(symbol, tf, side, entry, sl, tp, size,
                      tag, group, strat, score=None):
    emoji = "🟢" if side == "LONG" else "🔴"
    arrow = "📈" if side == "LONG" else "📉"
    lines = [
        f"{emoji} <b>NEW ENTRY</b> — <code>{tg_esc(symbol)}</code>",
        f"  📊 TF: <b>{tf}</b>  |  🏷 <code>{tg_esc(tag)}</code>  [{group}]",
        f"  {arrow} <b>{side}</b>  |  Size: <b>{size}</b>",
        f"  💰 Entry: <code>{entry:.6f}</code>",
        f"  🛡 SL: <code>{sl:.6f}</code>  |  🎯 TP: "
        + (f"<code>{tp:.6f}</code>" if tp > 0 else "<i>dynamic (trail)</i>"),
    ]
    if score is not None:
        lines.append(f"  ⭐ Score: <b>{score:.0f}/100</b>")
    lines.append(f"  🧪 <i>TESTNET</i>")
    send_telegram("\n".join(lines), dedup_key=f"entry|{symbol}|{tf}|{side}")

def send_positions_report():
    try: positions = list_positions_cached(force=True)
    except: return
    active = [p for p in positions if int(p.size) != 0]
    if not active:
        send_telegram("📭 <b>No open positions</b>", dedup_key="pos|empty"); return
    meta_all = load_json(POSITION_META_FILE) or {}
    state    = load_json(STATE_FILE) or {}
    now_ms   = int(time.time() * 1000)
    total_pnl = 0.0
    def sort_key(p):
        m = meta_all.get(p.contract, {})
        return (m.get("group", "ZZZ"), p.contract)
    lines = [f"📊 <b>Open Positions ({len(active)})</b>"]
    for p in sorted(active, key=sort_key):
        sz = int(p.size); side = "LONG" if sz > 0 else "SHORT"
        entry = float(p.entry_price); mark = float(p.mark_price)
        pnl = float(p.unrealised_pnl); total_pnl += pnl
        meta = meta_all.get(p.contract, {})
        if not meta and p.contract in state:
            key, entry_ts_s, eprice_s, ssize, *_ = parse_state(state[p.contract])
            parts = key.split("|")
            meta = {"strat_tag": parts[2] if len(parts) > 2 else "?",
                    "group": get_strategy_group(parts[2]) if len(parts) > 2 else "?",
                    "symbol": parts[0] if parts else p.contract,
                    "tf": parts[1] if len(parts) > 1 else "?",
                    "opened_ts": entry_ts_s, "entry_price": eprice_s}
        tag = meta.get("strat_tag", "?"); grp = meta.get("group", "?")
        sl = float(meta.get("sl", 0.0) or 0.0); tp = float(meta.get("tp", 0.0) or 0.0)
        opened = int(meta.get("opened_ts", 0) or 0)
        if not opened and getattr(p, "open_time", None):
            ot = int(p.open_time); opened = ot * 1000 if ot < 1e12 else ot
        age_h = (now_ms - opened) / 3_600_000.0 if opened else 0.0
        r_mult = 0.0
        if sl > 0 and entry > 0:
            sl_dist = abs(entry - sl)
            if sl_dist > 0:
                r_mult = ((mark - entry) / sl_dist) if side == "LONG" else ((entry - mark) / sl_dist)
        pct = ((mark - entry) / entry * 100) if side == "LONG" else ((entry - mark) / entry * 100)
        sl_str = f"{sl:.6f}" if sl > 0 else "N/A"
        tp_str = f"{tp:.6f}" if tp > 0 else "N/A (dynamic)"
        sc_val = meta.get("score")
        sc_str = f"  ⭐ Score: <b>{sc_val:.0f}</b>\n" if sc_val is not None else ""
        lines.append(
            f"\n{'🟢' if side=='LONG' else '🔴'} <b>{tg_esc(p.contract)}</b> {side}\n"
            f"  🏷 <code>{tg_esc(tag)}</code> [{grp}] {meta.get('tf','?')}\n"
            f"{sc_str}"
            f"  📦 {abs(sz)} | ⏱ {age_h:.1f}h | R={r_mult:+.2f}\n"
            f"  Entry: {entry:.6f} | Mark: {mark:.6f}\n"
            f"  🛡 SL: {sl_str} | 🎯 TP: {tp_str}\n"
            f"  PnL: {'✅' if pnl>=0 else '❌'} {pnl:+.4f} ({pct:+.2f}%)")
    lines.append(f"\n💰 <b>Total unrealized: {total_pnl:+.4f} USDT</b>")
    send_telegram("\n".join(lines), dedup_key=f"pos|{len(active)}")

def send_strategy_stats():
    stats = load_json(STRATEGY_STATS_FILE) or {}
    if not stats:
        send_telegram("📊 <b>No closed trades yet</b>"); return
    lines = ["📊 <b>Per-Strategy Performance</b>"]
    g_trades = g_wins = g_losses = 0; g_pnl = 0.0; g_gwin = 0.0; g_gloss = 0.0
    for strat in STRATEGY_GROUPS:
        s = stats.get(strat)
        if not s or s.get("trades", 0) == 0: continue
        trades = s["trades"]; wins = s.get("wins", 0); losses = s.get("losses", 0)
        pnl = s.get("pnl", 0.0); wr = wins / trades * 100 if trades else 0
        gross_win = s.get("gross_win", 0.0); gross_loss = s.get("gross_loss", 0.0)
        avg_win = gross_win / wins if wins else 0.0
        avg_loss = gross_loss / losses if losses else 0.0
        pf = abs(gross_win / gross_loss) if gross_loss != 0 else float("inf")
        pf_str = f"{pf:.2f}" if pf != float("inf") else "∞"
        best = s.get("best", 0.0); worst = s.get("worst", 0.0)
        reason_counts = {}
        for h in s.get("history", []):
            r = str(h.get("reason", "?")).split("(")[0].split(" ")[0][:22]
            reason_counts[r] = reason_counts.get(r, 0) + 1
        top = sorted(reason_counts.items(), key=lambda x: -x[1])[:4]
        reasons_str = " | ".join(f"{r}:{c}" for r, c in top) if top else "—"
        lines.append(
            f"\n<b>{strat}</b>\n"
            f"  Trades: {trades} | ✅ {wins} | ❌ {losses} | WR: {wr:.1f}%\n"
            f"  💰 PnL: {pnl:+.4f} USDT\n"
            f"  Avg win: {avg_win:+.4f} | Avg loss: {avg_loss:+.4f}\n"
            f"  Best: {best:+.4f} | Worst: {worst:+.4f} | PF: {pf_str}\n"
            f"  Exits: {reasons_str}")
        g_trades += trades; g_wins += wins; g_losses += losses
        g_pnl += pnl; g_gwin += gross_win; g_gloss += gross_loss
    if g_trades > 0:
        g_wr = g_wins / g_trades * 100
        g_pf = abs(g_gwin / g_gloss) if g_gloss != 0 else float("inf")
        g_pf_str = f"{g_pf:.2f}" if g_pf != float("inf") else "∞"
        lines.append(
            f"\n━━━━━━━━━━━━━━━━━━━━\n"
            f"<b>GRAND TOTAL</b>\n"
            f"  Trades: {g_trades} | ✅ {g_wins} | ❌ {g_losses}\n"
            f"  WR: {g_wr:.1f}% | PnL: {g_pnl:+.4f} USDT\n"
            f"  PF: {g_pf_str}")
    lines.append("\n🧪 <i>TESTNET</i>")
    send_telegram("\n".join(lines))

# ============================================================
# ACCOUNT
# ============================================================
def refresh_account():
    global _account_ok
    try:
        acc = futures_api.list_futures_accounts("usdt")
        eq = float(acc.total) if hasattr(acc, "total") else float(acc.total_balance)
        av = float(acc.available) if hasattr(acc, "available") else float(acc.available_balance)
        _equity_cache["usdt"] = eq
        _available_cache["usdt"] = av
        _account_ok = True
        return eq, av
    except Exception as e:
        print(f"  ⚠️ account: {e}")
        _account_ok = False
        return 0.0, 0.0

# ============================================================
# PROCESS CONFIG
# ============================================================
_processed_contracts_this_cycle = set()

def process_config(cfg):
    if not _account_ok: return
    symbol, tf = cfg["symbol"], cfg["timeframe"]
    contract = resolve_contract(symbol)
    if not contract: return
    _processed_contracts_this_cycle.add(contract)
    df = fetch_candles(contract, tf, 400)
    if df is None or len(df) < MIN_BARS: return

    state, cooldown = load_json(STATE_FILE), load_json(COOLDOWN_FILE)
    pos = get_position_info(contract)
    cur = pos["size"] if pos else 0

    strat = cfg["entry_strategy"]
    if strat == "VESPA": tag = "VESPA_HMA"
    elif strat == "FILTER":
        tag = f"FILTER_{cfg['entry_params'].get('filter_type')}_{cfg['entry_params'].get('sens','')}"
    elif strat == "PORTFOLIO":
        tag = f"PORTFOLIO_{'_'.join(cfg['entry_params'].get('entry_filters', []))}"
    elif strat == "V17":
        tag = f"V17_{cfg['entry_params'].get('sub_strategy','?')}"
    elif strat == "SCORE_ST":
        tag = f"SCORE_ST_{cfg['entry_params'].get('mode','PROD')}"
    elif strat == "P3_SAFE8":
        tag = "P3_SAFE8"
    else:
        f = cfg.get("entry_filter_type", "NONE")
        tag = f"{strat}+{f}" if f != "NONE" else strat
    group = get_strategy_group(tag)
    my_key = f"{symbol}|{tf}|{tag}"

    cd_h = get_cooldown_hours(group, tf)
    if contract in cooldown and time.time() - cooldown[contract] < cd_h * 3600:
        return

    # ENTRY
    if cur == 0:
        if contract in state:
            set_cooldown(contract)
            del state[contract]; save_json(STATE_FILE, state)
            print(f"  🧊 cleanup+cooldown {contract}")
            return

        score_val = None
        if strat == "V17":
            ep = dict(cfg["entry_params"]); ep["_btc_df"] = get_btc_daily()
            raw = get_v17_entry_signal(df, ep, ep["_btc_df"])
            sig = int(raw[-1]) if len(raw) else 0
        elif strat == "SCORE_ST":
            sig, score_val = get_score_signal(df, contract, tf,
                                               cfg["entry_params"], SCORE_ST_PROFILE)
        elif strat == "P3_SAFE8":
            sig, score_val = get_score_signal(df, contract, tf,
                                               cfg["entry_params"], P3_PROFILE)
        else:
            sig = get_last_signal(df, strat, cfg["entry_params"],
                                  cfg.get("entry_filter_type", "NONE"),
                                  cfg.get("entry_filter_period", 0))
        if sig == 0: return

        if TREND_ENTRY_EMA_FILTER and group in TREND_GROUPS and \
           group not in ("V17", "SCORE_ST", "P3_SAFE8"):
            e200 = float(ema(df["close"], 200).iloc[-1])
            px = float(df["close"].iloc[-1])
            if sig == 1 and px < e200: return
            if sig == -1 and px > e200: return

        if strat in RSI_BLOCK_STRATS:
            rnow = float(rsi(df["close"], 14).iloc[-1])
            if sig == 1 and rnow >= RSI_LONG_BLOCK: return
            if sig == -1 and rnow <= RSI_SHORT_BLOCK: return

        if strat in ("SCORE_ST", "P3_SAFE8"):
            _atr_s = atr(df, 14)
            atr_v  = float(_atr_s.iloc[-1])
            sl_m   = float(cfg.get("atr_mult_sl", 2.5))
            tp_m   = float(cfg.get("atr_mult_tp", 5.5))
            apct   = atr_percentile(_atr_s, 100)
        else:
            sl_m, tp_m, atr_v, apct = adaptive_sl_tp_mult(
                df, cfg.get("atr_mult_sl", ATR_MULT_SL_BASE),
                cfg.get("atr_mult_tp", ATR_MULT_TP_BASE))

        price = float(df["close"].iloc[-1])
        if atr_v <= 0 or price <= 0: return
        sl_dist, tp_dist = atr_v * sl_m, atr_v * tp_m

        equity = _equity_cache.get("usdt", 0.0)
        if equity <= 0: return
        if strat in ("V17", "SCORE_ST", "P3_SAFE8"):
            risk_pct = RISK_PCT * (cfg["entry_params"].get("weight", 0.1) / 0.1)
        else:
            risk_pct = RISK_PCT
        specs = get_contract_specs(contract)
        mult = specs["quanto_multiplier"]
        raw_size = int((equity * risk_pct) / (mult * sl_dist)) if mult * sl_dist > 0 else 0
        size = max(specs["order_size_min"],
                   min(raw_size, specs["order_size_max"], MAX_CONTRACTS))
        if size <= 0: return

        req = (size * mult * price) / LEVERAGE
        if req > equity * MAX_MARGIN_PCT:
            size = int(size * (equity * MAX_MARGIN_PCT) / req)
            req = (size * mult * price) / LEVERAGE
        if size <= 0: return
        if estimate_open_margin() + req > equity * MAX_TOTAL_MARGIN_PCT: return
        if estimate_symbol_margin(contract) + req > equity * MAX_PER_SYMBOL_PCT: return
        if req > _available_cache.get("usdt", 0): return

        set_leverage(contract, LEVERAGE)
        use_tp = cfg.get("use_tp", True)
        signed = size if sig == 1 else -size
        side = "LONG" if sig == 1 else "SHORT"
        print(f"  {'📈' if sig == 1 else '📉'} {side} {symbol} {tf} [{tag}] "
              f"sz={size} sl={sl_dist:.6f} tp={tp_dist:.6f}"
              + (f" score={score_val:.0f}" if score_val is not None else ""))
        if not place_market_order(contract, signed): return

        p2 = wait_position(contract)
        entry_ts = int(p2["open_time"]) if p2 and p2.get("open_time") else int(time.time() * 1000)
        if entry_ts > 0 and entry_ts < time.time() * 1000 - 7 * 86400 * 1000:
            entry_ts = int(time.time() * 1000)
        fill = float(p2["entry_price"]) if p2 and p2.get("entry_price") else price
        state[contract] = encode_state(my_key, entry_ts, fill, size)
        save_json(STATE_FILE, state)

        if sig == 1:
            sl_price = fill - sl_dist
            tp_price = fill + tp_dist if use_tp else 0.0
            place_sl_tp(contract, "long", sl_price, tp_price, fill, place_tp=use_tp)
        else:
            sl_price = fill + sl_dist
            tp_price = fill - tp_dist if use_tp else 0.0
            place_sl_tp(contract, "short", sl_price, tp_price, fill, place_tp=use_tp)

        save_position_meta(contract, {
            "strat_tag": tag, "group": group, "symbol": symbol, "tf": tf,
            "opened_ts": entry_ts, "entry_price": fill,
            "sl": sl_price, "tp": tp_price, "size": size,
            "score": score_val,
        })

        try:
            send_entry_signal(symbol, tf, side, fill, sl_price, tp_price,
                              size, tag, group, strat, score_val)
        except Exception as _e:
            print(f"  [TG entry] {_e}")
        return

    # EXIT
    if cur != 0 and contract in state:
        try:
            manage_open_position(contract, cfg, df, state, cur)
        except Exception as e:
            print(f"  ⚠️ manage {contract}: {e}")

# ============================================================
# MANAGE OPEN POSITION
# ============================================================
def _close_and_cool(contract, reason):
    print(f"  🚪 EXIT {contract}: {reason}")
    close_position_market(contract)
    cancel_price_orders(contract)
    set_cooldown(contract)

def manage_open_position(contract, cfg, df, state, cur):
    key, entry_ts, entry_px, size, mfe_R, scaled_str, be_set = parse_state(state[contract])
    parts = key.split("|")
    symbol = parts[0] if parts else contract
    tf     = parts[1] if len(parts) > 1 else cfg.get("timeframe", "1h")
    tag    = parts[2] if len(parts) > 2 else cfg["entry_strategy"]
    group  = get_strategy_group(tag)

    since_idx = find_since_idx(df, entry_ts)
    atr_s = atr(df, 14)
    btc_df = get_btc_daily()

    scaled_set_ = scaled_set(scaled_str)
    long = cur > 0

    meta = get_position_meta(contract) or {}
    sl_price = meta.get("sl", 0.0)
    if sl_price > 0 and not has_active_sl(contract):
        side = "long" if long else "short"
        tp_keep = meta.get("tp", 0.0)
        place_sl_tp(contract, side, sl_price, tp_keep, entry_px, place_tp=(tp_keep > 0))
        print(f"  🔄 SL re-armed {contract} @ {sl_price:.6f}")

    max_hold_h = get_max_holding_hours(group, tf)
    age_h = (time.time() * 1000 - entry_ts) / 3.6e6 if entry_ts else 0.0
    if age_h >= max_hold_h:
        _close_and_cool(contract, f"max_hold {age_h:.1f}h")
        return

    res = exit_engine_v6_high_conf(
        df, cur, entry_px, entry_ts, since_idx, tf=tf, group=group,
        atr_s=atr_s, scaled=scaled_set_, be_set=be_set,
        mfe_state=mfe_R, contract=contract, btc_df=btc_df)

    if res is None: return

    if isinstance(res, str):
        _close_and_cool(contract, res)
        return

    action = res.get("action")
    if action == "hold":
        new_mfe = res.get("mfe", mfe_R)
        if new_mfe != mfe_R:
            state[contract] = encode_state(key, entry_ts, entry_px, size,
                                            new_mfe, scaled_str, be_set)
            save_json(STATE_FILE, state)
        return

    if action == "move_sl":
        new_sl = res["new_sl"]
        side = "long" if long else "short"
        tp_keep = meta.get("tp", 0.0)
        cancel_price_orders(contract)
        place_sl_tp(contract, side, new_sl, tp_keep, entry_px, place_tp=(tp_keep > 0))
        state[contract] = encode_state(key, entry_ts, entry_px, size,
                                        res.get("mfe", mfe_R), scaled_str, True)
        save_json(STATE_FILE, state)
        meta["sl"] = new_sl
        save_position_meta(contract, meta)
        print(f"  🔧 SL moved {contract} → {new_sl:.6f} ({res.get('tag','')})")
        return

    if action == "scale":
        portion = float(res.get("portion", 0.0))
        if portion <= 0: return
        reduce_sz = int(round(size * portion))
        if reduce_sz <= 0: return
        signed_reduce = -reduce_sz if long else reduce_sz
        if place_reduce_only(contract, signed_reduce):
            new_size = size - reduce_sz
            tag_s = res.get("tag", "scale")
            new_scaled = scaled_join(scaled_set_ | {tag_s})
            if new_size <= 0:
                _close_and_cool(contract, f"scale_{tag_s}_full")
            else:
                state[contract] = encode_state(key, entry_ts, entry_px, new_size,
                                                res.get("mfe", mfe_R), new_scaled, be_set)
                save_json(STATE_FILE, state)
            print(f"  ✂️ SCALE {contract} {portion*100:.0f}% ({tag_s}) R={res.get('R','?')}")
        return

# ============================================================
# ORPHAN MANAGEMENT
# ============================================================
def manage_orphan_positions():
    state = load_json(STATE_FILE)
    if not state: return
    positions = list_positions_cached(force=True)
    for p in positions:
        if int(p.size) == 0: continue
        if p.contract in _processed_contracts_this_cycle: continue
        if p.contract not in state: continue
        cur = int(p.size)
        key, entry_ts, entry_px, size, mfe_R, scaled_str, be_set = parse_state(state[p.contract])
        parts = key.split("|")
        tf = parts[1] if len(parts) > 1 else "1h"
        tag = parts[2] if len(parts) > 2 else "UNKNOWN"
        df = fetch_candles(p.contract, tf, 400)
        if df is None or len(df) < MIN_BARS: continue
        try:
            cfg_dummy = {"entry_strategy": tag.split("+")[0] if "+" in tag else tag,
                         "timeframe": tf}
            manage_open_position(p.contract, cfg_dummy, df, state, cur)
        except Exception as e:
            print(f"  ⚠️ orphan {p.contract}: {e}")

# ============================================================
# MAIN LOOP
# ============================================================
def main():
    global _processed_contracts_this_cycle
    cycle = 0
    last_report_ts = 0
    REPORT_INTERVAL = 3600

    print("\n" + "=" * 75)
    print(f"🚀 Starting — static: {len(STATIC_CONFIGS)} + P3 dynamic")
    print("=" * 75)

    while True:
        cycle += 1
        t0 = time.time()
        _processed_contracts_this_cycle = set()
        print(f"\n{'─' * 75}")
        print(f"  [{datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')} UTC] Cycle #{cycle}")
        print(f"{'─' * 75}")

        eq, av = refresh_account()
        if not _account_ok:
            print("  ❌ Account not OK — sleep 30s")
            time.sleep(30); continue
        print(f"  💰 Equity=${eq:.2f} | Available=${av:.2f}")

        try: check_closed_positions()
        except Exception as e: print(f"  ⚠️ closed_check: {e}")

        pnl_today = today_realized_pnl()
        if pnl_today <= -eq * DAILY_LOSS_PCT:
            print(f"  🛑 DAILY LOSS: {pnl_today:.2f} → pause 1h")
            send_telegram(f"🛑 <b>Daily loss limit</b>\nPnL today: {pnl_today:+.4f}\nPausing 1h")
            time.sleep(3600); continue

        p3_configs = build_p3_configs()
        all_configs = STATIC_CONFIGS + p3_configs
        print(f"  📋 Configs: {len(all_configs)} (P3={len(p3_configs)})")

        n_entry = 0
        for cfg in all_configs:
            try:
                before = len(load_json(STATE_FILE) or {})
                process_config(cfg)
                after = len(load_json(STATE_FILE) or {})
                if after > before: n_entry += 1
            except Exception as e:
                if "STOP" not in str(e):
                    pass

        try: manage_orphan_positions()
        except Exception as e: print(f"  ⚠️ orphan pass: {e}")

        positions = list_positions_cached(force=True)
        active = [p for p in positions if int(p.size) != 0]
        print(f"  📊 Open: {len(active)} | New: {n_entry}")

        now = time.time()
        if now - last_report_ts > REPORT_INTERVAL and active:
            try: send_positions_report()
            except Exception as e: print(f"  [TG pos] {e}")
            last_report_ts = now

        if cycle % 10 == 0:
            h = _api_health
            if h["429_count"] > 0 or h["consecutive_errors"] > 0:
                print(f"  🩺 API: 429={h['429_count']} err={h['consecutive_errors']} "
                      f"backoff={max(0, h['backoff_until'] - time.time()):.0f}s")

        elapsed = time.time() - t0
        sleep_t = max(20, 60 - elapsed)
        print(f"  ⏳ {elapsed:.1f}s → sleep {sleep_t:.0f}s")
        time.sleep(sleep_t)

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n⏹ Stopped")
        try: send_strategy_stats()
        except: pass
