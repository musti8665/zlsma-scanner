#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
v6.6.1 HIGH-CONFIDENCE + MTF + P3_safe8 INTEGRATED
Gate TestNet — ORIGINAL/VESPA/FILTER/PORTFOLIO/V17 + P3
"""
import os, sys, json, time, requests, html
import numpy as np
import pandas as pd
from datetime import datetime, timezone
from gate_api import ApiClient, Configuration, FuturesApi
from gate_api.models import FuturesOrder, FuturesPriceTriggeredOrder, FuturesInitialOrder, FuturesPriceTrigger

# ============ API KEYS ============
API_KEY    = "b37ed23f61f92662e11ba8b247adfb3b"
API_SECRET = "39395a011e7d170e4b955c3060692ed5bfe3f380cd470717dbbc516b03a73fea"
GATE_HOST  = "https://api-testnet.gateapi.io/api/v4"
TG_TOKEN   = "8601458987:AAEvcxx2ClOTfQIqEp9Ok6TwcvKRaMfIeqo"
TG_CHAT_ID = "254500349"

def tg_esc(s): return html.escape(str(s), quote=False)
def send_telegram(text):
    if not TG_TOKEN or not TG_CHAT_ID: return
    try:
        requests.post(f"https://api.telegram.org/bot{TG_TOKEN}/sendMessage",
            json={"chat_id": TG_CHAT_ID, "text": text, "parse_mode": "HTML", "disable_web_page_preview": True},
            timeout=10)
    except Exception as e: print(f"  [TG] {e}")

if "testnet" not in GATE_HOST.lower():
    print("❌ SAFETY: not testnet"); sys.exit(99)

print("🧪 GATE TESTNET — v6.6.1 + P3_safe8 INTEGRATED")

# ============ RISK PARAMS ============
RISK_PCT=0.02; ATR_MULT_SL_BASE=2.5; ATR_MULT_TP_BASE=7.5; MAX_CONTRACTS=90_000
LEVERAGE=10; MAX_MARGIN_PCT=0.18; MAX_TOTAL_MARGIN_PCT=0.40; MAX_PER_SYMBOL_PCT=0.18
COOLDOWN_HOURS=4; USE_CLOSED_BARS_ONLY=True; MIN_BARS=120
DAILY_LOSS_PCT=0.05; CANDLE_CACHE_TTL=90; ORDER_RETRIES=3
V17_SUPPRESS_SHORT_IN_BTC_BULL=True
RSI_BLOCK_STRATS={"FILTER","PORTFOLIO"}; RSI_LONG_BLOCK=82; RSI_SHORT_BLOCK=18
TREND_ENTRY_EMA_FILTER=True
SIGNAL_EXIT_MIN_CONF=50.0; SIGNAL_EXIT_MIN_R=0.8

STATE_FILE="state.json"; COOLDOWN_FILE="cooldown.json"
STRATEGY_STATS_FILE="strategy_stats.json"; POSITION_META_FILE="position_meta.json"

MAX_HOLDING_HOURS={"15m":24,"30m":48,"1h":60,"4h":144,"1d":336}
V17_MAX_HOLDING_HOURS=720
TF_SECONDS={"15m":900,"30m":1800,"1h":3600,"4h":14400,"1d":86400}
STRATEGY_GROUPS=["ORIGINAL","VESPA","FILTER","PORTFOLIO","V17","P3"]
TREND_GROUPS={"ORIGINAL","VESPA","V17"}
MEAN_GROUPS={"FILTER","PORTFOLIO"}

# ============ P3 CONFIG ============
P3_CONFIG = {
    "adx_period": 6, "adx_tiers": (30, 25, 20),
    "rsi_period": 9, "rsi_zone_low": 48, "rsi_zone_high": 68,
    "vol_period": 7, "vol_ratio": 2.0,
    "h1_fast": 3, "h1_slow": 15, "h1_thr": 0.002,
    "macd_fast": 12, "macd_slow": 17, "macd_signal": 9,
    "btc_fast": 5, "btc_slow": 15, "candle_body": 0.8,
    "min_score_4h": 80, "min_score_30m": 95,
    "st_period": 20, "st_mult": 3.0, "atr_period": 14,
    "sl_4h": 4.5, "tp_4h": 6.5, "cd_4h": 10, "mh_4h": 150,
    "sl_30m": 2.0, "tp_30m": 4.5, "cd_30m": 6, "mh_30m": 72,
}
P3_WEIGHTS={"H1":30,"Vol":20,"ADX":15,"RSI":15,"MACD":10,"BTC":5,"Candle":5}
P3_TFS=["4h","30m"]; P3_HIGHER_TF_MAP={"30m":"1h","4h":"1d"}
P3_MIN_VOLUME=50_000; P3_WATCHLIST_SIZE=50
P3_MAX_CONCURRENT=8; P3_MAX_ENTRIES_PER_SCAN=2
P3_TG_RATE_LIMIT=30; P3_POSITION_SIZE_PCT=0.02; P3_MAX_TOTAL_EXPOSURE=0.20

# ============ EXIT PROFILES ============
EXIT_TREND={"conf_exit_full":75,"conf_exit_partial":60,
    "protect_R":{"15m":0.65,"30m":0.75,"1h":0.85,"4h":1.0,"1d":1.15},
    "be_R":1.0,"be_buf_R":0.10,"k0":2.35,"k_min":1.0,"k_max":3.4,"giveback_decay":0.50,
    "tight_after_mfe":1.65,"tight_k":1.25,"giveback_force_base":1.35,
    "scales":[{"tag":"s1","R":1.10,"portion":0.30},{"tag":"s2","R":1.80,"portion":0.28},
              {"tag":"s3","R":2.90,"portion":0.22}],
    "stag_age_h":{"15m":3,"30m":5,"1h":7,"4h":18,"1d":40},
    "age_soft_h":{"15m":12,"30m":20,"1h":30,"4h":70,"1d":180},
    "min_R_soft":0.30,"vel_bars":6,"stag_delta_R":0.10}
EXIT_MEAN={"conf_exit_full":65,"conf_exit_partial":50,
    "protect_R":{"15m":0.55,"30m":0.6,"1h":0.7,"4h":0.85,"1d":1.0},
    "be_R":0.85,"be_buf_R":0.08,"k0":1.9,"k_min":0.85,"k_max":2.8,"giveback_decay":0.65,
    "tight_after_mfe":1.2,"tight_k":1.05,"giveback_force_base":0.90,
    "scales":[{"tag":"s1","R":0.95,"portion":0.35},{"tag":"s2","R":1.55,"portion":0.30},
              {"tag":"s3","R":2.40,"portion":0.20}],
    "stag_age_h":{"15m":2,"30m":4,"1h":5,"4h":12,"1d":28},
    "age_soft_h":{"15m":8,"30m":14,"1h":22,"4h":48,"1d":120},
    "min_R_soft":0.25,"vel_bars":5,"stag_delta_R":0.08}
GB_TF_SCALE={"15m":0.85,"30m":0.90,"1h":0.95,"4h":1.05,"1d":1.10}

# ============ CONFIGS ============
ORIGINAL_CONFIGS=[
    {"symbol":"ADA/USDT","timeframe":"1h","entry_strategy":"Supertrend",
     "entry_params":{"period":14,"mult":4.0},"entry_filter_type":"VWMA","entry_filter_period":100,
     "exit_strategy":"Volume","exit_params":{"vol_mult":1.5,"ma_period":30}},
    {"symbol":"OP/USDT","timeframe":"1h","entry_strategy":"Supertrend",
     "entry_params":{"period":14,"mult":5.0},"entry_filter_type":"TSI","entry_filter_period":25,
     "exit_strategy":"QQE","exit_params":{"rsi_period":14,"smooth":7,"factor":5.0},
     "exit_filter_type":"HMA","exit_filter_period":20},
    {"symbol":"COMP/USDT","timeframe":"1h","entry_strategy":"Supertrend",
     "entry_params":{"period":14,"mult":3.0},"entry_filter_type":"VWMA","entry_filter_period":100,
     "exit_strategy":"Supertrend","exit_params":{"period":14,"mult":4.0}},
    {"symbol":"BCH/USDT","timeframe":"1h","entry_strategy":"QQE",
     "entry_params":{"rsi_period":14,"smooth":7,"factor":5.0},"entry_filter_type":"VWMA","entry_filter_period":14,
     "exit_strategy":"Supertrend","exit_params":{"period":14,"mult":3.0},
     "exit_filter_type":"TSI","exit_filter_period":25},
    {"symbol":"LINK/USDT","timeframe":"1h","entry_strategy":"DEMA_CROSS",
     "entry_params":{"fast":8,"slow":21},"exit_strategy":"TMA_CROSS","exit_params":{"fast":12,"slow":38}},
    {"symbol":"SOL/USDT","timeframe":"1h","entry_strategy":"Supertrend",
     "entry_params":{"period":14,"mult":3.0},"entry_filter_type":"VWMA","entry_filter_period":50,
     "exit_strategy":"Supertrend","exit_params":{"period":20,"mult":5.0}},
    {"symbol":"DOGE/USDT","timeframe":"1h","entry_strategy":"TMA_CROSS",
     "entry_params":{"fast":2,"slow":5},"entry_filter_type":"VWMA","entry_filter_period":7,
     "exit_strategy":"TMA_CROSS","exit_params":{"fast":8,"slow":21}},
    {"symbol":"AVAX/USDT","timeframe":"1h","entry_strategy":"Supertrend",
     "entry_params":{"period":14,"mult":3.0},"entry_filter_type":"TSI","entry_filter_period":25,
     "exit_strategy":"Supertrend","exit_params":{"period":20,"mult":5.0}},
    {"symbol":"NEAR/USDT","timeframe":"30m","entry_strategy":"Supertrend",
     "entry_params":{"period":14,"mult":4.0},"entry_filter_type":"VWMA","entry_filter_period":100,
     "exit_strategy":"Supertrend","exit_params":{"period":14,"mult":3.0}},
]
VESPA_CONFIGS=[{"symbol":s,"timeframe":"4h","entry_strategy":"VESPA","entry_params":p,
    "exit_strategy":"VESPA","exit_params":p} for s,p in [
    ("FET/USDT",{"vlen":16,"vsm":8,"fast":13,"slow":36,"thr":0.028}),
    ("INJ/USDT",{"vlen":16,"vsm":8,"fast":20,"slow":50,"thr":0.028}),
    ("AVAX/USDT",{"vlen":30,"vsm":12,"fast":13,"slow":36,"thr":0.028}),
    ("ADA/USDT",{"vlen":16,"vsm":8,"fast":20,"slow":50,"thr":0.028}),
    ("BCH/USDT",{"vlen":20,"vsm":12,"fast":18,"slow":45,"thr":0.028}),
    ("ETH/USDT",{"vlen":40,"vsm":12,"fast":13,"slow":36,"thr":0.028})]]

def _filt(sym,ftype,**kw):
    ep={"filter_type":ftype,**kw}
    return {"symbol":sym,"timeframe":"4h","entry_strategy":"FILTER","entry_params":ep,
            "exit_strategy":"FILTER","exit_params":dict(ep)}

FILTER_CONFIGS=[
    _filt("BCH/USDT","ATR_ST",atr_period=10,st_mult=2.0,atr_filter=1.0,sens="NS"),
    _filt("COMP/USDT","ATR_RSI",atr_period=10,rsi_period=7,rsi_ob=75,rsi_os=25,atr_mult=1.0,sens="NS"),
    _filt("RUNE/USDT","ATR_ST",atr_period=10,st_mult=2.0,atr_filter=1.3,sens="VVVS"),
    _filt("AAVE/USDT","ATR_ST",atr_period=10,st_mult=3.0,atr_filter=1.0,sens="VVS"),
    _filt("UNI/USDT","ATR_RSI",atr_period=14,rsi_period=7,rsi_ob=65,rsi_os=35,atr_mult=1.0,sens="NS"),
    _filt("IMX/USDT","ATR_RSI",atr_period=10,rsi_period=14,rsi_ob=75,rsi_os=25,atr_mult=1.0,sens="NS"),
    _filt("SNX/USDT","ATR_RSI",atr_period=10,rsi_period=7,rsi_ob=65,rsi_os=35,atr_mult=1.0,sens="NS"),
    _filt("DOGE/USDT","ATR_ST",atr_period=14,st_mult=3.0,atr_filter=0.7,sens="VS"),
    _filt("AVAX/USDT","ATR_ST",atr_period=14,st_mult=2.5,atr_filter=1.0,sens="VS"),
    _filt("MAGIC/USDT","ATR_RSI",atr_period=10,rsi_period=7,rsi_ob=75,rsi_os=25,atr_mult=1.0,sens="NS"),
    _filt("APT/USDT","ATR_ADX",atr_period=10,adx_period=20,adx_thresh=30,atr_mult=1.0,sens="VVVVS"),
    _filt("NEO/USDT","ATR_ADX",atr_period=10,adx_period=14,adx_thresh=30,atr_mult=1.0,sens="VVS"),
    _filt("ETH/USDT","ATR_ST",atr_period=10,st_mult=3.0,atr_filter=0.7,sens="VVVVS"),
    _filt("SOL/USDT","ATR_ADX",atr_period=10,adx_period=14,adx_thresh=20,atr_mult=1.0,sens="VVS"),
    _filt("ENS/USDT","ATR_ST",atr_period=14,st_mult=2.0,atr_filter=1.0,sens="VVS"),
    _filt("OP/USDT","ATR_ST",atr_period=14,st_mult=2.5,atr_filter=0.7,sens="VVVVS"),
    _filt("LINK/USDT","ATR_ST",atr_period=10,st_mult=2.0,atr_filter=1.0,sens="S"),
    _filt("FIL/USDT","ATR_ADX",atr_period=10,adx_period=20,adx_thresh=30,atr_mult=1.0,sens="S")]

PORTFOLIO_CONFIGS=[
    {"symbol":"HBAR/USDT","timeframe":"4h","entry_strategy":"PORTFOLIO",
     "entry_params":{"side":"BOTH","entry_filters":("qqe","macd","kijun"),
         "filter_params":{"qqe":{"qqe_rsi":7,"qqe_sf":1,"qqe_th":50},
                          "macd":{"macd_fast":2,"macd_sig":2,"macd_slow":8},
                          "kijun":{"kijun_p":50}}},
     "exit_strategy":"NONE","exit_params":{},"atr_mult_sl":2.5,"atr_mult_tp":5.0},
    {"symbol":"FLOKI/USDT","timeframe":"4h","entry_strategy":"PORTFOLIO",
     "entry_params":{"side":"BOTH","entry_filters":("cov","hma","kijun"),
         "filter_params":{"cov":{"cov_n":20},"hma":{"hma_fast":20,"hma_slow":50},"kijun":{"kijun_p":50}}},
     "exit_strategy":"NONE","exit_params":{},"atr_mult_sl":2.5,"atr_mult_tp":5.0},
    {"symbol":"SEI/USDT","timeframe":"4h","entry_strategy":"PORTFOLIO",
     "entry_params":{"side":"BOTH","entry_filters":("cov","hma","kijun"),
         "filter_params":{"cov":{"cov_n":20},"hma":{"hma_fast":20,"hma_slow":50},"kijun":{"kijun_p":50}}},
     "exit_strategy":"NONE","exit_params":{},"atr_mult_sl":2.5,"atr_mult_tp":5.0},
    {"symbol":"MINA/USDT","timeframe":"4h","entry_strategy":"PORTFOLIO",
     "entry_params":{"side":"BOTH","entry_filters":("cov","hma","kijun"),
         "filter_params":{"cov":{"cov_n":20},"hma":{"hma_fast":20,"hma_slow":50},"kijun":{"kijun_p":50}}},
     "exit_strategy":"NONE","exit_params":{},"atr_mult_sl":2.5,"atr_mult_tp":5.0},
    {"symbol":"ETH/USDT","timeframe":"4h","entry_strategy":"PORTFOLIO",
     "entry_params":{"side":"BOTH","entry_filters":("qqe","hma","kijun"),
         "filter_params":{"qqe":{"qqe_rsi":7,"qqe_sf":1,"qqe_th":50},
                          "hma":{"hma_fast":20,"hma_slow":50},"kijun":{"kijun_p":50}}},
     "exit_strategy":"NONE","exit_params":{},"atr_mult_sl":2.5,"atr_mult_tp":5.0}]

def _v17(sym,sub,sub_p,w):
    return {"symbol":sym,"timeframe":"1d","entry_strategy":"V17",
            "entry_params":{"sub_strategy":sub,"sub_params":sub_p,"weight":w,
                            "require_btc_regime":True,"require_weekly":True},
            "exit_strategy":"NONE","exit_params":{},
            "atr_mult_sl":3.0,"atr_mult_tp":20.0,"use_tp":False}

V17_CONFIGS=[
    _v17("CRO/USDT","Bollinger",{"bb_len":20,"bb_std":2.0,"trend_len":200},0.191),
    _v17("ELF/USDT","Donchian",{"donchian_len":20,"exit_len":10,"trend_len":200},0.099),
    _v17("LRC/USDT","MACD",{"fast":12,"slow":26,"signal":9,"trend_len":200},0.110),
    _v17("VET/USDT","MACD",{"fast":12,"slow":26,"signal":9,"trend_len":200},0.152),
    _v17("GT/USDT","Donchian",{"donchian_len":20,"exit_len":10,"trend_len":200},0.075),
    _v17("BTC/USDT","Donchian",{"donchian_len":20,"exit_len":10,"trend_len":200},0.048),
    _v17("BTT/USDT","MACD",{"fast":12,"slow":26,"signal":9,"trend_len":200},0.097),
    _v17("BNB/USDT","MACD",{"fast":12,"slow":26,"signal":9,"trend_len":200},0.133),
    _v17("STX/USDT","SmartB&H",{"trend_len":200},0.048),
    _v17("ONE/USDT","MACD",{"fast":12,"slow":26,"signal":9,"trend_len":200},0.048)]

BEST_CONFIGS=ORIGINAL_CONFIGS+VESPA_CONFIGS+FILTER_CONFIGS+PORTFOLIO_CONFIGS+V17_CONFIGS

# ============ CLIENT & CACHE ============
config=Configuration(key=API_KEY,secret=API_SECRET,host=GATE_HOST)
futures_api=FuturesApi(ApiClient(config))

_contracts_cache,_specs_cache={},{}
_candles_cache={}
_btc_daily_cache={"ts":0,"df":None}
_positions_cache={"ts":0,"data":None}
_account_ok=False

for f in (STATE_FILE,COOLDOWN_FILE,STRATEGY_STATS_FILE,POSITION_META_FILE):
    if not os.path.exists(f):
        with open(f,"w") as fp: json.dump({},fp)

def load_json(fp):
    try:
        with open(fp) as f: return json.load(f)
    except: return {}
def save_json(fp,d):
    try:
        with open(fp,"w") as f: json.dump(d,f,indent=2)
    except Exception as e: print(f"  ⚠️ save {fp}: {e}")
def save_position_meta(contract,meta):
    m=load_json(POSITION_META_FILE) or {}; m[contract]=meta; save_json(POSITION_META_FILE,m)
def get_position_meta(contract):
    return (load_json(POSITION_META_FILE) or {}).get(contract,{})
def clear_position_meta(contract):
    m=load_json(POSITION_META_FILE) or {}
    if contract in m: del m[contract]; save_json(POSITION_META_FILE,m)

# ============ INDICATORS ============
def atr(df,p=14):
    h,l,c=df["high"],df["low"],df["close"]
    tr=pd.concat([h-l,(h-c.shift()).abs(),(l-c.shift()).abs()],axis=1).max(axis=1)
    return tr.ewm(alpha=1/p,adjust=False).mean()
def rsi(s,p=14):
    d=s.diff()
    g=d.clip(lower=0).ewm(alpha=1/p,adjust=False).mean()
    lo=(-d.clip(upper=0)).ewm(alpha=1/p,adjust=False).mean()
    return 100-100/(1+g/lo.replace(0,np.nan))
def ema(s,p): return s.ewm(span=int(p),adjust=False).mean()
def sma(s,p): return s.rolling(int(p)).mean()
def wma(s,p):
    p=int(p); w=np.arange(1,p+1)
    return s.rolling(p).apply(lambda x: np.dot(x,w)/w.sum(),raw=True)
def hma(s,p):
    p=max(2,int(p))
    return wma(2*wma(s,max(p//2,1))-wma(s,p),max(1,int(np.sqrt(p))))
def dema(s,p):
    e1=ema(s,p); return 2*e1-ema(e1,p)
def tma(s,p):
    p=int(p); h=(p+1)//2 if p%2 else p//2+1
    return s.rolling(h).mean().rolling(h).mean()
def vwma(close,volume,p):
    return (close*volume).rolling(p).sum()/volume.rolling(p).sum()

def supertrend(df,period=10,mult=3.0):
    h,l,c=df["high"].values,df["low"].values,df["close"].values
    a=atr(df,period).values; hl2=(h+l)/2.0
    up,lo=hl2+mult*a,hl2-mult*a
    n=len(c); fu,fl=np.full(n,np.nan),np.full(n,np.nan); trend=np.ones(n,dtype=int)
    for i in range(int(period),n):
        if np.isnan(up[i]): continue
        if np.isnan(fu[i-1]):
            fu[i],fl[i]=up[i],lo[i]; trend[i]=1 if c[i]>fl[i] else -1; continue
        fu[i]=up[i] if (up[i]<fu[i-1] or c[i-1]>fu[i-1]) else fu[i-1]
        fl[i]=lo[i] if (lo[i]>fl[i-1] or c[i-1]<fl[i-1]) else fl[i-1]
        trend[i]=(-1 if c[i]<fl[i] else 1) if trend[i-1]==1 else (1 if c[i]>fu[i] else -1)
    return pd.Series(trend,index=df.index)

def qqe(df,rsi_p=14,smooth=5,factor=4.236):
    c=df["close"]; r=rsi(c,rsi_p)
    rma=r.ewm(span=smooth,adjust=False).mean()
    atr_r=rma.diff().abs().ewm(alpha=1/(2*rsi_p-1),adjust=False).mean()
    dar=atr_r*factor; n=len(c)
    trend=np.zeros(n,dtype=int); trend[0]=1
    lb,sb=np.full(n,np.nan),np.full(n,np.nan)
    lb[0],sb[0]=rma.iloc[0]-dar.iloc[0],rma.iloc[0]+dar.iloc[0]
    rn,dn=rma.values,dar.values
    for i in range(1,n):
        nl,ns=rn[i]-dn[i],rn[i]+dn[i]
        lb[i]=max(lb[i-1],nl) if (rn[i-1]>lb[i-1] and rn[i]>lb[i-1]) else nl
        sb[i]=min(sb[i-1],ns) if (rn[i-1]<sb[i-1] and rn[i]<sb[i-1]) else ns
        if rn[i]>sb[i-1]: trend[i]=1
        elif rn[i]<lb[i-1]: trend[i]=-1
        else: trend[i]=trend[i-1]
    return pd.Series(trend,index=df.index)

def tsi(s,long=25,short=13):
    m=s.diff(); am=m.abs()
    sm=m.ewm(span=long,adjust=False).mean().ewm(span=short,adjust=False).mean()
    sa=am.ewm(span=long,adjust=False).mean().ewm(span=short,adjust=False).mean()
    return 100*(sm/sa)

def adx(df,n=14):
    high,low,close=df["high"],df["low"],df["close"]
    up,dn=high.diff(),-low.diff()
    plus=up.where((up>dn)&(up>0),0.0); minus=dn.where((dn>up)&(dn>0),0.0)
    tr=pd.concat([high-low,(high-close.shift()).abs(),(low-close.shift()).abs()],axis=1).max(axis=1)
    atr_=tr.ewm(alpha=1/n,adjust=False).mean()
    pdi=100*plus.ewm(alpha=1/n,adjust=False).mean()/atr_.replace(0,np.nan)
    mdi=100*minus.ewm(alpha=1/n,adjust=False).mean()/atr_.replace(0,np.nan)
    dx=100*(pdi-mdi).abs()/(pdi+mdi).replace(0,np.nan)
    return dx.ewm(alpha=1/n,adjust=False).mean()

def _wma_np(a,n):
    w=np.arange(n,0,-1).astype(float); o=np.full(len(a),np.nan)
    if len(a)>=n: o[n-1:]=np.convolve(a,w,"valid")/w.sum()
    return o
def hma_series(s,n):
    a=s.values.astype(float); h=max(int(n/2),1); r=max(int(np.sqrt(n)),1)
    d=2*_wma_np(a,h)-_wma_np(a,n); o=np.full(len(a),np.nan)
    if len(a)-n+1>=r:
        o[n+r-2:]=np.convolve(d[n-1:],np.arange(r,0,-1).astype(float),"valid")/np.arange(r,0,-1).sum()
    return pd.Series(o,index=s.index)

def vespa_nv(df,L=20,S=12):
    o,c,h,l,v=df["open"],df["close"],df["high"],df["low"],df["volume"].fillna(1)
    g=o-c.shift(1); b=(c-o).abs(); w=(h-l)-b; up=c>o
    bull=w+np.where(up,b,0)+g.clip(lower=0)
    bear=w+np.where(up,0,b)+(-g).clip(lower=0)
    r=bull+bear; bs=np.where(r>0,bull/r,0.5)
    dem=pd.Series(_wma_np(_wma_np((bs*v).values,L),S),index=df.index)
    sup=pd.Series(_wma_np(_wma_np(((1-bs)*v).values,L),S),index=df.index)
    return dem-sup

def io_pat(df):
    oo=((df["high"]>=df["high"].shift(1))&(df["low"]<=df["low"].shift(1))&
        (df["high"].shift(1)>=df["high"].shift(2))&(df["low"].shift(1)<=df["low"].shift(2)))
    ii=((df["high"]<=df["high"].shift(1))&(df["low"]>=df["low"].shift(1))&
        (df["high"].shift(1)<=df["high"].shift(2))&(df["low"].shift(1)>=df["low"].shift(2)))
    ioi=((df["high"]<=df["high"].shift(1))&(df["low"]>=df["low"].shift(1))&
         (df["high"].shift(1)>=df["high"].shift(2))&(df["low"].shift(1)<=df["low"].shift(2)))
    return oo.fillna(False),ii.fillna(False),ioi.fillna(False)

def sniper_signals(df,mild_ob,maj_ob,mild_os,maj_os):
    ap=(df["high"]+df["low"]+df["close"])/3
    esa=ema(ap,20); d=ema((ap-esa).abs(),20)
    ci=(ap-esa)/(0.015*d.replace(0,np.nan))
    wt1=ema(ci,30); wt2=sma(wt1,2)
    cross=((wt1>wt2)&(wt1.shift(1)<=wt2.shift(1)))|((wt1<wt2)&(wt1.shift(1)>=wt2.shift(1)))
    long1=(wt1<mild_os)&(wt1>maj_os); short1=(wt1>mild_ob)&(wt1<maj_ob)
    long2=wt1<maj_os; short2=wt1>maj_ob
    lng=((long1&cross)|(long2&cross)).fillna(False)
    sht=((short1&cross)|(short2&cross)).fillna(False)
    both=lng&sht
    return (lng&~both),(sht&~both)

SENS_MAP={"VVVVS":dict(mild_ob=10,maj_ob=25,mild_os=-10,maj_os=-25),
    "VVVS":dict(mild_ob=15,maj_ob=32,mild_os=-18,maj_os=-35),
    "VVS":dict(mild_ob=20,maj_ob=40,mild_os=-28,maj_os=-45),
    "VS":dict(mild_ob=25,maj_ob=48,mild_os=-38,maj_os=-50),
    "S":dict(mild_ob=30,maj_ob=55,mild_os=-50,maj_os=-55),
    "NS":dict(mild_ob=42,maj_ob=65,mild_os=-60,maj_os=-68)}

def atr_percentile(atr_s,look=100):
    if atr_s is None or len(atr_s)<20: return 0.5
    w=atr_s.iloc[-look:] if len(atr_s)>=look else atr_s
    return float((w<=float(atr_s.iloc[-1])).mean())
def adaptive_sl_tp_mult(df,base_sl=ATR_MULT_SL_BASE,base_tp=ATR_MULT_TP_BASE):
    a=atr(df,14); pct=atr_percentile(a,100); scale=0.85+0.30*pct
    return base_sl*scale,base_tp*scale,float(a.iloc[-1]),pct

# ============ SIGNALS ============
def apply_filter_mask(df,params):
    ftype=params.get("filter_type","ATR_ST")
    atr_s=atr(df,params.get("atr_period",14))
    if ftype=="ATR_ST":
        st=supertrend(df,params.get("atr_period",14),params.get("st_mult",2.5))
        vol_ok=atr_s>=atr_s.rolling(50).mean()*params.get("atr_filter",1.0)
        return ((st==1)&vol_ok).fillna(False),((st==-1)&vol_ok).fillna(False)
    if ftype=="ATR_RSI":
        rv=rsi(df["close"],params.get("rsi_period",14))
        vol_ok=atr_s>=atr_s.rolling(50).mean()*params.get("atr_mult",1.0)
        return ((rv<params.get("rsi_os",30))&vol_ok).fillna(False),((rv>params.get("rsi_ob",70))&vol_ok).fillna(False)
    if ftype=="ATR_ADX":
        av=adx(df,params.get("adx_period",14))
        strong=av>=params.get("adx_thresh",25)
        vol_ok=atr_s>=atr_s.rolling(50).mean()*params.get("atr_mult",1.0)
        return (strong&vol_ok&(df["close"]>df["close"].shift(1))).fillna(False),\
               (strong&vol_ok&(df["close"]<df["close"].shift(1))).fillna(False)
    return pd.Series(False,index=df.index),pd.Series(False,index=df.index)

def get_filter_signals(df,params):
    sens=SENS_MAP.get(params.get("sens","S"),SENS_MAP["S"])
    ls,ss=sniper_signals(df,**sens)
    lf,sf=apply_filter_mask(df,params)
    L,S=ls&lf,ss&sf
    sig=np.zeros(len(df),dtype=int)
    sig[(L&~L.shift(1).fillna(False)).values]=1
    sig[(S&~S.shift(1).fillna(False)).values]=-1
    return sig

def get_portfolio_signals(df,params):
    close=df["close"]; cv=close.values
    e200=ema(close,200).values
    filters=params.get("entry_filters",("qqe","macd","kijun"))
    fp=params.get("filter_params",{})
    longs,shorts=[],[]
    for fname in filters:
        if fname=="qqe":
            p=fp.get("qqe",{}); r=rsi(close,p.get("qqe_rsi",7))
            rma=r.ewm(span=2*p.get("qqe_sf",1)-1,adjust=False).mean()
            hi=float(p.get("qqe_th",50)); lo=100-hi
            l=(r>rma)&(r.shift(1)<=rma.shift(1))&(r>hi)
            s=(r<rma)&(r.shift(1)>=rma.shift(1))&(r<lo)
        elif fname=="macd":
            p=fp.get("macd",{})
            m=ema(close,p.get("macd_fast",2))-ema(close,p.get("macd_slow",8))
            sg=m.ewm(span=p.get("macd_sig",2),adjust=False).mean()
            l=(m>sg)&(m.shift(1)<=sg.shift(1)); s=(m<sg)&(m.shift(1)>=sg.shift(1))
        elif fname=="kijun":
            p=fp.get("kijun",{})
            k=(df["high"].rolling(p.get("kijun_p",50)).max()+df["low"].rolling(p.get("kijun_p",50)).min())/2
            l=close>k; s=close<k
        elif fname=="cov":
            p=fp.get("cov",{}); n=p.get("cov_n",20)
            ma=close.rolling(n).mean(); sd=close.rolling(n).std()
            cov=sd/(ma+1e-10); med=cov.rolling(n*3).median()
            l=cov<med; s=cov>=med
        elif fname=="hma":
            p=fp.get("hma",{})
            hf,hs=hma(close,p.get("hma_fast",20)),hma(close,p.get("hma_slow",50))
            l=hf>hs; s=hf<hs
        else: continue
        longs.append(l.fillna(False).values); shorts.append(s.fillna(False).values)
    if not longs: return np.zeros(len(df),dtype=int)
    L=np.stack(longs,0).sum(0)>=len(longs)//2+1
    S=np.stack(shorts,0).sum(0)>=len(shorts)//2+1
    with np.errstate(invalid="ignore"):
        L=L&(cv>e200); S=S&(cv<e200)
    side=params.get("side","BOTH")
    if side=="LONG": S[:]=False
    if side=="SHORT": L[:]=False
    sig=np.zeros(len(df),dtype=int)
    Lp=np.concatenate([[False],L[:-1]]); Sp=np.concatenate([[False],S[:-1]])
    sig[L&~Lp]=1; sig[S&~Sp]=-1
    return sig

def resolve_contract(symbol):
    alt=f"{symbol.split('/')[0]}_USDT"
    for c in get_contracts():
        if c.name==alt: return alt
    return None
def get_contracts():
    if "usdt" not in _contracts_cache:
        try: _contracts_cache["usdt"]=futures_api.list_futures_contracts("usdt")
        except: _contracts_cache["usdt"]=[]
    return _contracts_cache["usdt"]
def get_contract_specs(contract):
    if contract in _specs_cache: return _specs_cache[contract]
    for c in get_contracts():
        if c.name==contract:
            sp={"quanto_multiplier":float(c.quanto_multiplier),
                "order_size_min":int(c.order_size_min),
                "order_size_max":int(c.order_size_max),
                "order_price_round":float(getattr(c,"order_price_round",0.0001) or 0.0001)}
            _specs_cache[contract]=sp; return sp
    return {"quanto_multiplier":1.0,"order_size_min":1,"order_size_max":MAX_CONTRACTS,"order_price_round":0.0001}
def round_to_tick(p,t):
    return p if t<=0 else round(p/t)*t

def drop_forming(df,tf):
    if df is None or len(df)<3 or not USE_CLOSED_BARS_ONLY: return df
    sec=TF_SECONDS.get(tf,3600)
    try:
        if time.time()<int(df.index[-1].timestamp())+sec-1:
            return df.iloc[:-1].copy()
    except: pass
    return df

def fetch_candles(contract,tf,limit=400):
    key=(contract,tf); now=time.time()
    if key in _candles_cache:
        ts,df=_candles_cache[key]
        if now-ts<CANDLE_CACHE_TTL: return df
    try:
        r=requests.get(f"{GATE_HOST}/futures/usdt/candlesticks",
            params={"contract":contract,"interval":tf,"limit":limit},timeout=15)
        if r.status_code!=200: return None
        data=r.json()
        if not data or len(data)<80: return None
        df=pd.DataFrame(data)
        df["t"]=pd.to_datetime(df["t"].astype(int),unit="s",utc=True)
        df=df.set_index("t").sort_index()
        for col in ["o","h","l","c","v"]: df[col]=df[col].astype(float)
        df=df.rename(columns={"o":"open","h":"high","l":"low","c":"close","v":"volume"})
        df=drop_forming(df,tf)
        if df is None or len(df)<MIN_BARS: return None
        _candles_cache[key]=(now,df); return df
    except: return None

def get_btc_daily():
    global _btc_daily_cache
    now=time.time()
    if _btc_daily_cache["df"] is not None and now-_btc_daily_cache["ts"]<1800:
        return _btc_daily_cache["df"]
    c=resolve_contract("BTC/USDT")
    if not c: return None
    d=fetch_candles(c,"1d",500)
    if d is not None: _btc_daily_cache={"ts":now,"df":d}
    return d

def get_ma_cross(df,ma,fast,slow):
    c=df["close"]
    fn={"WMA":wma,"DEMA":dema,"TMA":tma,"HMA":hma}.get(ma,ema)
    f,s=fn(c,fast),fn(c,slow)
    sig=np.zeros(len(df),dtype=int)
    sig[(f>s)&(f.shift(1)<=s.shift(1))]=1
    sig[(f<s)&(f.shift(1)>=s.shift(1))]=-1
    return sig

def get_vespa_signals(df,params):
    vlen,vsm=params.get("vlen",20),params.get("vsm",12)
    fast,slow=params.get("fast",16),params.get("slow",40)
    thr,vwp=params.get("thr",0.028),params.get("vw_period",100)
    NV=vespa_nv(df,vlen,vsm)
    HF,HS=hma_series(df["close"],fast),hma_series(df["close"],slow)
    OO,II,IOI=io_pat(df)
    VW=(df["close"]*df["volume"]).rolling(vwp).sum()/df["volume"].rolling(vwp).sum()
    try:
        htf=df.resample("1D").agg({"open":"first","high":"max","low":"min","close":"last","volume":"sum"}).dropna()
        NVH=vespa_nv(htf,max(5,vlen//2),max(3,vsm//2)).reindex(df.index,method="ffill") if len(htf)>20 else pd.Series(0.0,index=df.index)
    except: NVH=pd.Series(0.0,index=df.index)
    L=(NV>thr)&(HF>HS)&(II|IOI)&(df["close"]>VW)&(NVH>thr*0.65)
    S=(NV<-thr)&(HF<HS)&OO&(df["close"]<VW)&(NVH<-thr*0.65)
    sig=np.zeros(len(df),dtype=int)
    sig[(L&~L.shift(1).fillna(False)).values]=1
    sig[(S&~S.shift(1).fillna(False)).values]=-1
    return sig

def get_strategy_signals(df,strat_type,params):
    if strat_type=="PORTFOLIO": return get_portfolio_signals(df,params)
    if strat_type=="VESPA": return get_vespa_signals(df,params)
    if strat_type=="FILTER": return get_filter_signals(df,params)
    if strat_type=="V17": return get_v17_entry_signal(df,params,params.get("_btc_df"))
    if strat_type in ("WMA_CROSS","DEMA_CROSS","TMA_CROSS","HMA_CROSS"):
        return get_ma_cross(df,strat_type.replace("_CROSS",""),params["fast"],params["slow"])
    close=df["close"]; sig=np.zeros(len(df),dtype=int)
    if strat_type=="MACD":
        macd=ema(close,params["fast"])-ema(close,params["slow"])
        sg=macd.ewm(span=params["signal"],adjust=False).mean(); hist=macd-sg
        st=supertrend(df,10,3.0)
        sig[((hist>0)&(hist.shift(1)<=0)&(st==1)).values]=1
        sig[((hist<0)&(hist.shift(1)>=0)&(st==-1)).values]=-1
    elif strat_type=="QQE":
        q=qqe(df,params["rsi_period"],params["smooth"],params["factor"])
        sig[((q==1)&(q.shift(1)==-1)).values]=1
        sig[((q==-1)&(q.shift(1)==1)).values]=-1
    elif strat_type=="Supertrend":
        st=supertrend(df,params["period"],params["mult"])
        sig[((st==1)&(st.shift(1)==-1)).values]=1
        sig[((st==-1)&(st.shift(1)==1)).values]=-1
    elif strat_type=="Volume":
        vma=df["volume"].rolling(params["ma_period"]).mean()
        vok=df["volume"]>params["vol_mult"]*vma
        b=(vok&(close>close.shift(1))).fillna(False)
        s=(vok&(close<close.shift(1))).fillna(False)
        sig[(b&~b.shift(1).fillna(False)).values]=1
        sig[(s&~s.shift(1).fillna(False)).values]=-1
    elif strat_type=="SmartB&H":
        t=sma(close,int(params.get("trend_len",200)))
        b=(close>t).fillna(False); s=(close<t).fillna(False)
        sig[(b&~b.shift(1).fillna(False)).values]=1
        sig[(s&~s.shift(1).fillna(False)).values]=-1
    elif strat_type=="Bollinger":
        bl,bs=int(params.get("bb_len",20)),float(params.get("bb_std",2.0))
        mid=close.rolling(bl).mean(); upper=mid+bs*close.rolling(bl).std()
        t=sma(close,int(params.get("trend_len",200)))
        b=((close>upper)&(close>t)).fillna(False)
        s=((close<mid)|(close<t)).fillna(False)
        sig[(b&~b.shift(1).fillna(False)).values]=1
        sig[(s&~s.shift(1).fillna(False)).values]=-1
    elif strat_type=="Donchian":
        n=int(params.get("donchian_len",20))
        up=df["high"].rolling(n).max().shift(1)
        dn=df["low"].rolling(n).min().shift(1)
        t=sma(close,int(params.get("trend_len",200)))
        b=((close>up)&(close>t)).fillna(False)
        s=((close<dn)|(close<t)).fillna(False)
        sig[(b&~b.shift(1).fillna(False)).values]=1
        sig[(s&~s.shift(1).fillna(False)).values]=-1
    return sig

def get_v17_entry_signal(df,params,btc_df):
    sub_sig=get_strategy_signals(df,params.get("sub_strategy","Donchian"),params.get("sub_params",{})).copy()
    if params.get("require_btc_regime",True) and btc_df is not None:
        try:
            btc_bull=(btc_df["close"]>btc_df["close"].rolling(200).mean()).reindex(df.index,method="ffill").fillna(True).values
            sub_sig[(sub_sig==1)&(~btc_bull)]=0
            if V17_SUPPRESS_SHORT_IN_BTC_BULL:
                sub_sig[(sub_sig==-1)&btc_bull]=0
        except: pass
    if params.get("require_weekly",True):
        try:
            w=df["close"].resample("W").last()
            wb=(w>w.rolling(20).mean()).reindex(df.index,method="ffill").fillna(True).values
            sub_sig[(sub_sig==1)&(~wb)]=0
        except: pass
    return sub_sig

def get_v17_exit_reason(df,params,pos,since_idx,btc_df,atr_s):
    N=3
    if len(atr_s)>max(since_idx,2) and atr_s.iloc[-1]>0:
        px=float(df["close"].iloc[-1]); a=float(atr_s.iloc[-1])
        i0=min(since_idx,len(df)-3)
        if pos>0 and px<float(df["high"].iloc[i0:].max())-2.0*a: return "v17_atr_trail"
        if pos<0 and px>float(df["low"].iloc[i0:].min())+2.0*a: return "v17_atr_trail"
    if params.get("require_btc_regime",True) and btc_df is not None:
        try:
            sma200=btc_df["close"].rolling(200).mean()
            bear=(btc_df["close"]<sma200).reindex(df.index,method="ffill").fillna(False).values
            bull=(btc_df["close"]>sma200).reindex(df.index,method="ffill").fillna(False).values
            if pos>0 and len(bear)>=N and bool(np.all(bear[-N:])): return "btc_regime_bearish"
            if pos<0 and len(bull)>=N and bool(np.all(bull[-N:])): return "btc_regime_bullish"
        except: pass
    if params.get("require_weekly",True):
        try:
            w=df["close"].resample("W").last(); ws=w.rolling(20).mean()
            bear=(w<ws).reindex(df.index,method="ffill").fillna(False).values
            bull=(w>ws).reindex(df.index,method="ffill").fillna(False).values
            if pos>0 and len(bear)>=N and bool(np.all(bear[-N:])): return "weekly_bearish"
            if pos<0 and len(bull)>=N and bool(np.all(bull[-N:])): return "weekly_bullish"
        except: pass
    return None

def compute_filter_val(df,ftype,period):
    if not ftype or ftype=="NONE": return None
    c=df["close"]
    if ftype=="HMA": return hma(c,period)
    if ftype=="DEMA": return dema(c,period)
    if ftype=="VWMA": return vwma(c,df["volume"],period)
    if ftype=="TSI": return tsi(c)
    return None

def apply_filter(sig,close,fval,ftype):
    if fval is None or not ftype or ftype=="NONE": return sig
    ca=np.asarray(close); fa=np.asarray(fval if not hasattr(fval,"values") else fval.values)
    bull,bear=(fa>0,fa<0) if ftype=="TSI" else (ca>fa,ca<fa)
    out=sig.copy()
    out[(sig==1)&(~bull)]=0
    out[(sig==-1)&(~bear)]=0
    return out

def get_last_signal(df,strat,params,ftype="NONE",fperiod=0):
    raw=get_strategy_signals(df,strat,params)
    if ftype and ftype!="NONE":
        raw=apply_filter(raw,df["close"],compute_filter_val(df,ftype,fperiod),ftype)
    return int(raw[-1]) if len(raw) else 0

def find_since_idx(df,entry_ts_ms):
    if not entry_ts_ms or entry_ts_ms<=0 or df is None or len(df)==0:
        return max(0,len(df)-1)
    try:
        entry_dt=pd.to_datetime(int(entry_ts_ms),unit="ms",utc=True)
        idx=int(df.index.searchsorted(entry_dt,side="right"))-1
        return int(max(0,min(idx,len(df)-1)))
    except: return max(0,len(df)-1)

def get_exit_fired_since(df,cfg,since_idx,pos):
    if cfg.get("exit_strategy") in (None,"NONE",""): return False
    raw=get_strategy_signals(df,cfg["exit_strategy"],cfg.get("exit_params",{}))
    if cfg.get("exit_filter_type") and cfg["exit_filter_type"]!="NONE":
        raw=apply_filter(raw,df["close"],
            compute_filter_val(df,cfg["exit_filter_type"],cfg.get("exit_filter_period",0)),
            cfg["exit_filter_type"])
    if len(raw)==0: return False
    want=-1 if pos>0 else 1
    return bool(raw[-1]==want)

# ============ STATE ============
def parse_state(val):
    parts=str(val).split("|")
    my_key="|".join(parts[:3]) if len(parts)>=3 else val
    entry_ts=int(parts[3]) if len(parts)>3 and str(parts[3]).lstrip("-").isdigit() else 0
    entry_price=float(parts[4]) if len(parts)>4 else 0.0
    size=int(float(parts[5])) if len(parts)>5 else 0
    mfe_R=float(parts[6]) if len(parts)>6 else 0.0
    scaled=parts[7] if len(parts)>7 else ""
    be_set=parts[8]=="1" if len(parts)>8 else False
    return my_key,entry_ts,entry_price,size,mfe_R,scaled,be_set
def encode_state(my_key,entry_ts,entry_price,size,mfe_R=0.0,scaled="",be_set=False):
    return f"{my_key}|{int(entry_ts)}|{entry_price}|{int(size)}|{float(mfe_R):.4f}|{scaled}|{1 if be_set else 0}"
def scaled_set(s): return set(x for x in str(s).split("+") if x)
def scaled_join(ss): return "+".join(sorted(ss))
def get_strategy_group(tag):
    for g in ("VESPA","FILTER","PORTFOLIO","V17","P3"):
        if g in tag: return g
    return "ORIGINAL"

# ============ CONFIDENCE ENGINE ============
def _clamp(x,a,b): return float(max(a,min(b,x)))
def _tf(m,tf,d): return m.get(tf,d) if isinstance(m,dict) else d
def _R(entry,px,a,long):
    if a<=0 or entry<=0: return 0.0
    return (px-entry)/a if long else (entry-px)/a

def _swings(arr,L=3,R=2,mode="low"):
    a=np.asarray(arr,float); out=[]
    for i in range(L,len(a)-R):
        w=a[i-L:i+R+1]
        if mode=="low" and a[i]<=w.min(): out.append(i)
        if mode=="high" and a[i]>=w.max(): out.append(i)
    return out

def _macd_h(c,f=12,s=26,g=9):
    m=ema(c,f)-ema(c,s); return m-m.ewm(span=g,adjust=False).mean()

def _structure_break_15m_confirm(contract,pos,entry_ts_ms):
    if not contract or not entry_ts_ms or entry_ts_ms<=0: return False,0.0
    try:
        df15=fetch_candles(contract,"15m",200)
        if df15 is None or len(df15)<30: return False,0.0
        i0_15=find_since_idx(df15,entry_ts_ms)
        if i0_15>=len(df15)-3: return False,0.0
        long=pos>0; close15=df15["close"]; px15=float(close15.iloc[-1])
        if long:
            sw=_swings(df15["low"].values[i0_15:],3,2,"low")
            if len(sw)>=2:
                lvl=float(df15["low"].iloc[i0_15+sw[-1]])
                if px15<lvl: return True,10.0
        else:
            sw=_swings(df15["high"].values[i0_15:],3,2,"high")
            if len(sw)>=2:
                lvl=float(df15["high"].iloc[i0_15+sw[-1]])
                if px15>lvl: return True,10.0
    except: pass
    return False,0.0

def calculate_exit_confidence(df,pos,entry,mfe,R,gb,since_idx,tf,group,atr_s,
                               contract=None,entry_ts_ms=0,btc_df=None):
    p=EXIT_TREND if group in TREND_GROUPS else EXIT_MEAN
    long=pos>0; close=df["close"]; high=df["high"]; low=df["low"]; vol=df["volume"]
    px=float(close.iloc[-1]); a=float(atr_s.iloc[-1]); i0=int(max(0,min(since_idx,len(df)-1)))
    score=0.0; max_score=0.0; details=[]; veto_reason=None
    body_last=abs(float(close.iloc[-1])-float(df["open"].iloc[-1]))
    vol_ma=float(vol.rolling(20).mean().iloc[-1]) if len(vol)>20 else 1.0
    vol_last=float(vol.iloc[-1]) if len(vol)>0 else 1.0
    is_choppy=(body_last<0.25*a) and (vol_last<0.8*vol_ma) and (R>0)
    gb_base=p["giveback_force_base"]; gb_min=gb_base*GB_TF_SCALE.get(tf,1.0)
    if mfe>=1.35 and gb>=gb_min:
        gb_score=min(25.0,15.0+(gb-gb_min)/max(gb_min,0.1)*15.0)
        score+=gb_score; details.append(f"gb:{gb_score:.0f}/25")
    max_score+=25.0
    struct_broken=False
    if long:
        sw=_swings(low.values[i0:],3,2,"low")
        if len(sw)>=2:
            lvl=float(low.iloc[i0+sw[-1]])
            if px<lvl: struct_broken=True
    else:
        sw=_swings(high.values[i0:],3,2,"high")
        if len(sw)>=2:
            lvl=float(high.iloc[i0+sw[-1]])
            if px>lvl: struct_broken=True
    if struct_broken:
        score+=25.0; details.append("struct:25/25")
    else:
        details.append("struct:0/25")
        if mfe>=1.35 and gb>=gb_min and not is_choppy: veto_reason="structure_intact_veto"
    max_score+=25.0
    if tf=="1h" and contract:
        sb15,s15_score=_structure_break_15m_confirm(contract,pos,entry_ts_ms)
        if sb15: score+=s15_score; details.append(f"struct15m:+{s15_score:.0f}/10")
        max_score+=10.0
    mom_score=0.0
    rs=rsi(close,14); r0,r1=float(rs.iloc[-1]),float(rs.iloc[-2])
    h=_macd_h(close); h0,h1=float(h.iloc[-1]),float(h.iloc[-2])
    if long:
        if r1>=65 and r0<r1-3: mom_score+=10.0
        if h1>0 and h0<h1*0.7: mom_score+=10.0
        if r0<45: mom_score+=5.0
    else:
        if r1<=35 and r0>r1+3: mom_score+=10.0
        if h1<0 and h0>h1*0.7: mom_score+=10.0
        if r0>55: mom_score+=5.0
    score+=mom_score; max_score+=25.0
    if mom_score>0: details.append(f"mom:{mom_score:.0f}/25")
    ema_score=0.0; e8=ema(close,8); e21=ema(close,21)
    if long:
        if px<float(e21.iloc[-1]): ema_score+=10.0
        if float(e8.iloc[-1])<float(e21.iloc[-1]) and float(e8.iloc[-2])>=float(e21.iloc[-2]): ema_score+=10.0
    else:
        if px>float(e21.iloc[-1]): ema_score+=10.0
        if float(e8.iloc[-1])>float(e21.iloc[-1]) and float(e8.iloc[-2])<=float(e21.iloc[-2]): ema_score+=10.0
    score+=ema_score; max_score+=20.0
    if ema_score>0: details.append(f"ema:{ema_score:.0f}/20")
    vol_score=0.0
    if len(vol)>30:
        vr=vol_last/vol_ma if vol_ma>0 else 1.0
        o=float(df["open"].iloc[-1]); c=float(close.iloc[-1])
        hi=float(high.iloc[-1]); lo=float(low.iloc[-1])
        rng=max(hi-lo,1e-12); body=abs(c-o)
        if long and vr>=1.5 and c<o and body/rng>=0.5: vol_score=15.0
        elif (not long) and vr>=1.5 and c>o and body/rng>=0.5: vol_score=15.0
    score+=vol_score; max_score+=15.0
    if vol_score>0: details.append(f"vol:{vol_score:.0f}/15")
    btc_score=0.0
    if btc_df is not None and len(btc_df)>50:
        b_px=float(btc_df["close"].iloc[-1])
        b_e20=float(ema(btc_df["close"],20).iloc[-1])
        b_e50=float(ema(btc_df["close"],50).iloc[-1])
        if long and b_px<b_e20<b_e50: btc_score=10.0
        elif (not long) and b_px>b_e20>b_e50: btc_score=10.0
    score+=btc_score; max_score+=10.0
    if btc_score>0: details.append(f"btc:{btc_score:.0f}/10")
    max_score+=5.0
    if entry_ts_ms and entry_ts_ms>0:
        age_h=(time.time()*1000-entry_ts_ms)/3.6e6
        t_soft=p["age_soft_h"].get(tf,28)
        if age_h>=t_soft and R<0.25: score+=5.0; details.append("time:5/5")
    confidence=(score/max_score*100.0) if max_score>0 else 0.0
    if veto_reason:
        confidence=min(confidence,55.0); details.append(f"VETO({veto_reason})")
    return confidence,details,veto_reason,is_choppy

# ============ EXIT ENGINE ============
def exit_engine_v6_high_conf(df,pos,entry_px,entry_ts_ms,since_idx,tf="1h",group="ORIGINAL",
                              atr_s=None,scaled=None,be_set=False,mfe_state=0.0,
                              contract=None,btc_df=None):
    p=EXIT_TREND if group in TREND_GROUPS else EXIT_MEAN
    scaled=set(scaled or [])
    if pos==0 or df is None or len(df)<50: return None
    long=pos>0; close,high,low=df["close"],df["high"],df["low"]
    px=float(close.iloc[-1]); entry=float(entry_px)
    if atr_s is None: atr_s=atr(df,14)
    a=float(atr_s.iloc[-1])
    if a<=0 or entry<=0: return None
    i0=int(max(0,min(since_idx,len(df)-1)))
    peak,trough=float(high.iloc[i0:].max()),float(low.iloc[i0:].min())
    R=_R(entry,px,a,long); Rpk=_R(entry,peak if long else trough,a,long)
    mfe=max(Rpk,float(mfe_state or 0)); gb=max(0.0,mfe-R)
    age=((time.time()*1000-entry_ts_ms)/3.6e6) if entry_ts_ms else 0.0
    conf,conf_details,veto,is_choppy=calculate_exit_confidence(
        df,pos,entry,mfe,R,gb,since_idx,tf,group,atr_s,
        contract=contract,entry_ts_ms=entry_ts_ms,btc_df=btc_df)
    if is_choppy and R>0 and conf<p["conf_exit_full"]:
        k=max(p["k_min"],p["tight_k"])
        if long:
            new_trail=peak-k*a; new_trail=max(new_trail,entry+p["be_buf_R"]*a)
            if new_trail>entry and px>new_trail:
                return {"action":"move_sl","new_sl":float(new_trail),"tag":"chop_trail",
                        "mfe":round(mfe,4),"R":round(R,4)}
        else:
            new_trail=trough+k*a; new_trail=min(new_trail,entry-p["be_buf_R"]*a)
            if new_trail<entry and px<new_trail:
                return {"action":"move_sl","new_sl":float(new_trail),"tag":"chop_trail",
                        "mfe":round(mfe,4),"R":round(R,4)}
    if conf>=p["conf_exit_full"]:
        return f"v6.6.1_exit_conf (conf={conf:.0f}% mfe={mfe:.2f} gb={gb:.2f} | {' '.join(conf_details)})"
    elif conf>=p["conf_exit_partial"] and R>=0.5:
        return {"action":"scale","portion":0.50,"tag":"conf_partial",
                "R":round(R,3),"mfe":round(mfe,3),"score":round(conf,1)}
    protect=_tf(p["protect_R"],tf,0.8); stag_age=_tf(p["stag_age_h"],tf,6)
    apct=atr_percentile(atr_s,100)
    vol_f=_clamp(0.85+0.35*apct,0.75,1.35)
    k=p["k0"]*vol_f*np.exp(-p["giveback_decay"]*max(0.0,gb-0.12))
    if mfe>=p["tight_after_mfe"]: k=min(k,p["tight_k"])
    if age>stag_age: k*=0.88
    k=_clamp(k,p["k_min"],p["k_max"])
    for lvl in p["scales"]:
        if lvl["tag"] in scaled: continue
        if R>=float(lvl["R"]):
            if group in TREND_GROUPS and R<float(lvl["R"])+0.15 and conf<50: continue
            return {"action":"scale","portion":float(lvl["portion"]),"tag":lvl["tag"],
                    "R":round(R,3),"mfe":round(mfe,3),"score":round(conf,1)}
    if (not be_set) and R>=p["be_R"]:
        new_sl=entry+p["be_buf_R"]*a if long else entry-p["be_buf_R"]*a
        if (long and px>new_sl) or ((not long) and px<new_sl):
            return {"action":"move_sl","new_sl":float(new_sl),"tag":"breakeven",
                    "R":round(R,3),"mfe":round(mfe,3)}
    return {"action":"hold","mfe":round(mfe,4),"R":round(R,4),"score":round(conf,1)}

# ============ EXCHANGE HELPERS ============
def list_positions_cached(force=False):
    global _positions_cache
    now=time.time()
    if not force and _positions_cache["data"] is not None and now-_positions_cache["ts"]<4:
        return _positions_cache["data"]
    try:
        data=list(futures_api.list_positions("usdt"))
        _positions_cache={"ts":now,"data":data}; return data
    except: return _positions_cache["data"] or []

def get_position_info(contract):
    for p in list_positions_cached():
        if p.contract==contract and int(p.size)!=0:
            ot=int(p.open_time) if getattr(p,"open_time",None) else None
            if ot and ot<1e12: ot*=1000
            return {"size":int(p.size),"entry_price":float(p.entry_price),
                    "mark_price":float(p.mark_price),"unrealised_pnl":float(p.unrealised_pnl),
                    "open_time":ot}
    return None

def margin_of_position(p):
    try:
        sz=abs(int(p.size))
        if sz==0: return 0.0
        specs=get_contract_specs(p.contract)
        return (sz*specs["quanto_multiplier"]*float(p.mark_price))/LEVERAGE
    except: return 0.0

def estimate_open_margin():
    return sum(margin_of_position(p) for p in list_positions_cached() if int(p.size)!=0)
def estimate_symbol_margin(contract):
    for p in list_positions_cached():
        if p.contract==contract: return margin_of_position(p)
    return 0.0

def set_leverage(contract,lev):
    try: futures_api.update_position_leverage("usdt",contract,str(lev))
    except: pass

def place_market_order(contract,size):
    last_err=None
    for i in range(ORDER_RETRIES):
        try:
            futures_api.create_futures_order("usdt",
                FuturesOrder(contract=contract,size=size,price="0",tif="ioc",reduce_only=False))
            print(f"  🧪 {'LONG' if size>0 else 'SHORT'} {contract} {abs(size)}")
            list_positions_cached(force=True); return True
        except Exception as e: last_err=e; time.sleep(0.4*(i+1))
    print(f"  ❌ order: {last_err}"); return False

def close_position_market(contract):
    for i in range(ORDER_RETRIES):
        try:
            futures_api.create_futures_order("usdt",
                FuturesOrder(contract=contract,size=0,price="0",tif="ioc",reduce_only=True,close=True))
            print(f"  🧪 CLOSE {contract}")
            list_positions_cached(force=True); return
        except Exception as e:
            if i==ORDER_RETRIES-1: print(f"  ❌ close: {e}")
            time.sleep(0.3*(i+1))

def place_reduce_only(contract,signed_size):
    for i in range(ORDER_RETRIES):
        try:
            futures_api.create_futures_order("usdt",
                FuturesOrder(contract=contract,size=int(signed_size),price="0",tif="ioc",reduce_only=True))
            list_positions_cached(force=True); return True
        except Exception as e:
            if i==ORDER_RETRIES-1: print(f"  ⚠️ partial: {e}")
            time.sleep(0.3*(i+1))
    return False

def cancel_price_orders(contract):
    try:
        for o in futures_api.list_price_triggered_orders("usdt",status="open"):
            init=getattr(o,"initial",None)
            if getattr(init,"contract",None)==contract:
                try: futures_api.cancel_price_triggered_order("usdt",o.id)
                except: pass
    except Exception as e: print(f"  ⚠️ cancel: {e}")

def place_sl_tp(contract,side,sl,tp,entry,expiration_secs=86400,place_tp=True):
    tick=get_contract_specs(contract)["order_price_round"]
    sl,tp,entry=round_to_tick(sl,tick),round_to_tick(tp,tick),float(entry)
    if side=="long":
        if sl>=entry: sl=round_to_tick(entry-max(tick,entry*0.001),tick)
        if place_tp and tp<=entry:
            tp=round_to_tick(entry+max(tick,entry*0.001),tick)
            if tp<=entry: place_tp=False
    else:
        if sl<=entry: sl=round_to_tick(entry+max(tick,entry*0.001),tick)
        if place_tp and tp>=entry:
            tp=round_to_tick(entry-max(tick,entry*0.001),tick)
            if tp>=entry: place_tp=False
    auto="close_long" if side=="long" else "close_short"
    otype="close-long-position" if side=="long" else "close-short-position"
    items=[("SL",sl,2 if side=="long" else 1)]
    if place_tp: items.append(("TP",tp,1 if side=="long" else 2))
    for kind,price,rule in items:
        try:
            futures_api.create_price_triggered_order("usdt",FuturesPriceTriggeredOrder(
                initial=FuturesInitialOrder(contract=contract,size=0,price="0",tif="ioc",
                                            reduce_only=True,close=True,auto_size=auto),
                trigger=FuturesPriceTrigger(strategy_type=0,price_type=0,price=f"{price:.10f}",
                                            rule=rule,expiration=expiration_secs),
                order_type=otype))
            print(f"  🧪 {kind} {contract} @ {price:.6f}")
        except Exception as e: print(f"  ⚠️ {kind}: {e}")

def wait_position(contract,tries=8,delay=0.25):
    for _ in range(tries):
        p=get_position_info(contract)
        if p and p.get("entry_price"): return p
        time.sleep(delay)
    return get_position_info(contract)

# ============ STATS ============
def record_trade(strategy,symbol,side,entry,exit_px,pnl,reason,
                 sl_price=0.0,tp_price=0.0,size=0,entry_ts=0,
                 contract="",strat_tag=""):
    stats=load_json(STRATEGY_STATS_FILE) or {}
    if strategy not in stats:
        stats[strategy]={"trades":0,"wins":0,"losses":0,"pnl":0.0,
                         "gross_win":0.0,"gross_loss":0.0,
                         "best":0.0,"worst":0.0,"history":[]}
    s=stats[strategy]
    s["trades"]=s.get("trades",0)+1
    s["pnl"]=s.get("pnl",0.0)+pnl
    if pnl>0:
        s["wins"]=s.get("wins",0)+1; s["gross_win"]=s.get("gross_win",0.0)+pnl
    else:
        s["losses"]=s.get("losses",0)+1; s["gross_loss"]=s.get("gross_loss",0.0)+pnl
    s["best"]=max(s.get("best",0.0),pnl); s["worst"]=min(s.get("worst",0.0),pnl)
    s["history"].append({"symbol":symbol,"side":side,"entry":entry,"exit":exit_px,
        "pnl":pnl,"reason":str(reason)[:200],
        "time":datetime.now(timezone.utc).isoformat(),
        "sl":sl_price,"tp":tp_price,"size":size,
        "entry_ts":entry_ts,"contract":contract,"tag":strat_tag})
    s["history"]=s["history"][-200:]
    save_json(STRATEGY_STATS_FILE,stats)

def today_realized_pnl():
    stats=load_json(STRATEGY_STATS_FILE) or {}
    today=datetime.now(timezone.utc).strftime("%Y-%m-%d")
    total=0.0
    for s in stats.values():
        for t in s.get("history",[]):
            if str(t.get("time","")).startswith(today):
                total+=float(t.get("pnl") or 0)
    return total

def check_closed_positions():
    state=load_json(STATE_FILE)
    if not state: return
    posmap={p.contract:int(p.size) for p in list_positions_cached(force=True)}
    rm=[]
    for contract,val in list(state.items()):
        if contract in posmap and posmap[contract]!=0: continue
        pnl,exit_px,side=0.0,0.0,"?"
        try:
            closes=futures_api.list_position_close("usdt",contract=contract,limit=1)
            if closes:
                pnl=float(closes[0].pnl)
                exit_px=float(getattr(closes[0],"fill_price",0) or 0)
                csz=getattr(closes[0],"size",None)
                if csz is not None: side="LONG" if int(csz)>0 else "SHORT"
        except: pass
        key,entry_ts,entry,*_=parse_state(val)
        parts=key.split("|")
        strat_tag=parts[2] if len(parts)>2 else ""
        group=get_strategy_group(strat_tag)
        symbol=parts[0] if parts else contract
        meta=get_position_meta(contract) or {}
        record_trade(group,symbol,side,entry,exit_px,pnl,"SL_TP_auto",
                     sl_price=meta.get("sl",0.0),tp_price=meta.get("tp",0.0),
                     size=meta.get("size",0),entry_ts=entry_ts,
                     contract=contract,strat_tag=meta.get("strat_tag",strat_tag))
        clear_position_meta(contract); rm.append(contract)
    for c in rm: del state[c]
    if rm: save_json(STATE_FILE,state)

def send_positions_report():
    try: positions=list_positions_cached(force=True)
    except: return
    active=[p for p in positions if int(p.size)!=0]
    if not active:
        send_telegram("📭 <b>No open positions</b>"); return
    meta_all=load_json(POSITION_META_FILE) or {}
    state=load_json(STATE_FILE) or {}
    now_ms=int(time.time()*1000); total_pnl=0.0
    def sort_key(p):
        m=meta_all.get(p.contract,{})
        return (m.get("group","ZZZ"),p.contract)
    lines=[f"📊 <b>Open Positions ({len(active)})</b>"]
    for p in sorted(active,key=sort_key):
        sz=int(p.size); side="LONG" if sz>0 else "SHORT"
        entry=float(p.entry_price); mark=float(p.mark_price)
        pnl=float(p.unrealised_pnl); total_pnl+=pnl
        meta=meta_all.get(p.contract,{})
        if not meta and p.contract in state:
            key,entry_ts_s,eprice_s,ssize,*_=parse_state(state[p.contract])
            parts=key.split("|")
            meta={"strat_tag":parts[2] if len(parts)>2 else "?",
                  "group":get_strategy_group(parts[2]) if len(parts)>2 else "?",
                  "symbol":parts[0] if parts else p.contract,
                  "tf":parts[1] if len(parts)>1 else "?",
                  "opened_ts":entry_ts_s,"entry_price":eprice_s}
        tag=meta.get("strat_tag","?"); grp=meta.get("group","?")
        sl=float(meta.get("sl",0.0) or 0.0); tp=float(meta.get("tp",0.0) or 0.0)
        opened=int(meta.get("opened_ts",0) or 0)
        if not opened and getattr(p,"open_time",None):
            ot=int(p.open_time); opened=ot*1000 if ot<1e12 else ot
        age_h=(now_ms-opened)/3_600_000.0 if opened else 0.0
        r_mult=0.0
        if sl>0 and entry>0:
            sl_dist=abs(entry-sl)
            if sl_dist>0:
                r_mult=((mark-entry)/sl_dist) if side=="LONG" else ((entry-mark)/sl_dist)
        pct=((mark-entry)/entry*100) if side=="LONG" else ((entry-mark)/entry*100)
        sl_str=f"{sl:.6f}" if sl>0 else "N/A"
        tp_str=f"{tp:.6f}" if tp>0 else "N/A (dynamic)"
        lines.append(
            f"\n{'🟢' if side=='LONG' else '🔴'} <b>{tg_esc(p.contract)}</b> {side}\n"
            f"  🏷 <code>{tg_esc(tag)}</code> [{grp}] {meta.get('tf','?')}\n"
            f"  📦 {abs(sz)} | ⏱ {age_h:.1f}h | R={r_mult:+.2f}\n"
            f"  Entry: {entry:.6f} | Mark: {mark:.6f}\n"
            f"  🛡 SL: {sl_str} | 🎯 TP: {tp_str}\n"
            f"  PnL: {'✅' if pnl>=0 else '❌'} {pnl:+.4f} ({pct:+.2f}%)")
    lines.append(f"\n💰 <b>Total unrealized: {total_pnl:+.4f} USDT</b>")
    send_telegram("\n".join(lines))

def send_strategy_stats():
    stats=load_json(STRATEGY_STATS_FILE) or {}
    if not stats:
        send_telegram("📊 <b>No closed trades yet</b>"); return
    lines=["📊 <b>Per-Strategy Performance</b>"]
    g_trades=g_wins=g_losses=0; g_pnl=0.0; g_gwin=0.0; g_gloss=0.0
    for strat in STRATEGY_GROUPS:
        s=stats.get(strat)
        if not s or s.get("trades",0)==0: continue
        trades=s["trades"]; wins=s.get("wins",0); losses=s.get("losses",0)
        pnl=s.get("pnl",0.0); wr=wins/trades*100 if trades else 0
        gross_win=s.get("gross_win",0.0); gross_loss=s.get("gross_loss",0.0)
        avg_win=gross_win/wins if wins else 0.0
        avg_loss=gross_loss/losses if losses else 0.0
        pf=abs(gross_win/gross_loss) if gross_loss!=0 else float("inf")
        pf_str=f"{pf:.2f}" if pf!=float("inf") else "∞"
        best=s.get("best",0.0); worst=s.get("worst",0.0)
        rc={}
        for h in s.get("history",[]):
            r=str(h.get("reason","?")).split("(")[0].split(" ")[0][:22]
            rc[r]=rc.get(r,0)+1
        top=sorted(rc.items(),key=lambda x:-x[1])[:4]
        reasons_str=" | ".join(f"{r}:{c}" for r,c in top) if top else "—"
        lines.append(
            f"\n<b>{strat}</b>\n"
            f"  Trades: {trades} | ✅ {wins} | ❌ {losses} | WR: {wr:.1f}%\n"
            f"  💰 PnL: {pnl:+.4f} USDT\n"
            f"  Avg win: {avg_win:+.4f} | Avg loss: {avg_loss:+.4f}\n"
            f"  Best: {best:+.4f} | Worst: {worst:+.4f} | PF: {pf_str}\n"
            f"  Exits: {reasons_str}")
        g_trades+=trades; g_wins+=wins; g_losses+=losses
        g_pnl+=pnl; g_gwin+=gross_win; g_gloss+=gross_loss
    if g_trades>0:
        g_wr=g_wins/g_trades*100
        g_pf=abs(g_gwin/g_gloss) if g_gloss!=0 else float("inf")
        g_pf_str=f"{g_pf:.2f}" if g_pf!=float("inf") else "∞"
        lines.append(
            f"\n━━━━━━━━━━━━━━━━━━━━\n<b>GRAND TOTAL</b>\n"
            f"  Trades: {g_trades} | ✅ {g_wins} | ❌ {g_losses}\n"
            f"  WR: {g_wr:.1f}% | PnL: {g_pnl:+.4f} USDT\n"
            f"  PF: {g_pf_str}")
    lines.append("\n🧪 <i>TESTNET</i>")
    send_telegram("\n".join(lines))

# ============ P3 INTEGRATION ============
_p3_watchlist={"ts":0,"symbols":[]}
_p3_btc_cache={"ts":0,"df":None}
_p3_tg_last={"entry":0,"exit":0}

def is_position_owned_by_p3(contract):
    meta=get_position_meta(contract) or {}
    if meta.get("group")=="P3": return True
    if str(meta.get("strat_tag","")).startswith("P3_"): return True
    state=load_json(STATE_FILE) or {}
    if contract in state:
        try:
            key,*_=parse_state(state[contract])
            parts=key.split("|")
            if len(parts)>2 and parts[2].startswith("P3_"): return True
        except: pass
    return False

def is_position_owned_by_other(contract):
    meta=get_position_meta(contract) or {}
    tag=str(meta.get("strat_tag",""))
    if meta.get("group") not in (None,"","P3") and not tag.startswith("P3_"): return True
    state=load_json(STATE_FILE) or {}
    if contract in state:
        try:
            key,*_=parse_state(state[contract])
            parts=key.split("|")
            if len(parts)>2 and parts[2] and not parts[2].startswith("P3_"): return True
        except: pass
    return False

def count_p3_positions():
    try:
        active=[p for p in list_positions_cached() if int(p.size)!=0]
        return sum(1 for p in active if is_position_owned_by_p3(p.contract))
    except: return 0

def p3_total_margin_used():
    try:
        active=[p for p in list_positions_cached() if int(p.size)!=0]
        return sum(margin_of_position(p) for p in active if is_position_owned_by_p3(p.contract))
    except: return 0.0

def fetch_p3_watchlist():
    global _p3_watchlist
    if time.time()-_p3_watchlist["ts"]<3600 and _p3_watchlist["symbols"]:
        return _p3_watchlist["symbols"]
    try:
        r=requests.get(f"{GATE_HOST}/futures/usdt/tickers",timeout=15)
        pairs=[]
        for d in r.json():
            c=d.get("contract","")
            if c.endswith("_USDT"):
                try:
                    v=float(d.get("volume_24h_settle") or d.get("volume_24h_quote") or 0)
                    if v>P3_MIN_VOLUME: pairs.append((c,v))
                except: pass
        pairs.sort(key=lambda x:x[1],reverse=True)
        _p3_watchlist={"ts":time.time(),"symbols":[p[0] for p in pairs[:P3_WATCHLIST_SIZE]]}
        return _p3_watchlist["symbols"]
    except Exception as e:
        print(f"  ⚠️ P3 watchlist: {e}"); return _p3_watchlist["symbols"]

def get_p3_btc_daily():
    global _p3_btc_cache
    if time.time()-_p3_btc_cache["ts"]<1800 and _p3_btc_cache["df"] is not None:
        return _p3_btc_cache["df"]
    c=resolve_contract("BTC/USDT")
    if not c: return None
    df=fetch_candles(c,"1d",300)
    if df is not None: _p3_btc_cache={"ts":time.time(),"df":df}
    return df

def get_p3_account():
    """FIXED: use list_futures_accounts instead of get_futures_account"""
    try:
        accs=futures_api.list_futures_accounts("usdt")
        acc=accs[0] if isinstance(accs,list) and accs else accs
        avail=float(getattr(acc,"available",0) or 0)
        total=float(getattr(acc,"total",avail) or avail)
        return avail,total
    except Exception as e:
        print(f"  ⚠️ P3 account: {e}"); return 0.0,0.0

def compute_p3_score(df,sig,i,contract,tf,htf_df=None,btc_df=None):
    if i<1 or df is None: return 0
    d=1 if sig[i]==1 else -1
    c=df["close"].values; h=df["high"].values; l=df["low"].values
    o=df["open"].values; v=df["volume"].values
    rng=h[i]-l[i]; body_r=abs(c[i]-o[i])/rng if rng>0 else 0
    score=0; p=P3_CONFIG; w=P3_WEIGHTS
    if htf_df is not None and len(htf_df)>=60:
        ef=float(ema(htf_df["close"],p["h1_fast"]).iloc[-1])
        es=float(ema(htf_df["close"],p["h1_slow"]).iloc[-1])
        diff=(ef-es)/es if es>0 else 0
        if d==1:
            if diff>p["h1_thr"]: score+=w["H1"]
            elif diff>-p["h1_thr"]: score+=w["H1"]*0.5
        else:
            if diff<-p["h1_thr"]: score+=w["H1"]
            elif diff<p["h1_thr"]: score+=w["H1"]*0.5
    if i>=p["vol_period"]:
        vma=float(np.mean(v[max(0,i-p["vol_period"]+1):i+1]))
        if vma>0:
            vr=v[i]/vma
            if vr>=p["vol_ratio"]: score+=w["Vol"]
            elif vr>=p["vol_ratio"]*0.85: score+=w["Vol"]*0.75
            elif vr>=p["vol_ratio"]*0.7: score+=w["Vol"]*0.4
    if i>=p["adx_period"]+20:
        av=float(adx(df.iloc[max(0,i-80):i+1],p["adx_period"]).iloc[-1])
        at=p["adx_tiers"]
        if av>=at[0]: score+=w["ADX"]
        elif av>=at[1]: score+=w["ADX"]*0.67
        elif av>=at[2]: score+=w["ADX"]*0.33
    if i>=p["rsi_period"]+10:
        rv=float(rsi(df["close"].iloc[max(0,i-p["rsi_period"]-20):i+1],p["rsi_period"]).iloc[-1])
        zl,zh=p["rsi_zone_low"],p["rsi_zone_high"]
        if d==1:
            if zl<=rv<=zh: score+=w["RSI"]
            elif zl-10<=rv<zl: score+=w["RSI"]*0.5
            elif zh<rv<=zh+10: score+=w["RSI"]*0.5
        else:
            if 100-zh<=rv<=100-zl: score+=w["RSI"]
            elif 100-zh-10<=rv<100-zh: score+=w["RSI"]*0.5
            elif 100-zl<rv<=100-zl+10: score+=w["RSI"]*0.5
    if i>=p["macd_slow"]+20:
        mh=float(_macd_h(df["close"].iloc[max(0,i-p["macd_slow"]-30):i+1],
                         p["macd_fast"],p["macd_slow"],p["macd_signal"]).iloc[-1])
        if (d==1 and mh>0) or (d==-1 and mh<0): score+=w["MACD"]
    if contract!="BTC_USDT":
        if btc_df is not None and len(btc_df)>=60:
            bf=float(ema(btc_df["close"],p["btc_fast"]).iloc[-1])
            bs=float(ema(btc_df["close"],p["btc_slow"]).iloc[-1])
            if (d==1 and bf>bs) or (d==-1 and bf<bs): score+=w["BTC"]
    else: score+=w["BTC"]
    if body_r>=p["candle_body"]: score+=w["Candle"]
    return score

def get_p3_signal(df,tf,contract,htf_df=None,btc_df=None):
    if df is None or len(df)<100: return 0,0
    try:
        st=supertrend(df,P3_CONFIG["st_period"],P3_CONFIG["st_mult"])
        sig=np.zeros(len(df),dtype=int)
        sig[1:]=np.where(st[1:]>st[:-1],1,np.where(st[1:]<st[:-1],-1,0))
        latest=int(sig[-1])
        if latest==0: return 0,0
        return latest,compute_p3_score(df,sig,len(df)-1,contract,tf,htf_df,btc_df)
    except Exception as e:
        print(f"  ⚠️ P3 signal {contract} {tf}: {e}"); return 0,0

def p3_tg_send(text,kind="entry"):
    if time.time()-_p3_tg_last[kind]<P3_TG_RATE_LIMIT: return
    _p3_tg_last[kind]=time.time(); send_telegram(text)

def p3_tg_entry(contract,tf,side,entry,sl,tp,score,size):
    emoji="🟢" if side=="long" else "🔴"
    p3_tg_send(f"🎯 <b>P3 ENTRY</b> {emoji}\n<b>{tg_esc(contract)}</b> {tf}\n"
               f"Side: <b>{side.upper()}</b>\nEntry: {entry:.6f}\n"
               f"🛡 SL: {sl:.6f} | 🎯 TP: {tp:.6f}\n"
               f"📊 Score: <b>{score:.0f}</b> | 📦 {size}\n🧪 <i>TESTNET P3_safe8</i>","entry")

def p3_tg_exit(contract,tf,reason,pnl_pct):
    emoji="✅" if pnl_pct>0 else "❌"
    p3_tg_send(f"{emoji} <b>P3 CLOSE</b>\n<b>{tg_esc(contract)}</b> {tf}\n"
               f"Reason: {reason}\nPnL: <b>{pnl_pct:+.2f}%</b>\n🧪 <i>TESTNET</i>","exit")

def process_p3_strategy():
    if not _account_ok: return
    p3_count=count_p3_positions()
    if p3_count>=P3_MAX_CONCURRENT: check_p3_exits(); return
    watchlist=fetch_p3_watchlist()
    if not watchlist: return
    btc_df=get_p3_btc_daily()
    cooldown=load_json(COOLDOWN_FILE) or {}
    state=load_json(STATE_FILE) or {}
    active_contracts={p.contract for p in list_positions_cached() if int(p.size)!=0}
    available,total=get_p3_account()
    if available<=0: check_p3_exits(); return
    p3_used=p3_total_margin_used()
    if p3_used>=total*P3_MAX_TOTAL_EXPOSURE:
        print(f"  ⏸ P3 exposure cap"); check_p3_exits(); return
    new_entries=0
    for contract in watchlist:
        if new_entries>=P3_MAX_ENTRIES_PER_SCAN or p3_count>=P3_MAX_CONCURRENT: break
        if contract in active_contracts: continue
        if is_position_owned_by_other(contract): continue
        for tf in P3_TFS:
            if new_entries>=P3_MAX_ENTRIES_PER_SCAN or p3_count>=P3_MAX_CONCURRENT: break
            df=fetch_candles(contract,tf,400)
            if df is None or len(df)<100: continue
            higher=P3_HIGHER_TF_MAP.get(tf)
            htf_df=None
            if higher:
                ratio={"1h":3600,"1d":86400}.get(higher,3600)/TF_SECONDS[tf]
                needed=min(int(len(df)/ratio)+150,1000)
                htf_df=fetch_candles(contract,higher,needed)
            latest_sig,score=get_p3_signal(df,tf,contract,htf_df,btc_df)
            if latest_sig==0: continue
            if score<P3_CONFIG[f"min_score_{tf}"]: continue
            p3_key=f"P3_{tf}_{contract}_last_exit"
            cd_secs=P3_CONFIG[f"cd_{tf}"]*TF_SECONDS[tf]
            if p3_key in cooldown and time.time()-cooldown[p3_key]<cd_secs: continue
            try: atr_val=float(atr(df,P3_CONFIG["atr_period"]).iloc[-1])
            except: continue
            if atr_val<=0: continue
            entry_px=float(df["close"].iloc[-1])
            if entry_px<=0: continue
            sl_m=P3_CONFIG[f"sl_{tf}"]; tp_m=P3_CONFIG[f"tp_{tf}"]
            if latest_sig==1:
                sl,tp,side=entry_px-atr_val*sl_m,entry_px+atr_val*tp_m,"long"
            else:
                sl,tp,side=entry_px+atr_val*sl_m,entry_px-atr_val*tp_m,"short"
            size_usd=available*P3_POSITION_SIZE_PCT
            specs=get_contract_specs(contract)
            contracts=max(specs["order_size_min"],
                          min(int(size_usd/(entry_px*specs["quanto_multiplier"])),
                              MAX_CONTRACTS,specs["order_size_max"]))
            if contracts<=0: continue
            signed=contracts if latest_sig==1 else -contracts
            print(f"  🎯 P3 SIGNAL: {contract} {tf} {side.upper()} score={score:.0f} size={contracts}")
            set_leverage(contract,LEVERAGE)
            if not place_market_order(contract,signed): continue
            pos=wait_position(contract)
            if not pos or not pos.get("entry_price"): continue
            actual_entry=pos["entry_price"]
            if latest_sig==1:
                sl,tp=actual_entry-atr_val*sl_m,actual_entry+atr_val*tp_m
            else:
                sl,tp=actual_entry+atr_val*sl_m,actual_entry-atr_val*tp_m
            exp_secs=min(P3_CONFIG[f"mh_{tf}"]*TF_SECONDS[tf]+3600,30*86400)
            place_sl_tp(contract,side,sl,tp,actual_entry,expiration_secs=exp_secs,place_tp=True)
            tag=f"P3_{tf}"
            save_position_meta(contract,{"strat_tag":tag,"group":"P3","symbol":contract,"tf":tf,
                "opened_ts":int(time.time()*1000),"entry_price":actual_entry,
                "sl":sl,"tp":tp,"size":contracts,"score":score,"atr":atr_val,"side":side})
            key=f"{contract}|{tf}|{tag}"
            state[contract]=encode_state(key,int(time.time()*1000),actual_entry,contracts)
            save_json(STATE_FILE,state)
            p3_count+=1; new_entries+=1; active_contracts.add(contract)
            p3_tg_entry(contract,tf,side,actual_entry,sl,tp,score,contracts)
            break
    check_p3_exits()

def check_p3_exits():
    try: active=[p for p in list_positions_cached() if int(p.size)!=0]
    except: return
    meta_all=load_json(POSITION_META_FILE) or {}
    state=load_json(STATE_FILE) or {}
    cooldown=load_json(COOLDOWN_FILE) or {}
    for p in active:
        meta=meta_all.get(p.contract,{})
        if meta.get("group")!="P3": continue
        tf=meta.get("tf","4h")
        opened_ms=meta.get("opened_ts",0)
        if not opened_ms: continue
        mh_secs=P3_CONFIG[f"mh_{tf}"]*TF_SECONDS[tf]
        age=time.time()-opened_ms/1000.0
        if age>=mh_secs:
            entry=float(p.entry_price); mark=float(p.mark_price); sz=int(p.size)
            side="LONG" if sz>0 else "SHORT"
            pnl_pct=((mark-entry)/entry*100) if sz>0 else ((entry-mark)/entry*100)
            pnl_usd=float(getattr(p,"unrealised_pnl",0.0))
            print(f"  ⏰ P3 max_hold: {p.contract} {tf} age={age/3600:.1f}h")
            close_position_market(p.contract)
            record_trade("P3",p.contract,side,entry,mark,pnl_usd,"max_hold",
                         sl_price=meta.get("sl",0),tp_price=meta.get("tp",0),
                         size=abs(sz),entry_ts=int(opened_ms),
                         contract=p.contract,strat_tag=f"P3_{tf}")
            cooldown[f"P3_{tf}_{p.contract}_last_exit"]=time.time()
            save_json(COOLDOWN_FILE,cooldown)
            clear_position_meta(p.contract)
            if p.contract in state:
                del state[p.contract]; save_json(STATE_FILE,state)
            p3_tg_exit(p.contract,tf,"max_hold",pnl_pct)

# ============ PROCESS CONFIG ============
def process_config(cfg):
    if not _account_ok: return
    symbol,tf=cfg["symbol"],cfg["timeframe"]
    contract=resolve_contract(symbol)
    if not contract:
        print(f"  ⚠️ no contract {symbol}"); return
    if is_position_owned_by_p3(contract):
        return
    df=fetch_candles(contract,tf,400)
    if df is None or len(df)<MIN_BARS:
        print(f"  ⚠️ candles {symbol}"); return

    state,cooldown=load_json(STATE_FILE),load_json(COOLDOWN_FILE)
    pos=get_position_info(contract)
    cur=pos["size"] if pos else 0

    strat=cfg["entry_strategy"]
    if strat=="VESPA": tag="VESPA_HMA"
    elif strat=="FILTER":
        tag=f"FILTER_{cfg['entry_params'].get('filter_type')}_{cfg['entry_params'].get('sens','')}"
    elif strat=="PORTFOLIO":
        tag=f"PORTFOLIO_{'_'.join(cfg['entry_params'].get('entry_filters',[]))}"
    elif strat=="V17":
        tag=f"V17_{cfg['entry_params'].get('sub_strategy','X')}"
    else:
        tag=f"{strat}_{cfg.get('entry_filter_type','NONE')}"

    if cur!=0:
        if contract not in state:
            key=f"{symbol}|{tf}|{tag}"
            state[contract]=encode_state(key,int(time.time()*1000),
                                          float(pos.get("entry_price",0)),abs(cur))
            save_json(STATE_FILE,state)
        key,entry_ts,entry_px,size,mfe_R,scaled,be_set=parse_state(state[contract])
        since_idx=find_since_idx(df,entry_ts)
        atr_s=atr(df,14)
        group=get_strategy_group(tag)
        btc_df=get_btc_daily() if group=="V17" else None

        if get_exit_fired_since(df,cfg,since_idx,cur):
            a_now=float(atr_s.iloc[-1])
            R_est=abs(float(df["close"].iloc[-1])-entry_px)/a_now if a_now>0 else 0
            conf,_,_,_=calculate_exit_confidence(df,cur,entry_px,mfe_R,R_est,0,
                since_idx,tf,group,atr_s,contract=contract,entry_ts_ms=entry_ts,btc_df=btc_df)
            if conf>=SIGNAL_EXIT_MIN_CONF or (R_est>=SIGNAL_EXIT_MIN_R and conf>=40):
                close_position_market(contract)
                cooldown[contract]=time.time(); save_json(COOLDOWN_FILE,cooldown)
                return

        action=exit_engine_v6_high_conf(df,cur,entry_px,entry_ts,since_idx,tf,
            group,atr_s=atr_s,scaled=scaled_set(scaled),be_set=be_set,
            mfe_state=mfe_R,contract=contract,btc_df=btc_df)

        if isinstance(action,str):
            print(f"  🔚 {tag}: {action[:80]}")
            close_position_market(contract)
            cooldown[contract]=time.time(); save_json(COOLDOWN_FILE,cooldown)
            clear_position_meta(contract)
            if contract in state:
                del state[contract]; save_json(STATE_FILE,state)
        elif isinstance(action,dict):
            if action["action"]=="scale":
                portion=action["portion"]
                size_to_close=int(abs(cur)*portion)
                if size_to_close>0:
                    sign=1 if cur>0 else -1
                    place_reduce_only(contract,sign*size_to_close)
                    new_scaled=scaled_set(scaled)|{action.get("tag","")}
                    state[contract]=encode_state(key,entry_ts,entry_px,
                        abs(cur)-size_to_close,mfe_R=max(mfe_R,action.get("mfe",mfe_R)),
                        scaled=scaled_join(new_scaled),be_set=be_set)
                    save_json(STATE_FILE,state)
            elif action["action"]=="move_sl":
                new_sl=action["new_sl"]
                cancel_price_orders(contract)
                sl_side="long" if cur>0 else "short"
                meta=get_position_meta(contract)
                place_sl_tp(contract,sl_side,new_sl,meta.get("tp",0),
                           meta.get("entry_price",entry_px),place_tp=True)
                be_new=be_set or (action.get("tag")=="breakeven")
                state[contract]=encode_state(key,entry_ts,entry_px,abs(cur),
                    mfe_R=max(mfe_R,action.get("mfe",mfe_R)),scaled=scaled,be_set=be_new)
                save_json(STATE_FILE,state)
        return

    if contract in cooldown:
        if time.time()-cooldown[contract]<COOLDOWN_HOURS*3600:
            return

    sig=get_last_signal(df,strat,cfg.get("entry_params",{}),
                        cfg.get("entry_filter_type","NONE"),
                        cfg.get("entry_filter_period",0))
    if sig==0: return

    if strat in RSI_BLOCK_STRATS:
        rs=float(rsi(df["close"],14).iloc[-1])
        if (sig==1 and rs>RSI_LONG_BLOCK) or (sig==-1 and rs<RSI_SHORT_BLOCK): return

    if TREND_ENTRY_EMA_FILTER and strat in ("Supertrend","DEMA_CROSS","TMA_CROSS"):
        e50=float(ema(df["close"],50).iloc[-1])
        c_now=float(df["close"].iloc[-1])
        if (sig==1 and c_now<e50) or (sig==-1 and c_now>e50): return

    # FIXED: use list_futures_accounts
    try:
        accs=futures_api.list_futures_accounts("usdt")
        acc=accs[0] if isinstance(accs,list) and accs else accs
        available=float(getattr(acc,"available",0) or 0)
        total=float(getattr(acc,"total",available) or available)
    except Exception as e:
        print(f"  ⚠️ account: {e}"); return
    if available<=0: return

    total_margin=estimate_open_margin()
    if total_margin>=total*MAX_TOTAL_MARGIN_PCT: return
    if estimate_symbol_margin(contract)>=total*MAX_PER_SYMBOL_PCT: return

    atr_val_14=float(atr(df,14).iloc[-1])
    if atr_val_14<=0: return
    if cfg.get("atr_mult_sl") and cfg.get("atr_mult_tp"):
        sl_m=cfg["atr_mult_sl"]; tp_m=cfg["atr_mult_tp"]
    else:
        sl_m,tp_m,atr_val_14,pct=adaptive_sl_tp_mult(df)

    entry_px=float(df["close"].iloc[-1])
    risk_usd=available*RISK_PCT
    specs=get_contract_specs(contract)
    sl_dist=atr_val_14*sl_m
    if sl_dist<=0: return
    contracts=max(specs["order_size_min"],min(
        int(risk_usd/(sl_dist*specs["quanto_multiplier"])),
        MAX_CONTRACTS,specs["order_size_max"]))
    if contracts<=0: return
    signed=contracts if sig==1 else -contracts

    set_leverage(contract,LEVERAGE)
    if not place_market_order(contract,signed): return
    pos=wait_position(contract)
    if not pos or not pos.get("entry_price"): return
    actual_entry=pos["entry_price"]

    if sig==1:
        sl=actual_entry-atr_val_14*sl_m; tp=actual_entry+atr_val_14*tp_m; side="long"
    else:
        sl=actual_entry+atr_val_14*sl_m; tp=actual_entry-atr_val_14*tp_m; side="short"

    use_tp=cfg.get("use_tp",True)
    expiration=MAX_HOLDING_HOURS.get(tf,72)*3600+3600
    place_sl_tp(contract,side,sl,tp,actual_entry,expiration_secs=expiration,place_tp=use_tp)
    save_position_meta(contract,{"strat_tag":tag,"group":get_strategy_group(tag),
        "symbol":symbol,"tf":tf,"opened_ts":int(time.time()*1000),
        "entry_price":actual_entry,"sl":sl,"tp":tp,"size":contracts})
    key=f"{symbol}|{tf}|{tag}"
    state[contract]=encode_state(key,int(time.time()*1000),actual_entry,contracts)
    save_json(STATE_FILE,state)
    print(f"  🚀 OPEN {contract} {tf} {'LONG' if sig==1 else 'SHORT'} @ {actual_entry:.6f} | {tag}")

# ============ MAIN LOOP ============
def main():
    global _account_ok
    print(f"\n{'='*72}\n  v6.6.1 + P3_safe8 — GATE TESTNET\n{'='*72}")
    # FIXED: use list_futures_accounts
    try:
        accs=futures_api.list_futures_accounts("usdt")
        acc=accs[0] if isinstance(accs,list) and accs else accs
        _account_ok=True
        print(f"✅ account available={getattr(acc,'available',0)} total={getattr(acc,'total',0)}")
    except Exception as e:
        print(f"❌ account check failed: {e}"); return
    if _account_ok:
        send_telegram("🟢 <b>v6.6.1 + P3_safe8 STARTED</b>\n🧪 TESTNET")

    last_report=0; last_stats=0; last_daily_check=0
    last_daily_cap=None; last_weekly_cap=None

    while True:
        try:
            now=time.time()
            if now-last_daily_check>300:
                last_daily_check=now
                # FIXED: use list_futures_accounts
                try:
                    accs=futures_api.list_futures_accounts("usdt")
                    acc=accs[0] if isinstance(accs,list) and accs else accs
                    total=float(getattr(acc,"total",0) or 0)
                    if last_daily_cap is None: last_daily_cap=total
                    if last_daily_cap>0:
                        dl=(last_daily_cap-total)/last_daily_cap
                        if dl>=DAILY_LOSS_PCT:
                            print(f"🛑 DAILY LOSS KILL: {dl*100:.2f}%")
                            send_telegram(f"🛑 <b>DAILY LOSS KILL</b>\n{dl*100:.2f}% — pausing 24h")
                            for p in list_positions_cached(force=True):
                                if int(p.size)!=0: close_position_market(p.contract)
                            time.sleep(86400)
                            last_daily_cap=total
                except Exception as e:
                    print(f"  ⚠️ daily check: {e}")

            for cfg in BEST_CONFIGS:
                try: process_config(cfg)
                except Exception as e:
                    print(f"  ❌ cfg {cfg.get('symbol','?')}: {e}")

            try: process_p3_strategy()
            except Exception as e:
                print(f"  ❌ P3: {e}")

            try: check_closed_positions()
            except Exception as e:
                print(f"  ❌ check_closed: {e}")

            if now-last_report>300:
                try: send_positions_report()
                except Exception as e: print(f"  ❌ report: {e}")
                last_report=now
            if now-last_stats>1800:
                try: send_strategy_stats()
                except Exception as e: print(f"  ❌ stats: {e}")
                last_stats=now

            time.sleep(15)

        except KeyboardInterrupt:
            print("\n🛑 STOP"); send_telegram("🔴 <b>Stopped</b>"); break
        except Exception as e:
            print(f"❌ LOOP: {e}"); time.sleep(30)

if __name__=="__main__":
    main()
