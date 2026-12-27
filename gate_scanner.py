#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Gate.io Futures TestNet Scanner — 5 STRATEGIES + DYNAMIC EXIT v3
================================================================
1) ORIGINAL   - Supertrend / QQE / MACD / MA Cross
2) VESPA_HMA
3) FILTER     - ATR_ST / ATR_RSI / ATR_ADX
4) PORTFOLIO  - v5.1v
5) V17        - BTC regime + weekly + ATR trail
+ Dynamic Exit v3 (score / regime / MFE / chandelier / scale / BE)
"""

import os, sys, json, time, requests
import numpy as np
import pandas as pd
from datetime import datetime, timezone
from gate_api import ApiClient, Configuration, FuturesApi
from gate_api.models import FuturesOrder, FuturesPriceTriggeredOrder, FuturesInitialOrder, FuturesPriceTrigger

# ============================================================
# API Keys
# ============================================================
API_KEY    = "b37ed23f61f92662e11ba8b247adfb3b"
API_SECRET = "39395a011e7d170e4b955c3060692ed5bfe3f380cd470717dbbc516b03a73fea"
GATE_HOST  = "https://api-testnet.gateapi.io/api/v4"

TG_TOKEN   = "8601458987:AAEvcxx2ClOTfQIqEp9Ok6TwcvKRaMfIeqo"
TG_CHAT_ID = "254500349"

def send_telegram(text):
    if not TG_TOKEN or not TG_CHAT_ID:
        return
    try:
        requests.post(
            f"https://api.telegram.org/bot{TG_TOKEN}/sendMessage",
            json={"chat_id": TG_CHAT_ID, "text": text, "parse_mode": "HTML", "disable_web_page_preview": True},
            timeout=10,
        )
    except Exception as e:
        print(f"  [TG] Error: {e}")

if "testnet" not in GATE_HOST.lower():
    print("❌ SAFETY: host is not testnet!")
    sys.exit(99)

print("🧪 GATE.IO TESTNET — 5 STRATEGIES + DYNAMIC EXIT v3")

# ============================================================
# PARAMETERS
# ============================================================
RISK_PCT       = 0.02
ATR_MULT_SL    = 2.5
ATR_MULT_TP    = 7.5
MAX_CONTRACTS  = 90_000
LEVERAGE       = 10
STATE_FILE          = "state.json"
COOLDOWN_FILE       = "cooldown.json"
STRATEGY_STATS_FILE = "strategy_stats.json"
COOLDOWN_HOURS = 4
MAX_MARGIN_PCT = 0.20

MAX_HOLDING_HOURS = {
    "15m": 24,
    "30m": 48,
    "1h": 72,
    "4h": 168,
    "1d": 336,
}

STRATEGY_GROUPS = ["ORIGINAL", "VESPA", "FILTER", "PORTFOLIO", "V17"]

# ============================================================
# 1) ORIGINAL CONFIGS
# ============================================================
ORIGINAL_CONFIGS = [
    {"symbol": "ADA/USDT", "timeframe": "1h",
     "entry_strategy": "Supertrend", "entry_params": {"period": 14, "mult": 4.0},
     "entry_filter_type": "VWMA", "entry_filter_period": 100,
     "exit_strategy": "Volume", "exit_params": {"vol_mult": 1.5, "ma_period": 30}},
    {"symbol": "OP/USDT", "timeframe": "1h",
     "entry_strategy": "Supertrend", "entry_params": {"period": 14, "mult": 5.0},
     "entry_filter_type": "TSI", "entry_filter_period": 25,
     "exit_strategy": "QQE", "exit_params": {"rsi_period": 14, "smooth": 7, "factor": 5.0},
     "exit_filter_type": "HMA", "exit_filter_period": 20},
    {"symbol": "COMP/USDT", "timeframe": "1h",
     "entry_strategy": "Supertrend", "entry_params": {"period": 14, "mult": 3.0},
     "entry_filter_type": "VWMA", "entry_filter_period": 100,
     "exit_strategy": "Supertrend", "exit_params": {"period": 14, "mult": 4.0}},
    {"symbol": "BCH/USDT", "timeframe": "1h",
     "entry_strategy": "QQE", "entry_params": {"rsi_period": 14, "smooth": 7, "factor": 5.0},
     "entry_filter_type": "VWMA", "entry_filter_period": 14,
     "exit_strategy": "Supertrend", "exit_params": {"period": 14, "mult": 3.0},
     "exit_filter_type": "TSI", "exit_filter_period": 25},
    {"symbol": "LINK/USDT", "timeframe": "1h",
     "entry_strategy": "DEMA_CROSS", "entry_params": {"fast": 8, "slow": 21},
     "exit_strategy": "TMA_CROSS", "exit_params": {"fast": 6, "slow": 19}},
    {"symbol": "SOL/USDT", "timeframe": "1h",
     "entry_strategy": "Supertrend", "entry_params": {"period": 14, "mult": 3.0},
     "entry_filter_type": "VWMA", "entry_filter_period": 50,
     "exit_strategy": "Supertrend", "exit_params": {"period": 20, "mult": 5.0}},
    {"symbol": "DOGE/USDT", "timeframe": "1h",
     "entry_strategy": "TMA_CROSS", "entry_params": {"fast": 2, "slow": 5},
     "entry_filter_type": "VWMA", "entry_filter_period": 7,
     "exit_strategy": "TMA_CROSS", "exit_params": {"fast": 8, "slow": 21}},
    {"symbol": "AVAX/USDT", "timeframe": "1h",
     "entry_strategy": "Supertrend", "entry_params": {"period": 14, "mult": 3.0},
     "entry_filter_type": "TSI", "entry_filter_period": 25,
     "exit_strategy": "Supertrend", "exit_params": {"period": 20, "mult": 5.0}},
    {"symbol": "NEAR/USDT", "timeframe": "30m",
     "entry_strategy": "Supertrend", "entry_params": {"period": 14, "mult": 4.0},
     "entry_filter_type": "VWMA", "entry_filter_period": 100,
     "exit_strategy": "Supertrend", "exit_params": {"period": 14, "mult": 3.0}},
]

# ============================================================
# 2) VESPA_HMA CONFIGS
# ============================================================
VESPA_CONFIGS = [
    {"symbol": "FET/USDT",  "timeframe": "4h", "entry_strategy": "VESPA",
     "entry_params": {"vlen": 16, "vsm": 8, "fast": 13, "slow": 36, "thr": 0.028},
     "exit_strategy": "VESPA", "exit_params": {"vlen": 16, "vsm": 8, "fast": 13, "slow": 36, "thr": 0.028}},
    {"symbol": "INJ/USDT",  "timeframe": "4h", "entry_strategy": "VESPA",
     "entry_params": {"vlen": 16, "vsm": 8, "fast": 20, "slow": 50, "thr": 0.028},
     "exit_strategy": "VESPA", "exit_params": {"vlen": 16, "vsm": 8, "fast": 20, "slow": 50, "thr": 0.028}},
    {"symbol": "AVAX/USDT", "timeframe": "4h", "entry_strategy": "VESPA",
     "entry_params": {"vlen": 30, "vsm": 12, "fast": 13, "slow": 36, "thr": 0.028},
     "exit_strategy": "VESPA", "exit_params": {"vlen": 30, "vsm": 12, "fast": 13, "slow": 36, "thr": 0.028}},
    {"symbol": "ADA/USDT",  "timeframe": "4h", "entry_strategy": "VESPA",
     "entry_params": {"vlen": 16, "vsm": 8, "fast": 20, "slow": 50, "thr": 0.028},
     "exit_strategy": "VESPA", "exit_params": {"vlen": 16, "vsm": 8, "fast": 20, "slow": 50, "thr": 0.028}},
    {"symbol": "BCH/USDT",  "timeframe": "4h", "entry_strategy": "VESPA",
     "entry_params": {"vlen": 20, "vsm": 12, "fast": 18, "slow": 45, "thr": 0.028},
     "exit_strategy": "VESPA", "exit_params": {"vlen": 20, "vsm": 12, "fast": 18, "slow": 45, "thr": 0.028}},
    {"symbol": "ETH/USDT",  "timeframe": "4h", "entry_strategy": "VESPA",
     "entry_params": {"vlen": 40, "vsm": 12, "fast": 13, "slow": 36, "thr": 0.028},
     "exit_strategy": "VESPA", "exit_params": {"vlen": 40, "vsm": 12, "fast": 13, "slow": 36, "thr": 0.028}},
]

# ============================================================
# 3) FILTER CONFIGS
# ============================================================
FILTER_CONFIGS = [
    {"symbol": "BCH/USDT", "timeframe": "4h", "entry_strategy": "FILTER",
     "entry_params": {"filter_type": "ATR_ST", "atr_period": 10, "st_mult": 2.0, "atr_filter": 1.0, "sens": "NS"},
     "exit_strategy": "FILTER", "exit_params": {"filter_type": "ATR_ST", "atr_period": 10, "st_mult": 2.0, "atr_filter": 1.0, "sens": "NS"}},
    {"symbol": "COMP/USDT", "timeframe": "4h", "entry_strategy": "FILTER",
     "entry_params": {"filter_type": "ATR_RSI", "atr_period": 10, "rsi_period": 7, "rsi_ob": 75, "rsi_os": 25, "atr_mult": 1.0, "sens": "NS"},
     "exit_strategy": "FILTER", "exit_params": {"filter_type": "ATR_RSI", "atr_period": 10, "rsi_period": 7, "rsi_ob": 75, "rsi_os": 25, "atr_mult": 1.0, "sens": "NS"}},
    {"symbol": "RUNE/USDT", "timeframe": "4h", "entry_strategy": "FILTER",
     "entry_params": {"filter_type": "ATR_ST", "atr_period": 10, "st_mult": 2.0, "atr_filter": 1.3, "sens": "VVVS"},
     "exit_strategy": "FILTER", "exit_params": {"filter_type": "ATR_ST", "atr_period": 10, "st_mult": 2.0, "atr_filter": 1.3, "sens": "VVVS"}},
    {"symbol": "AAVE/USDT", "timeframe": "4h", "entry_strategy": "FILTER",
     "entry_params": {"filter_type": "ATR_ST", "atr_period": 10, "st_mult": 3.0, "atr_filter": 1.0, "sens": "VVS"},
     "exit_strategy": "FILTER", "exit_params": {"filter_type": "ATR_ST", "atr_period": 10, "st_mult": 3.0, "atr_filter": 1.0, "sens": "VVS"}},
    {"symbol": "UNI/USDT", "timeframe": "4h", "entry_strategy": "FILTER",
     "entry_params": {"filter_type": "ATR_RSI", "atr_period": 14, "rsi_period": 7, "rsi_ob": 65, "rsi_os": 35, "atr_mult": 1.0, "sens": "NS"},
     "exit_strategy": "FILTER", "exit_params": {"filter_type": "ATR_RSI", "atr_period": 14, "rsi_period": 7, "rsi_ob": 65, "rsi_os": 35, "atr_mult": 1.0, "sens": "NS"}},
    {"symbol": "IMX/USDT", "timeframe": "4h", "entry_strategy": "FILTER",
     "entry_params": {"filter_type": "ATR_RSI", "atr_period": 10, "rsi_period": 14, "rsi_ob": 75, "rsi_os": 25, "atr_mult": 1.0, "sens": "NS"},
     "exit_strategy": "FILTER", "exit_params": {"filter_type": "ATR_RSI", "atr_period": 10, "rsi_period": 14, "rsi_ob": 75, "rsi_os": 25, "atr_mult": 1.0, "sens": "NS"}},
    {"symbol": "SNX/USDT", "timeframe": "4h", "entry_strategy": "FILTER",
     "entry_params": {"filter_type": "ATR_RSI", "atr_period": 10, "rsi_period": 7, "rsi_ob": 65, "rsi_os": 35, "atr_mult": 1.0, "sens": "NS"},
     "exit_strategy": "FILTER", "exit_params": {"filter_type": "ATR_RSI", "atr_period": 10, "rsi_period": 7, "rsi_ob": 65, "rsi_os": 35, "atr_mult": 1.0, "sens": "NS"}},
    {"symbol": "DOGE/USDT", "timeframe": "4h", "entry_strategy": "FILTER",
     "entry_params": {"filter_type": "ATR_ST", "atr_period": 14, "st_mult": 3.0, "atr_filter": 0.7, "sens": "VS"},
     "exit_strategy": "FILTER", "exit_params": {"filter_type": "ATR_ST", "atr_period": 14, "st_mult": 3.0, "atr_filter": 0.7, "sens": "VS"}},
    {"symbol": "AVAX/USDT", "timeframe": "4h", "entry_strategy": "FILTER",
     "entry_params": {"filter_type": "ATR_ST", "atr_period": 14, "st_mult": 2.5, "atr_filter": 1.0, "sens": "VS"},
     "exit_strategy": "FILTER", "exit_params": {"filter_type": "ATR_ST", "atr_period": 14, "st_mult": 2.5, "atr_filter": 1.0, "sens": "VS"}},
    {"symbol": "MAGIC/USDT", "timeframe": "4h", "entry_strategy": "FILTER",
     "entry_params": {"filter_type": "ATR_RSI", "atr_period": 10, "rsi_period": 7, "rsi_ob": 75, "rsi_os": 25, "atr_mult": 1.0, "sens": "NS"},
     "exit_strategy": "FILTER", "exit_params": {"filter_type": "ATR_RSI", "atr_period": 10, "rsi_period": 7, "rsi_ob": 75, "rsi_os": 25, "atr_mult": 1.0, "sens": "NS"}},
    {"symbol": "APT/USDT", "timeframe": "4h", "entry_strategy": "FILTER",
     "entry_params": {"filter_type": "ATR_ADX", "atr_period": 10, "adx_period": 20, "adx_thresh": 30, "atr_mult": 1.0, "sens": "VVVVS"},
     "exit_strategy": "FILTER", "exit_params": {"filter_type": "ATR_ADX", "atr_period": 10, "adx_period": 20, "adx_thresh": 30, "atr_mult": 1.0, "sens": "VVVVS"}},
    {"symbol": "NEO/USDT", "timeframe": "4h", "entry_strategy": "FILTER",
     "entry_params": {"filter_type": "ATR_ADX", "atr_period": 10, "adx_period": 14, "adx_thresh": 30, "atr_mult": 1.0, "sens": "VVS"},
     "exit_strategy": "FILTER", "exit_params": {"filter_type": "ATR_ADX", "atr_period": 10, "adx_period": 14, "adx_thresh": 30, "atr_mult": 1.0, "sens": "VVS"}},
    {"symbol": "ETH/USDT", "timeframe": "4h", "entry_strategy": "FILTER",
     "entry_params": {"filter_type": "ATR_ST", "atr_period": 10, "st_mult": 3.0, "atr_filter": 0.7, "sens": "VVVVS"},
     "exit_strategy": "FILTER", "exit_params": {"filter_type": "ATR_ST", "atr_period": 10, "st_mult": 3.0, "atr_filter": 0.7, "sens": "VVVVS"}},
    {"symbol": "SOL/USDT", "timeframe": "4h", "entry_strategy": "FILTER",
     "entry_params": {"filter_type": "ATR_ADX", "atr_period": 10, "adx_period": 14, "adx_thresh": 20, "atr_mult": 1.0, "sens": "VVS"},
     "exit_strategy": "FILTER", "exit_params": {"filter_type": "ATR_ADX", "atr_period": 10, "adx_period": 14, "adx_thresh": 20, "atr_mult": 1.0, "sens": "VVS"}},
    {"symbol": "ENS/USDT", "timeframe": "4h", "entry_strategy": "FILTER",
     "entry_params": {"filter_type": "ATR_ST", "atr_period": 14, "st_mult": 2.0, "atr_filter": 1.0, "sens": "VVS"},
     "exit_strategy": "FILTER", "exit_params": {"filter_type": "ATR_ST", "atr_period": 14, "st_mult": 2.0, "atr_filter": 1.0, "sens": "VVS"}},
    {"symbol": "OP/USDT", "timeframe": "4h", "entry_strategy": "FILTER",
     "entry_params": {"filter_type": "ATR_ST", "atr_period": 14, "st_mult": 2.5, "atr_filter": 0.7, "sens": "VVVVS"},
     "exit_strategy": "FILTER", "exit_params": {"filter_type": "ATR_ST", "atr_period": 14, "st_mult": 2.5, "atr_filter": 0.7, "sens": "VVVVS"}},
    {"symbol": "LINK/USDT", "timeframe": "4h", "entry_strategy": "FILTER",
     "entry_params": {"filter_type": "ATR_ST", "atr_period": 10, "st_mult": 2.0, "atr_filter": 1.0, "sens": "S"},
     "exit_strategy": "FILTER", "exit_params": {"filter_type": "ATR_ST", "atr_period": 10, "st_mult": 2.0, "atr_filter": 1.0, "sens": "S"}},
    {"symbol": "FIL/USDT", "timeframe": "4h", "entry_strategy": "FILTER",
     "entry_params": {"filter_type": "ATR_ADX", "atr_period": 10, "adx_period": 20, "adx_thresh": 30, "atr_mult": 1.0, "sens": "S"},
     "exit_strategy": "FILTER", "exit_params": {"filter_type": "ATR_ADX", "atr_period": 10, "adx_period": 20, "adx_thresh": 30, "atr_mult": 1.0, "sens": "S"}},
]

# ============================================================
# 4) PORTFOLIO CONFIGS
# ============================================================
PORTFOLIO_CONFIGS = [
    {"symbol": "HBAR/USDT", "timeframe": "4h",
     "entry_strategy": "PORTFOLIO",
     "entry_params": {"side": "BOTH", "entry_filters": ("qqe", "macd", "kijun"),
         "filter_params": {"qqe": {"qqe_rsi": 7, "qqe_sf": 1, "qqe_th": 50},
                           "macd": {"macd_fast": 2, "macd_sig": 2, "macd_slow": 8},
                           "kijun": {"kijun_p": 50}}},
     "exit_strategy": "NONE", "exit_params": {},
     "atr_mult_sl": 2.5, "atr_mult_tp": 5.0},
    {"symbol": "FLOKI/USDT", "timeframe": "4h",
     "entry_strategy": "PORTFOLIO",
     "entry_params": {"side": "BOTH", "entry_filters": ("cov", "hma", "kijun"),
         "filter_params": {"cov": {"cov_n": 20},
                           "hma": {"hma_fast": 20, "hma_slow": 50},
                           "kijun": {"kijun_p": 50}}},
     "exit_strategy": "NONE", "exit_params": {},
     "atr_mult_sl": 2.5, "atr_mult_tp": 5.0},
    {"symbol": "SEI/USDT", "timeframe": "4h",
     "entry_strategy": "PORTFOLIO",
     "entry_params": {"side": "BOTH", "entry_filters": ("cov", "hma", "kijun"),
         "filter_params": {"cov": {"cov_n": 20},
                           "hma": {"hma_fast": 20, "hma_slow": 50},
                           "kijun": {"kijun_p": 50}}},
     "exit_strategy": "NONE", "exit_params": {},
     "atr_mult_sl": 2.5, "atr_mult_tp": 5.0},
    {"symbol": "MINA/USDT", "timeframe": "4h",
     "entry_strategy": "PORTFOLIO",
     "entry_params": {"side": "BOTH", "entry_filters": ("cov", "hma", "kijun"),
         "filter_params": {"cov": {"cov_n": 20},
                           "hma": {"hma_fast": 20, "hma_slow": 50},
                           "kijun": {"kijun_p": 50}}},
     "exit_strategy": "NONE", "exit_params": {},
     "atr_mult_sl": 2.5, "atr_mult_tp": 5.0},
    {"symbol": "ETH/USDT", "timeframe": "4h",
     "entry_strategy": "PORTFOLIO",
     "entry_params": {"side": "BOTH", "entry_filters": ("qqe", "hma", "kijun"),
         "filter_params": {"qqe": {"qqe_rsi": 7, "qqe_sf": 1, "qqe_th": 50},
                           "hma": {"hma_fast": 20, "hma_slow": 50},
                           "kijun": {"kijun_p": 50}}},
     "exit_strategy": "NONE", "exit_params": {},
     "atr_mult_sl": 2.5, "atr_mult_tp": 5.0},
]

# ============================================================
# 5) V17 CONFIGS
# ============================================================
V17_CONFIGS = [
    {"symbol": "CRO/USDT",  "timeframe": "1d", "entry_strategy": "V17",
     "entry_params": {"sub_strategy": "Bollinger",
                      "sub_params": {"bb_len": 20, "bb_std": 2.0, "trend_len": 200},
                      "weight": 0.191, "require_btc_regime": True, "require_weekly": True},
     "exit_strategy": "NONE", "exit_params": {},
     "atr_mult_sl": 3.0, "atr_mult_tp": 20.0, "use_tp": False},
    {"symbol": "ELF/USDT",  "timeframe": "1d", "entry_strategy": "V17",
     "entry_params": {"sub_strategy": "Donchian",
                      "sub_params": {"donchian_len": 20, "exit_len": 10, "trend_len": 200},
                      "weight": 0.099, "require_btc_regime": True, "require_weekly": True},
     "exit_strategy": "NONE", "exit_params": {},
     "atr_mult_sl": 3.0, "atr_mult_tp": 20.0, "use_tp": False},
    {"symbol": "LRC/USDT",  "timeframe": "1d", "entry_strategy": "V17",
     "entry_params": {"sub_strategy": "MACD",
                      "sub_params": {"fast": 12, "slow": 26, "signal": 9, "trend_len": 200},
                      "weight": 0.110, "require_btc_regime": True, "require_weekly": True},
     "exit_strategy": "NONE", "exit_params": {},
     "atr_mult_sl": 3.0, "atr_mult_tp": 20.0, "use_tp": False},
    {"symbol": "VET/USDT",  "timeframe": "1d", "entry_strategy": "V17",
     "entry_params": {"sub_strategy": "MACD",
                      "sub_params": {"fast": 12, "slow": 26, "signal": 9, "trend_len": 200},
                      "weight": 0.152, "require_btc_regime": True, "require_weekly": True},
     "exit_strategy": "NONE", "exit_params": {},
     "atr_mult_sl": 3.0, "atr_mult_tp": 20.0, "use_tp": False},
    {"symbol": "GT/USDT",   "timeframe": "1d", "entry_strategy": "V17",
     "entry_params": {"sub_strategy": "Donchian",
                      "sub_params": {"donchian_len": 20, "exit_len": 10, "trend_len": 200},
                      "weight": 0.075, "require_btc_regime": True, "require_weekly": True},
     "exit_strategy": "NONE", "exit_params": {},
     "atr_mult_sl": 3.0, "atr_mult_tp": 20.0, "use_tp": False},
    {"symbol": "BTC/USDT",  "timeframe": "1d", "entry_strategy": "V17",
     "entry_params": {"sub_strategy": "Donchian",
                      "sub_params": {"donchian_len": 20, "exit_len": 10, "trend_len": 200},
                      "weight": 0.048, "require_btc_regime": True, "require_weekly": True},
     "exit_strategy": "NONE", "exit_params": {},
     "atr_mult_sl": 3.0, "atr_mult_tp": 20.0, "use_tp": False},
    {"symbol": "BTT/USDT",  "timeframe": "1d", "entry_strategy": "V17",
     "entry_params": {"sub_strategy": "MACD",
                      "sub_params": {"fast": 12, "slow": 26, "signal": 9, "trend_len": 200},
                      "weight": 0.097, "require_btc_regime": True, "require_weekly": True},
     "exit_strategy": "NONE", "exit_params": {},
     "atr_mult_sl": 3.0, "atr_mult_tp": 20.0, "use_tp": False},
    {"symbol": "BNB/USDT",  "timeframe": "1d", "entry_strategy": "V17",
     "entry_params": {"sub_strategy": "MACD",
                      "sub_params": {"fast": 12, "slow": 26, "signal": 9, "trend_len": 200},
                      "weight": 0.133, "require_btc_regime": True, "require_weekly": True},
     "exit_strategy": "NONE", "exit_params": {},
     "atr_mult_sl": 3.0, "atr_mult_tp": 20.0, "use_tp": False},
    {"symbol": "STX/USDT",  "timeframe": "1d", "entry_strategy": "V17",
     "entry_params": {"sub_strategy": "SmartB&H",
                      "sub_params": {"trend_len": 200},
                      "weight": 0.048, "require_btc_regime": True, "require_weekly": True},
     "exit_strategy": "NONE", "exit_params": {},
     "atr_mult_sl": 3.0, "atr_mult_tp": 20.0, "use_tp": False},
    {"symbol": "ONE/USDT",  "timeframe": "1d", "entry_strategy": "V17",
     "entry_params": {"sub_strategy": "MACD",
                      "sub_params": {"fast": 12, "slow": 26, "signal": 9, "trend_len": 200},
                      "weight": 0.048, "require_btc_regime": True, "require_weekly": True},
     "exit_strategy": "NONE", "exit_params": {},
     "atr_mult_sl": 3.0, "atr_mult_tp": 20.0, "use_tp": False},
]

BEST_CONFIGS = ORIGINAL_CONFIGS + VESPA_CONFIGS + FILTER_CONFIGS + PORTFOLIO_CONFIGS + V17_CONFIGS

# ============================================================
# CLIENT & CACHES
# ============================================================
config = Configuration(key=API_KEY, secret=API_SECRET, host=GATE_HOST)
futures_api = FuturesApi(ApiClient(config))

_contracts_cache = {}
_specs_cache     = {}
_equity_cache    = {}
_available_cache = {}
_candles_cache   = {}
_btc_daily_cache = {"ts": 0, "df": None}

for f in (STATE_FILE, COOLDOWN_FILE, STRATEGY_STATS_FILE):
    if not os.path.exists(f):
        with open(f, "w") as fp:
            json.dump({}, fp)

def load_json(fp):
    try:
        with open(fp) as f:
            return json.load(f)
    except:
        return {}

def save_json(fp, d):
    try:
        with open(fp, "w") as f:
            json.dump(d, f, indent=2)
    except Exception as e:
        print(f"  ⚠️ Save {fp}: {e}")

def get_contracts():
    if "usdt" not in _contracts_cache:
        try:
            _contracts_cache["usdt"] = futures_api.list_futures_contracts("usdt")
        except:
            _contracts_cache["usdt"] = []
    return _contracts_cache["usdt"]

def get_contract_specs(contract):
    if contract in _specs_cache:
        return _specs_cache[contract]
    for c in get_contracts():
        if c.name == contract:
            spec = {
                "quanto_multiplier": float(c.quanto_multiplier),
                "order_size_min": int(c.order_size_min),
                "order_size_max": int(c.order_size_max),
                "order_price_round": float(c.order_price_round) if hasattr(c, "order_price_round") else 0.0001
            }
            _specs_cache[contract] = spec
            return spec
    return {"quanto_multiplier": 1.0, "order_size_min": 1, "order_size_max": MAX_CONTRACTS, "order_price_round": 0.0001}

def round_to_tick(p, t):
    return round(p / t) * t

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
    l = (-d.clip(upper=0)).ewm(alpha=1/p, adjust=False).mean()
    return 100 - 100 / (1 + g / l.replace(0, np.nan))

def ema(s, p): return s.ewm(span=int(p), adjust=False).mean()
def sma(s, p): return s.rolling(int(p)).mean()

def wma(s, p):
    p = int(p)
    w = np.arange(1, p + 1)
    return s.rolling(p).apply(lambda x: np.dot(x, w) / w.sum(), raw=True)

def hma(s, p):
    p = int(p)
    if p < 2: p = 2
    hl = max(p // 2, 1)
    sl = max(1, int(np.sqrt(p)))
    return wma(2 * wma(s, hl) - wma(s, p), sl)

def dema(s, p):
    e1 = ema(s, p)
    return 2 * e1 - ema(e1, p)

def tma(s, p):
    p = int(p)
    h = (p + 1) // 2 if p % 2 else p // 2 + 1
    return s.rolling(h).mean().rolling(h).mean()

def vwma(close, volume, p):
    return (close * volume).rolling(p).sum() / volume.rolling(p).sum()

def supertrend(df, period=10, mult=3.0):
    h, l, c = df["high"].values, df["low"].values, df["close"].values
    a = atr(df, period).values
    hl2 = (h + l) / 2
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
    c = df["close"]
    r = rsi(c, rsi_p)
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
    high, low, close = df['high'], df['low'], df['close']
    plus_dm = high.diff(); minus_dm = -low.diff()
    plus_dm[plus_dm < 0] = 0; minus_dm[minus_dm < 0] = 0
    tr = pd.concat([high - low, (high - close.shift()).abs(), (low - close.shift()).abs()], axis=1).max(axis=1)
    atr_ = tr.rolling(n).mean()
    plus_di = 100 * (plus_dm.rolling(n).mean() / atr_)
    minus_di = 100 * (minus_dm.rolling(n).mean() / atr_)
    dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan)
    return dx.rolling(n).mean()

def _wma_np(a, n):
    w = np.arange(n, 0, -1).astype(float)
    o = np.full(len(a), np.nan)
    if len(a) >= n:
        o[n - 1:] = np.convolve(a, w, 'valid') / w.sum()
    return o

def hma_series(s, n):
    a = s.values.astype(float)
    h = max(int(n / 2), 1); r = max(int(np.sqrt(n)), 1)
    d = 2 * _wma_np(a, h) - _wma_np(a, n)
    o = np.full(len(a), np.nan)
    if len(a) - n + 1 >= r:
        o[n + r - 2:] = np.convolve(d[n - 1:], np.arange(r, 0, -1).astype(float), 'valid') / np.arange(r, 0, -1).sum()
    return pd.Series(o, index=s.index)

def vespa_nv(df, L=20, S=12):
    o, c, h, l, v = df['open'], df['close'], df['high'], df['low'], df['volume'].fillna(1)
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
    oo = ((df['high'] >= df['high'].shift(1)) & (df['low'] <= df['low'].shift(1)) &
          (df['high'].shift(1) >= df['high'].shift(2)) & (df['low'].shift(1) <= df['low'].shift(2)))
    ii = ((df['high'] <= df['high'].shift(1)) & (df['low'] >= df['low'].shift(1)) &
          (df['high'].shift(1) <= df['high'].shift(2)) & (df['low'].shift(1) >= df['low'].shift(2)))
    ioi = ((df['high'] <= df['high'].shift(1)) & (df['low'] >= df['low'].shift(1)) &
           (df['high'].shift(1) >= df['high'].shift(2)) & (df['low'].shift(1) <= df['low'].shift(2)))
    return oo.fillna(False), ii.fillna(False), ioi.fillna(False)

def sniper_signals(df, mild_ob, maj_ob, mild_os, maj_os):
    ap = (df['high'] + df['low'] + df['close']) / 3
    esa = ema(ap, 20)
    d = ema((ap - esa).abs(), 20)
    ci = (ap - esa) / (0.015 * d.replace(0, np.nan))
    wt1 = ema(ci, 30); wt2 = sma(wt1, 2)
    cross = ((wt1 > wt2) & (wt1.shift(1) <= wt2.shift(1))) | ((wt1 < wt2) & (wt1.shift(1) >= wt2.shift(1)))
    long1 = (wt1 < mild_os) & (wt1 > maj_os); short1 = (wt1 > mild_ob) & (wt1 < maj_ob)
    long2 = wt1 < maj_os; short2 = wt1 > maj_ob
    lng = ((long1 & cross) | (long2 & cross)).fillna(False)
    sht = ((short1 & cross) | (short2 & cross)).fillna(False)
    both = lng & sht
    return (lng & ~both), (sht & ~both)

SENS_MAP = {
    'VVVVS': {'mild_ob': 10, 'maj_ob': 25, 'mild_os': -10, 'maj_os': -25},
    'VVVS':  {'mild_ob': 15, 'maj_ob': 32, 'mild_os': -18, 'maj_os': -35},
    'VVS':   {'mild_ob': 20, 'maj_ob': 40, 'mild_os': -28, 'maj_os': -45},
    'VS':    {'mild_ob': 25, 'maj_ob': 48, 'mild_os': -38, 'maj_os': -50},
    'S':     {'mild_ob': 30, 'maj_ob': 55, 'mild_os': -50, 'maj_os': -55},
    'NS':    {'mild_ob': 42, 'maj_ob': 65, 'mild_os': -60, 'maj_os': -68},
}

# ============================================================
# FILTER / PORTFOLIO / V17 / SIGNALS (same as your bot)
# ============================================================
def apply_filter_mask(df, params):
    ftype = params.get("filter_type", "ATR_ST")
    atr_series = atr(df, params.get("atr_period", 14))
    if ftype == "ATR_ST":
        st = supertrend(df, params.get("atr_period", 14), params.get("st_mult", 2.5))
        vol_ok = atr_series >= atr_series.rolling(50).mean() * params.get("atr_filter", 1.0)
        return ((st == 1) & vol_ok).fillna(False), ((st == -1) & vol_ok).fillna(False)
    elif ftype == "ATR_RSI":
        rsi_val = rsi(df["close"], params.get("rsi_period", 14))
        vol_ok = atr_series >= atr_series.rolling(50).mean() * params.get("atr_mult", 1.0)
        return ((rsi_val < params.get("rsi_os", 30)) & vol_ok).fillna(False), \
               ((rsi_val > params.get("rsi_ob", 70)) & vol_ok).fillna(False)
    elif ftype == "ATR_ADX":
        adx_val = adx(df, params.get("adx_period", 14))
        strong = adx_val >= params.get("adx_thresh", 25)
        vol_ok = atr_series >= atr_series.rolling(50).mean() * params.get("atr_mult", 1.0)
        return (strong & vol_ok & (df["close"] > df["close"].shift(1))).fillna(False), \
               (strong & vol_ok & (df["close"] < df["close"].shift(1))).fillna(False)
    return pd.Series(False, index=df.index), pd.Series(False, index=df.index)

def get_filter_signals(df, params):
    sens_name = params.get("sens", "S")
    sens = SENS_MAP.get(sens_name, SENS_MAP["S"])
    long_s, short_s = sniper_signals(df, **sens)
    long_f, short_f = apply_filter_mask(df, params)
    long_final = long_s & long_f; short_final = short_s & short_f
    sig = np.zeros(len(df), dtype=int)
    sig[(long_final & ~long_final.shift(1).fillna(False)).values] = 1
    sig[(short_final & ~short_final.shift(1).fillna(False)).values] = -1
    return sig

def get_portfolio_signals(df, params):
    close = df['close']; close_vals = close.values
    ema200 = ema(close, 200).values
    filters = params.get('entry_filters', ('qqe','macd','kijun'))
    fp = params.get('filter_params', {})
    longs, shorts = [], []
    for fname in filters:
        if fname == 'qqe':
            p = fp.get('qqe', {}); r = rsi(close, p.get('qqe_rsi', 7))
            rma = r.ewm(span=2 * p.get('qqe_sf', 1) - 1, adjust=False).mean()
            hi = float(p.get('qqe_th', 50)); lo = 100.0 - hi
            l = (r > rma) & (r.shift(1) <= rma.shift(1)) & (r > hi)
            s = (r < rma) & (r.shift(1) >= rma.shift(1)) & (r < lo)
        elif fname == 'macd':
            p = fp.get('macd', {})
            m = ema(close, p.get('macd_fast', 2)) - ema(close, p.get('macd_slow', 8))
            sg = m.ewm(span=p.get('macd_sig', 2), adjust=False).mean()
            l = (m > sg) & (m.shift(1) <= sg.shift(1)); s = (m < sg) & (m.shift(1) >= sg.shift(1))
        elif fname == 'kijun':
            p = fp.get('kijun', {})
            k = (df['high'].rolling(p.get('kijun_p', 50)).max() + df['low'].rolling(p.get('kijun_p', 50)).min()) / 2
            l = close > k; s = close < k
        elif fname == 'cov':
            p = fp.get('cov', {}); n = p.get('cov_n', 20)
            ma = close.rolling(n).mean(); sd = close.rolling(n).std()
            cov = sd / (ma + 1e-10); med = cov.rolling(n * 3).median()
            l = cov < med; s = cov >= med
        elif fname == 'hma':
            p = fp.get('hma', {})
            hf = hma(close, p.get('hma_fast', 20)); hs = hma(close, p.get('hma_slow', 50))
            l = hf > hs; s = hf < hs
        elif fname == 'vwap':
            p = fp.get('vwap', {}); period = p.get('vwap_period', 100)
            typ = (df['high'] + df['low'] + df['close']) / 3
            vwap = (typ * df['volume']).rolling(period).sum() / (df['volume'].rolling(period).sum() + 1e-10)
            l = close > vwap; s = close < vwap
        else: continue
        longs.append(l.fillna(False).values); shorts.append(s.fillna(False).values)
    if not longs: return np.zeros(len(df), dtype=int)
    M_L = np.stack(longs, 0); M_S = np.stack(shorts, 0)
    L = M_L.sum(0) >= len(M_L) // 2 + 1
    S = M_S.sum(0) >= len(M_S) // 2 + 1
    with np.errstate(invalid='ignore'):
        L = L & (close_vals > ema200); S = S & (close_vals < ema200)
    side = params.get('side', 'BOTH')
    if side == 'LONG': S[:] = False
    if side == 'SHORT': L[:] = False
    sig = np.zeros(len(df), dtype=int)
    L_prev = np.concatenate([[False], L[:-1]]); S_prev = np.concatenate([[False], S[:-1]])
    sig[L & ~L_prev] = 1; sig[S & ~S_prev] = -1
    return sig

def get_btc_daily():
    global _btc_daily_cache
    now = time.time()
    if _btc_daily_cache["df"] is not None and now - _btc_daily_cache["ts"] < 1800:
        return _btc_daily_cache["df"]
    btc_contract = resolve_contract("BTC/USDT")
    if btc_contract is None: return None
    btc_df = fetch_candles(btc_contract, "1d", limit=500)
    if btc_df is not None:
        _btc_daily_cache["df"] = btc_df
        _btc_daily_cache["ts"] = now
    return btc_df

def get_v17_entry_signal(df, params, btc_df):
    sub = params.get("sub_strategy", "Donchian")
    sub_params = params.get("sub_params", {})
    sub_sig = get_strategy_signals(df, sub, sub_params).copy()
    if params.get("require_btc_regime", True) and btc_df is not None:
        try:
            btc_sma200 = btc_df['close'].rolling(200).mean()
            btc_bull = (btc_df['close'] > btc_sma200)
            btc_bull_aligned = btc_bull.reindex(df.index, method='ffill').fillna(True).values
            sub_sig[(sub_sig == 1) & (~btc_bull_aligned)] = 0
        except:
            pass
    if params.get("require_weekly", True):
        try:
            weekly = df['close'].resample('W').last()
            weekly_sma20 = weekly.rolling(20).mean()
            weekly_bull = (weekly > weekly_sma20)
            weekly_bull_aligned = weekly_bull.reindex(df.index, method='ffill').fillna(True).values
            sub_sig[(sub_sig == 1) & (~weekly_bull_aligned)] = 0
        except:
            pass
    return sub_sig

def get_v17_exit_reason(df, params, current_pos, since_idx, btc_df, entry_ts, atr_series):
    if entry_ts > 0 and len(atr_series) > since_idx and atr_series.iloc[-1] > 0:
        try:
            current_price = df['close'].iloc[-1]
            current_atr = atr_series.iloc[-1]
            if current_pos > 0:
                peak = df['high'].iloc[since_idx:].max()
                if current_price < peak - 2.0 * current_atr:
                    return f"v17_atr_trail (peak={peak:.4f})"
            elif current_pos < 0:
                trough = df['low'].iloc[since_idx:].min()
                if current_price > trough + 2.0 * current_atr:
                    return f"v17_atr_trail (trough={trough:.4f})"
        except:
            pass
    if params.get("require_btc_regime", True) and btc_df is not None:
        try:
            btc_sma200 = btc_df['close'].rolling(200).mean()
            btc_bear = (btc_df['close'] < btc_sma200)
            btc_bear_aligned = btc_bear.reindex(df.index, method='ffill').fillna(False).values
            if current_pos > 0 and btc_bear_aligned[since_idx:].any():
                return "btc_regime_bearish"
        except:
            pass
    if params.get("require_weekly", True):
        try:
            weekly = df['close'].resample('W').last()
            weekly_sma20 = weekly.rolling(20).mean()
            weekly_bear = (weekly < weekly_sma20)
            weekly_bear_aligned = weekly_bear.reindex(df.index, method='ffill').fillna(False).values
            if current_pos > 0 and weekly_bear_aligned[since_idx:].any():
                return "weekly_bearish"
        except:
            pass
    return None

def get_ma_cross_signals(df, ma_type, fast, slow):
    close = df["close"]
    if ma_type == "WMA":   f, s = wma(close, fast), wma(close, slow)
    elif ma_type == "DEMA": f, s = dema(close, fast), dema(close, slow)
    elif ma_type == "TMA":  f, s = tma(close, fast), tma(close, slow)
    elif ma_type == "HMA":  f, s = hma(close, fast), hma(close, slow)
    else: return np.zeros(len(df), dtype=int)
    sig = np.zeros(len(df), dtype=int)
    sig[(f > s) & (f.shift(1) <= s.shift(1))] = 1
    sig[(f < s) & (f.shift(1) >= s.shift(1))] = -1
    return sig

def get_vespa_signals(df, params):
    vlen = params.get("vlen", 20); vsm = params.get("vsm", 12)
    fast = params.get("fast", 16); slow = params.get("slow", 40)
    thr = params.get("thr", 0.028); vw_period = params.get("vw_period", 100)
    NV = vespa_nv(df, vlen, vsm)
    HC_F = hma_series(df['close'], fast); HC_S = hma_series(df['close'], slow)
    OO, II, IOI = io_pat(df)
    VW = (df['close'] * df['volume']).rolling(vw_period).sum() / df['volume'].rolling(vw_period).sum()
    try:
        htf = df.resample('1D').agg({'open': 'first', 'high': 'max', 'low': 'min', 'close': 'last', 'volume': 'sum'}).dropna()
        NV_HTF = vespa_nv(htf, max(5, vlen // 2), max(3, vsm // 2)).reindex(df.index, method='ffill') if len(htf) > 20 else pd.Series(0.0, index=df.index)
    except:
        NV_HTF = pd.Series(0.0, index=df.index)
    long_cond = (NV > thr) & (HC_F > HC_S) & (II | IOI) & (df['close'] > VW) & (NV_HTF > thr * 0.65)
    short_cond = (NV < -thr) & (HC_F < HC_S) & OO & (df['close'] < VW) & (NV_HTF < -thr * 0.65)
    sig = np.zeros(len(df), dtype=int)
    sig[(long_cond & ~long_cond.shift(1).fillna(False)).values] = 1
    sig[(short_cond & ~short_cond.shift(1).fillna(False)).values] = -1
    return sig

def get_strategy_signals(df, strat_type, params):
    if strat_type == "PORTFOLIO": return get_portfolio_signals(df, params)
    if strat_type == "VESPA": return get_vespa_signals(df, params)
    if strat_type == "FILTER": return get_filter_signals(df, params)
    if strat_type == "V17":
        btc_df = params.get("_btc_df")
        return get_v17_entry_signal(df, params, btc_df)
    if strat_type in ("WMA_CROSS", "DEMA_CROSS", "TMA_CROSS", "HMA_CROSS"):
        return get_ma_cross_signals(df, strat_type.replace("_CROSS", ""), params["fast"], params["slow"])
    close = df["close"]
    sig = np.zeros(len(df), dtype=int)
    if strat_type == "MACD":
        fast = close.ewm(span=params["fast"], adjust=False).mean()
        slow = close.ewm(span=params["slow"], adjust=False).mean()
        macd = fast - slow
        s = macd.ewm(span=params["signal"], adjust=False).mean()
        hist = macd - s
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
        buy_raw = (vok & (close > close.shift(1))).fillna(False)
        sell_raw = (vok & (close < close.shift(1))).fillna(False)
        sig[(buy_raw & ~buy_raw.shift(1).fillna(False)).values] = 1
        sig[(sell_raw & ~sell_raw.shift(1).fillna(False)).values] = -1
    elif strat_type == "SmartB&H":
        trend_len = int(params.get("trend_len", 200))
        trend = sma(close, trend_len)
        buy_raw = (close > trend).fillna(False)
        sell_raw = (close < trend).fillna(False)
        sig[(buy_raw & ~buy_raw.shift(1).fillna(False)).values] = 1
        sig[(sell_raw & ~sell_raw.shift(1).fillna(False)).values] = -1
    elif strat_type == "Bollinger":
        bl = int(params.get("bb_len", 20)); bs = float(params.get("bb_std", 2.0))
        tl = int(params.get("trend_len", 200))
        try:
            import ta as _ta
            bb = _ta.volatility.BollingerBands(close, window=bl, window_dev=bs)
            upper = bb.bollinger_hband(); mid = bb.bollinger_mavg()
        except Exception:
            mid = close.rolling(bl).mean()
            std = close.rolling(bl).std()
            upper = mid + bs * std
        trend = sma(close, tl)
        buy_raw = ((close > upper) & (close > trend)).fillna(False)
        sell_raw = ((close < mid) | (close < trend)).fillna(False)
        sig[(buy_raw & ~buy_raw.shift(1).fillna(False)).values] = 1
        sig[(sell_raw & ~sell_raw.shift(1).fillna(False)).values] = -1
    elif strat_type == "Donchian":
        n = int(params.get("donchian_len", 20))
        up = df["high"].rolling(n).max().shift(1)
        dn = df["low"].rolling(n).min().shift(1)
        trend = sma(close, int(params.get("trend_len", 200)))
        buy_raw = ((close > up) & (close > trend)).fillna(False)
        sell_raw = ((close < dn) | (close < trend)).fillna(False)
        sig[(buy_raw & ~buy_raw.shift(1).fillna(False)).values] = 1
        sig[(sell_raw & ~sell_raw.shift(1).fillna(False)).values] = -1
    return sig

def compute_filter_val(df, ftype, period):
    if not ftype or ftype == "NONE": return None
    close = df["close"]
    if ftype == "HMA":  return hma(close, period)
    if ftype == "DEMA": return dema(close, period)
    if ftype == "VWMA": return vwma(close, df["volume"], period)
    if ftype == "TSI":  return tsi(close)
    return None

def apply_filter(sig, close, fval, ftype):
    if fval is None or not ftype or ftype == "NONE":
        return sig
    ca = close.values if hasattr(close, "values") else np.asarray(close)
    fa = fval.values if hasattr(fval, "values") else np.asarray(fval)
    bull, bear = (fa > 0, fa < 0) if ftype == "TSI" else (ca > fa, ca < fa)
    out = sig.copy()
    out[(sig == 1) & (~bull)] = 0
    out[(sig == -1) & (~bear)] = 0
    return out

def get_last_signal(df, strat, params, ftype="NONE", fperiod=0):
    raw = get_strategy_signals(df, strat, params)
    if ftype and ftype != "NONE":
        fval = compute_filter_val(df, ftype, fperiod)
        filtered = apply_filter(raw, df["close"], fval, ftype)
    else:
        filtered = raw
    return int(filtered[-1]) if len(filtered) > 0 else 0

def find_since_idx(df, entry_ts_ms):
    if not entry_ts_ms or entry_ts_ms <= 0:
        return max(0, len(df) - 1)
    try:
        entry_dt = pd.to_datetime(int(entry_ts_ms), unit='ms', utc=True)
        for i in range(len(df)):
            if df.index[i] > entry_dt:
                return i
        return len(df) - 1
    except:
        return max(0, len(df) - 1)

def get_exit_fired_since(df, cfg, since_idx, current_pos):
    if cfg.get("exit_strategy") in (None, "NONE", ""):
        return False
    raw = get_strategy_signals(df, cfg["exit_strategy"], cfg.get("exit_params", {}))
    if cfg.get("exit_filter_type") and cfg["exit_filter_type"] != "NONE":
        fval = compute_filter_val(df, cfg["exit_filter_type"], cfg.get("exit_filter_period", 0))
        filtered = apply_filter(raw, df["close"], fval, cfg["exit_filter_type"])
    else:
        filtered = raw
    if current_pos > 0:
        return bool((filtered[since_idx:] == -1).any())
    else:
        return bool((filtered[since_idx:] == 1).any())

# ============================================================
# STATE: my_key|entry_ts|entry_price|size|mfe_R|scaled|be_set
# scaled = s1+s2  (plus-separated)
# ============================================================
def parse_state(val):
    parts = str(val).split("|")
    my_key = "|".join(parts[:3]) if len(parts) >= 3 else val
    entry_ts = int(parts[3]) if len(parts) > 3 and str(parts[3]).isdigit() else 0
    entry_price = float(parts[4]) if len(parts) > 4 else 0.0
    size = int(float(parts[5])) if len(parts) > 5 else 0
    mfe_R = float(parts[6]) if len(parts) > 6 else 0.0
    scaled = parts[7] if len(parts) > 7 else ""
    be_set = parts[8] == "1" if len(parts) > 8 else False
    return my_key, entry_ts, entry_price, size, mfe_R, scaled, be_set

def encode_state(my_key, entry_ts, entry_price, size, mfe_R=0.0, scaled="", be_set=False):
    return f"{my_key}|{entry_ts}|{entry_price}|{size}|{mfe_R:.4f}|{scaled}|{1 if be_set else 0}"

def scaled_set(scaled_str):
    if not scaled_str:
        return set()
    return set(x for x in scaled_str.split("+") if x)

def scaled_join(sset):
    return "+".join(sorted(sset))

# ============================================================
# DYNAMIC EXIT v3
# ============================================================
DYNAMIC_EXIT_V3 = {
    "atr_len": 14, "vol_ma": 50,
    "score_exit": 62, "score_exit_trend": 70, "score_exit_range": 52,
    "protect_R": {"15m": 0.65, "30m": 0.7, "1h": 0.8, "4h": 1.0, "1d": 1.15},
    "be_R": 1.0, "be_buf_R": 0.10,
    "k0": 2.35, "k_min": 0.95, "k_max": 3.4, "giveback_decay": 0.55,
    "mfe_lock_curve": [(0.8, 0.55), (1.2, 0.70), (1.8, 0.90), (2.5, 1.15), (4.0, 1.50)],
    "adx_len": 14, "adx_trend": 22, "adx_range": 16,
    "ema_fast": 8, "ema_mid": 21, "ema_slow": 55,
    "vel_bars": 6,
    "stag_age_h": {"15m": 3, "30m": 5, "1h": 7, "4h": 18, "1d": 40},
    "swing_L": 3, "swing_R": 2, "rsi_len": 14, "macd": (12, 26, 9),
    "scales": [
        {"tag": "s1", "R": 1.10, "portion": 0.28},
        {"tag": "s2", "R": 1.85, "portion": 0.28},
        {"tag": "s3", "R": 2.90, "portion": 0.22},
    ],
    "age_soft_h": {"15m": 12, "30m": 20, "1h": 30, "4h": 72, "1d": 180},
    "min_R_soft": 0.30,
    "w_trail": 34, "w_mfe_lock": 22, "w_structure": 18, "w_momentum": 16,
    "w_stagnation": 12, "w_volume": 10, "w_time": 10, "w_snap": 28,
}

def _tf(m, tf, d):
    return m.get(tf, d) if isinstance(m, dict) else d

def _clamp(x, a, b):
    return float(max(a, min(b, x)))

def _R(entry, px, atr_v, long):
    if atr_v is None or atr_v <= 0 or entry <= 0:
        return 0.0
    return (px - entry) / atr_v if long else (entry - px) / atr_v

def _macd_hist(c, f=12, s=26, g=9):
    m = ema(c, f) - ema(c, s)
    return m - m.ewm(span=g, adjust=False).mean()

def _swings(arr, L=3, R=2, mode="low"):
    out = []
    a = np.asarray(arr, dtype=float)
    n = len(a)
    for i in range(L, n - R):
        w = a[i - L:i + R + 1]
        if mode == "low" and a[i] <= w.min():
            out.append(i)
        if mode == "high" and a[i] >= w.max():
            out.append(i)
    return out

def _mfe_allowed_giveback(mfe_R, curve):
    allowed = curve[0][1]
    for thr, gb in curve:
        if mfe_R >= thr:
            allowed = gb
    return allowed

def detect_regime(df, p):
    adx_s = adx(df, p["adx_len"])
    adx_v = float(adx_s.iloc[-1]) if len(adx_s) else 0.0
    c = df["close"]
    e1 = float(ema(c, p["ema_fast"]).iloc[-1])
    e2 = float(ema(c, p["ema_mid"]).iloc[-1])
    e3 = float(ema(c, p["ema_slow"]).iloc[-1])
    px = float(c.iloc[-1])
    strength = _clamp((adx_v - 10) / 30, 0, 1)
    if adx_v >= p["adx_trend"] and e1 > e2 > e3 and px > e2:
        return "trend_up", strength, adx_v
    if adx_v >= p["adx_trend"] and e1 < e2 < e3 and px < e2:
        return "trend_down", strength, adx_v
    if adx_v <= p["adx_range"]:
        return "range", strength, adx_v
    if px > e3 and e1 > e2:
        return "trend_up", strength * 0.7, adx_v
    if px < e3 and e1 < e2:
        return "trend_down", strength * 0.7, adx_v
    return "range", strength * 0.5, adx_v

def get_dynamic_exit_v3(df, current_pos, entry_price, entry_ts_ms, since_idx,
                        timeframe="1h", atr_series=None, params=None,
                        already_scaled=None, be_already_set=False, mfe_R_state=None):
    p = params or DYNAMIC_EXIT_V3
    scaled = set(already_scaled or [])
    if current_pos == 0 or df is None or len(df) < 50:
        return None

    long = current_pos > 0
    close, high, low = df["close"], df["high"], df["low"]
    vol = df["volume"] if "volume" in df.columns else pd.Series(1.0, index=df.index)
    px = float(close.iloc[-1])
    entry = float(entry_price)

    if atr_series is None:
        atr_series = atr(df, p["atr_len"])
    atr_v = float(atr_series.iloc[-1])
    if atr_v <= 0 or entry <= 0:
        return None

    i0 = int(max(0, min(since_idx, len(df) - 1)))
    peak = float(high.iloc[i0:].max())
    trough = float(low.iloc[i0:].min())
    R = _R(entry, px, atr_v, long)
    R_peak = _R(entry, peak if long else trough, atr_v, long)
    mfe = max(R_peak, float(mfe_R_state or 0.0))
    giveback = max(0.0, mfe - R)

    age_h = 0.0
    if entry_ts_ms and entry_ts_ms > 0:
        age_h = (time.time() * 1000 - entry_ts_ms) / 3_600_000.0

    protect_R = _tf(p["protect_R"], timeframe, 0.85)
    age_soft = _tf(p["age_soft_h"], timeframe, 30)
    stag_age = _tf(p["stag_age_h"], timeframe, 7)

    regime, reg_str, adx_v = detect_regime(df, p)
    aligned = (long and regime == "trend_up") or ((not long) and regime == "trend_down")
    counter = (long and regime == "trend_down") or ((not long) and regime == "trend_up")
    is_range = regime == "range"

    if aligned and reg_str > 0.45:
        score_need = p["score_exit_trend"]
    elif is_range or counter:
        score_need = p["score_exit_range"]
    else:
        score_need = p["score_exit"]
    score_need -= 4 * len(scaled)
    score_need = _clamp(score_need, 45, 80)

    atr_ma = float(atr_series.rolling(p["vol_ma"]).mean().iloc[-1]) if len(atr_series) > p["vol_ma"] else atr_v
    vol_ratio = atr_v / atr_ma if atr_ma > 0 else 1.0
    vol_f = _clamp(1.0 + (vol_ratio - 1.0) * 0.4, 0.7, 1.45)

    parts, reasons = {}, []

    # snap
    snap = 0.0
    if mfe >= 1.15 and R <= 0.35:
        look = min(4, len(close) - 1)
        chg = float(close.iloc[-1] - close.iloc[-1 - look])
        adverse = (chg < 0) if long else (chg > 0)
        if adverse:
            intensity = min(1.0, abs(chg) / (atr_v * 1.2))
            snap = p["w_snap"] * (0.55 + 0.45 * intensity)
            reasons.append(f"snap:{snap:.0f}")
    parts["snap"] = snap

    # mfe lock
    mfe_sc = 0.0
    if mfe >= protect_R:
        allowed = _mfe_allowed_giveback(mfe, p["mfe_lock_curve"])
        if is_range: allowed *= 0.82
        if aligned: allowed *= 1.12
        if counter: allowed *= 0.75
        if giveback > allowed:
            over = (giveback - allowed) / max(allowed, 1e-6)
            mfe_sc = p["w_mfe_lock"] * _clamp(0.45 + 0.55 * over, 0, 1.25)
            reasons.append(f"mfe_lock:{mfe_sc:.0f}")
    parts["mfe_lock"] = mfe_sc

    # trail
    trail_sc = 0.0
    k = p["k0"] * vol_f
    k *= np.exp(-p["giveback_decay"] * max(0.0, giveback - 0.2))
    if age_h > stag_age: k *= 0.88
    if is_range: k *= 0.80
    if aligned and reg_str > 0.5: k *= 1.12
    k = _clamp(k, p["k_min"], p["k_max"])
    if mfe >= protect_R or R >= protect_R:
        if long:
            trail = peak - k * atr_v
            if mfe >= p["be_R"]:
                trail = max(trail, entry + p["be_buf_R"] * atr_v)
            dist = (trail - px) / atr_v
            if dist > 0:
                trail_sc = p["w_trail"] * _clamp(0.5 + dist / max(k, 0.5), 0, 1.3)
                reasons.append(f"trail:{trail_sc:.0f}")
            elif dist > -0.25:
                trail_sc = p["w_trail"] * 0.25
        else:
            trail = trough + k * atr_v
            if mfe >= p["be_R"]:
                trail = min(trail, entry - p["be_buf_R"] * atr_v)
            dist = (px - trail) / atr_v
            if dist > 0:
                trail_sc = p["w_trail"] * _clamp(0.5 + dist / max(k, 0.5), 0, 1.3)
                reasons.append(f"trail:{trail_sc:.0f}")
            elif dist > -0.25:
                trail_sc = p["w_trail"] * 0.25
    parts["trail"] = trail_sc

    # structure
    st_sc = 0.0
    if R >= 0.35 or mfe >= 0.7:
        if long:
            sw = _swings(low.values[i0:], p["swing_L"], p["swing_R"], "low")
            if len(sw) >= 2:
                last = i0 + sw[-1]
                lvl = float(low.iloc[last])
                if len(df) - 1 - last <= 15 and px < lvl:
                    depth = (lvl - px) / atr_v
                    st_sc = p["w_structure"] * _clamp(0.4 + 0.5 * depth, 0, 1.2)
                    reasons.append(f"struct:{st_sc:.0f}")
        else:
            sw = _swings(high.values[i0:], p["swing_L"], p["swing_R"], "high")
            if len(sw) >= 2:
                last = i0 + sw[-1]
                lvl = float(high.iloc[last])
                if len(df) - 1 - last <= 15 and px > lvl:
                    depth = (px - lvl) / atr_v
                    st_sc = p["w_structure"] * _clamp(0.4 + 0.5 * depth, 0, 1.2)
                    reasons.append(f"struct:{st_sc:.0f}")
    parts["structure"] = st_sc

    # momentum
    mom_sc = 0.0
    if R >= 0.3 or mfe >= 0.6:
        hits = 0.0
        rsi_s = rsi(close, p["rsi_len"])
        r0, r1 = float(rsi_s.iloc[-1]), float(rsi_s.iloc[-2])
        f, s, g = p["macd"]
        hist = _macd_hist(close, f, s, g)
        h0, h1 = float(hist.iloc[-1]), float(hist.iloc[-2])
        e1 = float(ema(close, p["ema_fast"]).iloc[-1])
        e2 = float(ema(close, p["ema_mid"]).iloc[-1])
        win = min(14, max(5, len(close) - i0))
        c_win, r_win = close.iloc[-win:], rsi_s.iloc[-win:]
        if long:
            if r1 >= 67 and r0 < 62: hits += 1
            if h1 > 0 and h0 < h1 * 0.5: hits += 1
            if px < e1 < e2: hits += 1
            if float(c_win.iloc[-1]) >= float(c_win.max()) * 0.998 and float(r_win.iloc[-1]) < float(r_win.max()) - 5:
                hits += 1.25
            lh, ll, lc, lo = map(float, (high.iloc[-1], low.iloc[-1], close.iloc[-1], df["open"].iloc[-1]))
            rng = max(lh - ll, 1e-12)
            if (lh - max(lc, lo)) / rng >= 0.55 and mfe >= protect_R:
                hits += 0.75
        else:
            if r1 <= 33 and r0 > 38: hits += 1
            if h1 < 0 and h0 > h1 * 0.5: hits += 1
            if px > e1 > e2: hits += 1
            if float(c_win.iloc[-1]) <= float(c_win.min()) * 1.002 and float(r_win.iloc[-1]) > float(r_win.min()) + 5:
                hits += 1.25
            lh, ll, lc, lo = map(float, (high.iloc[-1], low.iloc[-1], close.iloc[-1], df["open"].iloc[-1]))
            rng = max(lh - ll, 1e-12)
            if (min(lc, lo) - ll) / rng >= 0.55 and mfe >= protect_R:
                hits += 0.75
        reg_boost = 1.25 if counter else (0.85 if aligned else 1.0)
        mom_sc = p["w_momentum"] * _clamp(hits / 3.5, 0, 1.25) * reg_boost
        if mom_sc > 3:
            reasons.append(f"mom:{mom_sc:.0f}")
    parts["momentum"] = mom_sc

    # stagnation
    stag_sc = 0.0
    if age_h >= stag_age and (R >= 0.45 or mfe >= protect_R):
        lb = min(p["vel_bars"], max(2, len(close) - i0 - 1))
        if lb >= 3:
            R_old = _R(entry, float(close.iloc[-1 - lb]), atr_v, long)
            dR = R - R_old
            if abs(dR) <= 0.12:
                stag_sc = p["w_stagnation"] * (0.7 if vol_ratio < 1.05 else 0.4)
                reasons.append(f"stag:{stag_sc:.0f}")
            elif dR < -0.25 and mfe >= 1.0:
                stag_sc = p["w_stagnation"] * _clamp(0.5 + (-dR) / 0.8, 0, 1.2)
                reasons.append(f"vel:{stag_sc:.0f}")
    parts["stagnation"] = stag_sc

    # volume
    vol_sc = 0.0
    if len(vol) > 30 and (R >= 0.4 or mfe >= 0.8):
        v_ma = float(vol.rolling(20).mean().iloc[-1])
        v0 = float(vol.iloc[-1])
        if v_ma > 0:
            vr = v0 / v_ma
            body = abs(float(close.iloc[-1]) - float(df["open"].iloc[-1]))
            rng = max(float(high.iloc[-1]) - float(low.iloc[-1]), 1e-12)
            if vr >= 1.8 and body / rng < 0.35 and mfe >= protect_R:
                vol_sc = p["w_volume"] * 0.9
                reasons.append(f"vclim:{vol_sc:.0f}")
            elif vr <= 0.55 and is_range and age_h >= stag_age:
                vol_sc = p["w_volume"] * 0.55
                reasons.append(f"vdry:{vol_sc:.0f}")
    parts["volume"] = vol_sc

    # time
    time_sc = 0.0
    if age_h >= age_soft:
        if R < p["min_R_soft"]:
            time_sc = p["w_time"] * 1.2
            reasons.append(f"time:{time_sc:.0f}")
        else:
            time_sc = p["w_time"] * _clamp((age_h / age_soft - 1.0), 0, 1.0) * 0.6
    elif age_h >= stag_age and R < 0.2 and mfe < protect_R:
        time_sc = p["w_time"] * 0.35
    parts["time"] = time_sc

    score = float(sum(parts.values()))
    detail = (f"score={score:.1f}/{score_need:.0f} {regime} R={R:.2f} mfe={mfe:.2f} "
              f"gb={giveback:.2f} age={age_h:.1f}h | " + ",".join(reasons))

    if score >= score_need:
        return f"v3_exit [{detail}]"
    if parts.get("snap", 0) >= p["w_snap"] * 0.9 and mfe >= 1.3:
        return f"v3_snap [{detail}]"

    for lvl in p["scales"]:
        if lvl["tag"] in scaled:
            continue
        if R >= float(lvl["R"]):
            if aligned and reg_str > 0.55 and R < float(lvl["R"]) + 0.25:
                continue
            return {"action": "scale", "portion": float(lvl["portion"]), "tag": lvl["tag"],
                    "R": round(R, 3), "mfe": round(mfe, 3), "score": round(score, 1)}

    if (not be_already_set) and R >= p["be_R"]:
        if long:
            new_sl = entry + p["be_buf_R"] * atr_v
            if px > new_sl:
                return {"action": "move_sl", "new_sl": float(new_sl), "tag": "breakeven",
                        "R": round(R, 3), "mfe": round(mfe, 3)}
        else:
            new_sl = entry - p["be_buf_R"] * atr_v
            if px < new_sl:
                return {"action": "move_sl", "new_sl": float(new_sl), "tag": "breakeven",
                        "R": round(R, 3), "mfe": round(mfe, 3)}

    # always return mfe update hint via side channel not needed; caller tracks mfe
    return {"action": "hold", "mfe": round(mfe, 4), "R": round(R, 4), "score": round(score, 1)}

# ============================================================
# STRATEGY STATS / REPORTS / ORDERS
# ============================================================
def get_strategy_group(strat_tag):
    if "VESPA" in strat_tag: return "VESPA"
    if "FILTER" in strat_tag: return "FILTER"
    if "PORTFOLIO" in strat_tag: return "PORTFOLIO"
    if "V17" in strat_tag: return "V17"
    return "ORIGINAL"

def record_trade(strategy, symbol, side, entry, exit_price, pnl, reason):
    stats = load_json(STRATEGY_STATS_FILE) or {}
    if strategy not in stats:
        stats[strategy] = {"trades": 0, "wins": 0, "losses": 0, "pnl": 0.0, "history": []}
    s = stats[strategy]
    s["trades"] += 1; s["pnl"] += pnl
    if pnl > 0: s["wins"] += 1
    else: s["losses"] += 1
    s["history"].append({"symbol": symbol, "side": side, "entry": entry, "exit": exit_price,
                          "pnl": pnl, "reason": reason,
                          "time": datetime.now(timezone.utc).isoformat()})
    if len(s["history"]) > 100: s["history"] = s["history"][-100:]
    save_json(STRATEGY_STATS_FILE, stats)

def check_closed_positions():
    state = load_json(STATE_FILE)
    if not state: return
    try:
        positions = {p.contract: int(p.size) for p in futures_api.list_positions("usdt")}
    except:
        return
    to_remove = []
    for contract, val in state.items():
        if contract in positions and positions[contract] != 0: continue
        pnl = 0.0; exit_price = 0.0
        try:
            closes = futures_api.list_position_close("usdt", contract=contract, limit=1)
            if closes:
                pnl = float(closes[0].pnl)
                exit_price = float(getattr(closes[0], "fill_price", 0) or 0)
        except: pass
        my_key, entry_ts, entry_price, *_rest = parse_state(val)
        parts = my_key.split("|")
        symbol = parts[0] if len(parts) >= 1 else contract
        strat_tag = parts[2] if len(parts) >= 3 else "UNKNOWN"
        group = get_strategy_group(strat_tag)
        record_trade(group, symbol, "?", entry_price, exit_price, pnl, "SL_TP_auto")
        to_remove.append(contract)
        print(f"  📊 Auto-closed detected: {contract} [{group}] pnl={pnl:+.4f}")
    for c in to_remove:
        del state[c]
    if to_remove:
        save_json(STATE_FILE, state)

def send_strategy_stats():
    stats = load_json(STRATEGY_STATS_FILE)
    if not stats: return
    lines = ["📊 <b>Per-Strategy Performance</b>\n"]
    for strat in STRATEGY_GROUPS:
        if strat not in stats: continue
        s = stats[strat]
        if s.get("trades", 0) == 0: continue
        wr = s["wins"] / s["trades"] * 100
        lines.append(f"\n<b>{strat}</b>\n  Trades: {s['trades']} | W: {s['wins']} | L: {s['losses']}\n  WR: {wr:.1f}% | PnL: {s['pnl']:+.4f}")
    if len(lines) > 1:
        lines.append("\n🧪 <i>TESTNET</i>")
        send_telegram("\n".join(lines))

def fetch_candles(contract, tf, limit=300):
    key = (contract, tf)
    if key in _candles_cache: return _candles_cache[key]
    url = f"{GATE_HOST}/futures/usdt/candlesticks"
    try:
        r = requests.get(url, params={"contract": contract, "interval": tf, "limit": limit}, timeout=15)
        if r.status_code != 200: return None
        data = r.json()
        if not data or len(data) < 80: return None
        df = pd.DataFrame(data)
        df["t"] = pd.to_datetime(df["t"].astype(int), unit="s", utc=True)
        df = df.set_index("t").sort_index()
        for col in ["o", "h", "l", "c", "v"]: df[col] = df[col].astype(float)
        df = df.rename(columns={"o": "open", "h": "high", "l": "low", "c": "close", "v": "volume"})
        _candles_cache[key] = df
        return df
    except:
        return None

def resolve_contract(symbol):
    base = symbol.split("/")[0]
    alt = f"{base}_USDT"
    for c in get_contracts():
        if c.name == alt: return alt
    return None

def get_position_info(contract):
    try:
        for p in futures_api.list_positions("usdt"):
            if p.contract == contract and int(p.size) != 0:
                return {"size": int(p.size), "entry_price": float(p.entry_price),
                        "mark_price": float(p.mark_price), "unrealised_pnl": float(p.unrealised_pnl),
                        "open_time": int(p.open_time) if hasattr(p, "open_time") and p.open_time else None}
    except: pass
    return None

def set_leverage(contract, lev):
    try: futures_api.update_position_leverage("usdt", contract, str(lev))
    except: pass

def place_market_order(contract, size):
    order = FuturesOrder(contract=contract, size=size, price="0", tif="ioc", reduce_only=False)
    try:
        futures_api.create_futures_order("usdt", order)
        print(f"  🧪 {'LONG' if size > 0 else 'SHORT'} {contract} size={abs(size)}")
        return True
    except Exception as e:
        print(f"  ❌ {contract}: {e}")
        return False

def close_position_market(contract, size):
    order = FuturesOrder(contract=contract, size=0, price="0", tif="ioc", reduce_only=True, close=True)
    try:
        futures_api.create_futures_order("usdt", order)
        print(f"  🧪 CLOSE {contract}")
    except Exception as e:
        print(f"  ❌ Close {contract}: {e}")

def place_reduce_only_size(contract, signed_size):
    """Partial close: signed_size is the order size (negative to sell for long)."""
    order = FuturesOrder(contract=contract, size=int(signed_size), price="0", tif="ioc", reduce_only=True)
    try:
        futures_api.create_futures_order("usdt", order)
        return True
    except Exception as e:
        print(f"  ⚠️ partial close: {e}")
        return False

def cancel_price_orders(contract):
    try:
        orders = futures_api.list_price_triggered_orders("usdt", status="open")
        for o in orders:
            try:
                init = getattr(o, "initial", None)
                cname = getattr(init, "contract", None) if init else None
                if cname == contract:
                    futures_api.cancel_price_triggered_order("usdt", o.id)
            except Exception:
                pass
    except Exception as e:
        print(f"  ⚠️ cancel triggers: {e}")

def place_sl_tp(contract, side, sl_price, tp_price, entry_price, size, expiration_secs=86400, place_tp=True):
    specs = get_contract_specs(contract)
    tick = specs["order_price_round"]
    sl_price = round_to_tick(sl_price, tick)
    tp_price = round_to_tick(tp_price, tick)
    sl_rule = 2 if side == "long" else 1
    tp_rule = 1 if side == "long" else 2
    order_type = "close-long-position" if side == "long" else "close-short-position"
    auto_size = "close_long" if side == "long" else "close_short"
    orders = [("SL", sl_price, sl_rule)]
    if place_tp:
        orders.append(("TP", tp_price, tp_rule))
    for kind, price, rule in orders:
        order = FuturesPriceTriggeredOrder(
            initial=FuturesInitialOrder(
                contract=contract, size=0, price="0", tif="ioc",
                reduce_only=True, close=True, auto_size=auto_size
            ),
            trigger=FuturesPriceTrigger(
                strategy_type=0, price_type=0, price=f"{price:.10f}",
                rule=rule, expiration=expiration_secs
            ),
            order_type=order_type
        )
        try:
            futures_api.create_price_triggered_order("usdt", order)
            print(f"  🧪 {kind} {contract} @ {price:.6f} (exp={expiration_secs}s)")
        except Exception as e:
            print(f"  ⚠️ {kind} {contract}: {e}")

def send_positions_report():
    try:
        positions = futures_api.list_positions("usdt")
    except: return
    active = [p for p in positions if int(p.size) != 0]
    if not active:
        send_telegram("📭 <b>No open positions</b>")
        return
    now = datetime.now(timezone.utc).timestamp()
    total_pnl = 0
    lines = [f"📊 <b>Open Positions ({len(active)})</b>\n"]
    state = load_json(STATE_FILE)
    for p in active:
        size = int(p.size)
        side = "LONG" if size > 0 else "SHORT"
        entry = float(p.entry_price); mark = float(p.mark_price); pnl = float(p.unrealised_pnl)
        total_pnl += pnl
        dur = "N/A"; age_h = 0
        if hasattr(p, "open_time") and p.open_time:
            d = now - int(p.open_time)
            dur = f"{int(d // 3600)}h {int((d % 3600) // 60)}m"
            age_h = d / 3600
        pct = ((mark - entry) / entry * 100) if side == "LONG" else ((entry - mark) / entry * 100)
        warn = ""
        if p.contract in state:
            my_key, entry_ts, *_ = parse_state(state[p.contract])
            parts = my_key.split("|")
            tf = parts[1] if len(parts) >= 2 else "1h"
            max_h = MAX_HOLDING_HOURS.get(tf, 72)
            if age_h > max_h * 0.9:
                warn = f" ⚠️ {age_h:.0f}h/{max_h}h"
        lines.append(
            f"{'🟢' if side == 'LONG' else '🔴'} <b>{p.contract}</b> {side} | {abs(size)}\n"
            f"   ⏱ {dur}{warn} | Entry: {entry:.6f} | Mark: {mark:.6f}\n"
            f"   PnL: {'✅' if pnl >= 0 else '❌'} {pnl:+.4f} USDT ({pct:+.2f}%)\n"
        )
    lines.append(f"\n💰 <b>Total: {total_pnl:+.4f} USDT</b>")
    send_telegram("\n".join(lines))

def send_trade_stats():
    try:
        closed = futures_api.list_position_close("usdt", limit=50)
    except: return
    if not closed: return
    total = len(closed); wins = sum(1 for p in closed if float(p.pnl) > 0)
    total_pnl = sum(float(p.pnl) for p in closed)
    wr = (wins / total * 100) if total > 0 else 0
    send_telegram(
        f"📈 <b>Last {total} Closed (aggregate):</b>\n"
        f"✅ {wins}W | ❌ {total - wins}L\n"
        f"🎯 WR: {wr:.1f}% | 💰 {total_pnl:+.4f} USDT\n"
        f"🧪 <i>TESTNET</i>"
    )

# ============================================================
# TRADING LOGIC
# ============================================================
def process_config(cfg):
    symbol = cfg["symbol"]
    tf = cfg["timeframe"]

    contract = resolve_contract(symbol)
    if contract is None:
        print(f"  ⚠️ Contract not found: {symbol}")
        return

    df = fetch_candles(contract, tf, limit=400)
    if df is None or len(df) < 100:
        print(f"  ⚠️ Not enough candles: {symbol} {tf}")
        return

    state = load_json(STATE_FILE)
    cooldown = load_json(COOLDOWN_FILE)
    pos_info = get_position_info(contract)
    current_pos = pos_info["size"] if pos_info else 0

    strat = cfg["entry_strategy"]
    if strat == "VESPA": strat_tag = "VESPA_HMA"
    elif strat == "FILTER":
        strat_tag = f"FILTER_{cfg['entry_params'].get('filter_type','FILTER')}_{cfg['entry_params'].get('sens','')}"
    elif strat == "PORTFOLIO":
        strat_tag = f"PORTFOLIO_{'_'.join(cfg['entry_params'].get('entry_filters', []))}"
    elif strat == "V17":
        strat_tag = f"V17_{cfg['entry_params'].get('sub_strategy','?')}"
    else:
        filt = cfg.get("entry_filter_type", "NONE")
        strat_tag = f"{strat}+{filt}" if filt != "NONE" else strat

    group = get_strategy_group(strat_tag)
    my_key = f"{symbol}|{tf}|{strat_tag}"

    if contract in cooldown and time.time() - cooldown[contract] < COOLDOWN_HOURS * 3600:
        return

    # ═══════ ENTRY ═══════
    if current_pos == 0:
        if contract in state:
            cooldown[contract] = time.time()
            save_json(COOLDOWN_FILE, cooldown)
            del state[contract]
            save_json(STATE_FILE, state)

        if strat == "V17":
            btc_df = get_btc_daily()
            entry_params = dict(cfg["entry_params"])
            entry_params["_btc_df"] = btc_df
            raw = get_v17_entry_signal(df, entry_params, btc_df)
            entry_sig = int(raw[-1]) if len(raw) > 0 else 0
        else:
            entry_sig = get_last_signal(df, cfg["entry_strategy"], cfg["entry_params"],
                                         cfg.get("entry_filter_type", "NONE"), cfg.get("entry_filter_period", 0))

        if entry_sig != 0:
            atr_val = atr(df, 14).iloc[-1]
            price = df["close"].iloc[-1]
            if atr_val <= 0 or price <= 0: return

            specs = get_contract_specs(contract)
            mult = specs["quanto_multiplier"]
            sl_mult = cfg.get("atr_mult_sl", ATR_MULT_SL)
            tp_mult = cfg.get("atr_mult_tp", ATR_MULT_TP)
            sl_dist = atr_val * sl_mult
            tp_dist = atr_val * tp_mult

            equity = _equity_cache.get("usdt", 0.0)
            if equity <= 0: return

            if strat == "V17":
                weight = cfg["entry_params"].get("weight", 0.1)
                effective_risk_pct = RISK_PCT * (weight / 0.1)
            else:
                effective_risk_pct = RISK_PCT

            risk = equity * effective_risk_pct
            raw_size = int(risk / (mult * sl_dist))
            size = max(specs["order_size_min"], min(raw_size, specs["order_size_max"], MAX_CONTRACTS))
            if size <= 0: return

            req_margin = (size * mult * price) / LEVERAGE
            max_margin = equity * MAX_MARGIN_PCT
            if req_margin > max_margin:
                size = int(size * (max_margin / req_margin))
                req_margin = (size * mult * price) / LEVERAGE

            available = _available_cache.get("usdt", 0.0)
            if req_margin > available:
                print(f"  ⏸️ {symbol}: need {req_margin:.2f}, have {available:.2f}")
                return

            set_leverage(contract, LEVERAGE)
            max_hold_secs = MAX_HOLDING_HOURS.get(tf, 72) * 3600
            use_tp = cfg.get("use_tp", True)

            if entry_sig == 1:
                print(f"  📈 LONG {symbol} {tf} [{strat_tag}]")
                if place_market_order(contract, size):
                    entry_ts = int(time.time() * 1000)
                    state[contract] = encode_state(my_key, entry_ts, price, size, 0.0, "", False)
                    save_json(STATE_FILE, state)
                    place_sl_tp(contract, "long", price - sl_dist, price + tp_dist, price, size,
                                expiration_secs=max_hold_secs, place_tp=use_tp)
                    send_telegram(
                        f"📈 <b>LONG</b> {symbol} {tf}\n"
                        f"🏷 <b>Strategy: {strat_tag}</b> (Group: {group})\n"
                        f"💰 Entry: {price:.6f} | 📦 Size: {size}\n"
                        f"🛡️ SL: {price - sl_dist:.6f}\n"
                        f"{'🎯 TP: ' + f'{price + tp_dist:.6f}' if use_tp else '🎯 TP: dynamic v3'}\n"
                        f"⏰ Max holding: {max_hold_secs/3600:.0f}h\n🧪 <i>TESTNET</i>"
                    )
            elif entry_sig == -1:
                print(f"  📉 SHORT {symbol} {tf} [{strat_tag}]")
                if place_market_order(contract, -size):
                    entry_ts = int(time.time() * 1000)
                    state[contract] = encode_state(my_key, entry_ts, price, size, 0.0, "", False)
                    save_json(STATE_FILE, state)
                    place_sl_tp(contract, "short", price + sl_dist, price - tp_dist, price, size,
                                expiration_secs=max_hold_secs, place_tp=use_tp)
                    send_telegram(
                        f"📉 <b>SHORT</b> {symbol} {tf}\n"
                        f"🏷 <b>Strategy: {strat_tag}</b> (Group: {group})\n"
                        f"💰 Entry: {price:.6f} | 📦 Size: {size}\n"
                        f"🛡️ SL: {price + sl_dist:.6f}\n"
                        f"{'🎯 TP: ' + f'{price - tp_dist:.6f}' if use_tp else '🎯 TP: dynamic v3'}\n"
                        f"⏰ Max holding: {max_hold_secs/3600:.0f}h\n🧪 <i>TESTNET</i>"
                    )

    # ═══════ EXIT ═══════
    else:
        owner_val = state.get(contract)
        if owner_val is None:
            state[contract] = encode_state(my_key, int(time.time() * 1000),
                                           float(pos_info.get("entry_price") or 0), abs(current_pos))
            save_json(STATE_FILE, state)
            owner_val = state[contract]

        owner_key, entry_ts, entry_price_state, size_state, mfe_R, scaled_str, be_set = parse_state(owner_val)
        if owner_key != my_key:
            return

        if entry_ts == 0 and pos_info and pos_info.get("open_time"):
            entry_ts = pos_info["open_time"] * 1000 if pos_info["open_time"] < 1e12 else pos_info["open_time"]
        since_idx = find_since_idx(df, entry_ts)

        age_hours = 0
        if entry_ts > 0:
            age_hours = (time.time() * 1000 - entry_ts) / (1000 * 3600)

        entry_px = float(pos_info.get("entry_price") or entry_price_state or df["close"].iloc[-1])
        atr_series = atr(df, 14)
        exit_reason = None

        # --- 0) DYNAMIC EXIT v3 (priority) ---
        dyn = get_dynamic_exit_v3(
            df=df,
            current_pos=current_pos,
            entry_price=entry_px,
            entry_ts_ms=entry_ts,
            since_idx=since_idx,
            timeframe=tf,
            atr_series=atr_series,
            already_scaled=scaled_set(scaled_str),
            be_already_set=be_set,
            mfe_R_state=mfe_R,
        )

        # update mfe in state even on hold
        new_mfe = mfe_R
        if isinstance(dyn, dict) and "mfe" in dyn:
            new_mfe = max(mfe_R, float(dyn["mfe"]))
        elif isinstance(dyn, str):
            # recompute peak quickly
            long = current_pos > 0
            peak = float(df["high"].iloc[since_idx:].max())
            trough = float(df["low"].iloc[since_idx:].min())
            atr_v = float(atr_series.iloc[-1])
            px = float(df["close"].iloc[-1])
            new_mfe = max(mfe_R, _R(entry_px, peak if long else trough, atr_v, long))

        if isinstance(dyn, str):
            exit_reason = dyn

        elif isinstance(dyn, dict):
            if dyn.get("action") == "scale":
                portion = float(dyn["portion"])
                close_sz = max(1, int(abs(current_pos) * portion))
                partial = -close_sz if current_pos > 0 else close_sz
                if place_reduce_only_size(contract, partial):
                    sc = scaled_set(scaled_str)
                    sc.add(dyn["tag"])
                    state[contract] = encode_state(
                        owner_key, entry_ts, entry_price_state, abs(current_pos) - close_sz,
                        new_mfe, scaled_join(sc), be_set
                    )
                    save_json(STATE_FILE, state)
                    send_telegram(
                        f"✂️ <b>SCALE {dyn['tag']}</b> {symbol} {tf}\n"
                        f"R={dyn.get('R')} mfe={dyn.get('mfe')} score={dyn.get('score')}\n"
                        f"portion={portion:.0%} size={close_sz}\n🧪 TESTNET"
                    )
                return

            if dyn.get("action") == "move_sl":
                new_sl = float(dyn["new_sl"])
                side = "long" if current_pos > 0 else "short"
                max_hold_secs = MAX_HOLDING_HOURS.get(tf, 72) * 3600
                cancel_price_orders(contract)
                # only SL to BE; keep TP off (dynamic handles rest)
                place_sl_tp(contract, side, new_sl, new_sl, entry_px, abs(current_pos),
                            expiration_secs=max_hold_secs, place_tp=False)
                state[contract] = encode_state(
                    owner_key, entry_ts, entry_price_state, size_state,
                    new_mfe, scaled_str, True
                )
                save_json(STATE_FILE, state)
                print(f"  🔒 BE SL {contract} @ {new_sl:.6f}")
                # continue to allow other exits same scan

            if dyn.get("action") == "hold":
                if abs(new_mfe - mfe_R) > 1e-6:
                    state[contract] = encode_state(
                        owner_key, entry_ts, entry_price_state, size_state,
                        new_mfe, scaled_str, be_set
                    )
                    save_json(STATE_FILE, state)

        # --- 1) strategy signal exit ---
        if exit_reason is None and strat != "V17":
            if get_exit_fired_since(df, cfg, since_idx, current_pos):
                exit_reason = "signal_exit"

        # --- 2) V17 exits ---
        if exit_reason is None and strat == "V17":
            btc_df = get_btc_daily()
            v17_reason = get_v17_exit_reason(df, cfg["entry_params"], current_pos,
                                              since_idx, btc_df, entry_ts, atr_series)
            if v17_reason:
                exit_reason = v17_reason

        # --- 3) max holding ---
        max_hold = MAX_HOLDING_HOURS.get(tf, 72)
        if exit_reason is None and age_hours > max_hold:
            exit_reason = f"max_holding_{age_hours:.0f}h"

        if exit_reason:
            print(f"  🔄 Exit {symbol} [{strat_tag}] reason={exit_reason}")
            pnl = pos_info["unrealised_pnl"]
            mark_price = pos_info.get("mark_price", 0)
            side = "LONG" if current_pos > 0 else "SHORT"
            cancel_price_orders(contract)
            close_position_market(contract, current_pos)
            del state[contract]
            save_json(STATE_FILE, state)
            cooldown[contract] = time.time()
            save_json(COOLDOWN_FILE, cooldown)
            record_trade(group, symbol, side, entry_px, mark_price, pnl, exit_reason)
            send_telegram(
                f"🚪 <b>CLOSED</b> {side} {symbol} {tf}\n"
                f"🏷 <b>Strategy: {strat_tag}</b> (Group: {group})\n"
                f"🔚 Reason: <b>{exit_reason[:180]}</b>\n"
                f"⏱ {age_hours:.1f}h | 📊 {'✅' if pnl >= 0 else '❌'} {pnl:+.4f} USDT\n"
                f"🧪 <i>TESTNET</i>"
            )

# ============================================================
# MAIN
# ============================================================
def update_account_info():
    try:
        accounts = futures_api.list_futures_accounts("usdt")
        if accounts:
            equity = float(getattr(accounts, "total", 0) or getattr(accounts, "equity", 0) or 0)
            available = float(getattr(accounts, "available", 0) or getattr(accounts, "available_margin", 0) or 0)
            _equity_cache["usdt"] = equity; _available_cache["usdt"] = available
            print(f"💰 Equity: {equity:.2f} | Available: {available:.2f}")
    except Exception as e:
        print(f"  ⚠️ Could not fetch account info: {e}")
        _equity_cache["usdt"] = 1000.0
        _available_cache["usdt"] = 800.0

def main():
    print("=" * 60)
    print(f"🚀 Starting scan at {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')} UTC")
    print(f"📊 Total configs: {len(BEST_CONFIGS)}")
    print(f"   ORIGINAL:  {len(ORIGINAL_CONFIGS)}")
    print(f"   VESPA:     {len(VESPA_CONFIGS)}")
    print(f"   FILTER:    {len(FILTER_CONFIGS)}")
    print(f"   PORTFOLIO: {len(PORTFOLIO_CONFIGS)}")
    print(f"   V17:       {len(V17_CONFIGS)}")
    print(f"🧠 Exit: DYNAMIC v3 + signal + max_holding")
    print("=" * 60)

    if not API_KEY or not API_SECRET:
        print("❌ API_KEY or API_SECRET is empty!")
        sys.exit(1)

    update_account_info()
    check_closed_positions()

    for i, cfg in enumerate(BEST_CONFIGS, 1):
        print(f"\n[{i}/{len(BEST_CONFIGS)}] {cfg['symbol']} {cfg['timeframe']} ...")
        try:
            process_config(cfg)
        except Exception as e:
            print(f"  ❌ Error: {e}")

    print("\n" + "=" * 60)
    print("📋 Sending reports...")
    send_positions_report()
    send_trade_stats()
    send_strategy_stats()
    print("✅ Scan completed.")

if __name__ == "__main__":
    main()
