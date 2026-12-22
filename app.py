import os
import re
from datetime import date, timedelta

import pandas as pd
import requests
import streamlit as st
import plotly.graph_objects as go

# ============================================================
# NEXUS BEI | HYBRID MULTI-ENGINE EQUITY INTELLIGENCE
# Investment + Trading + Corporate Action Intelligence
# ============================================================

st.set_page_config(
    page_title="NEXUS BEI | Equity Intelligence",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ------------------------------- UI -------------------------------

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@500;700&family=IBM+Plex+Sans:wght@400;600;700&display=swap');
:root{--bg:#07111f;--panel:#0d1b2e;--line:#20344f;--muted:#8da2bd;--text:#e8f0fa;--amber:#ffb547}
.stApp{background:var(--bg);color:var(--text);font-family:'IBM Plex Sans',sans-serif}
[data-testid="stHeader"]{background:var(--bg)}
[data-testid="stSidebar"]{background:#0a1626;border-right:1px solid var(--line)}
.block-container{max-width:1500px;padding:3.5rem 1.2rem 3rem}
h1,h2,h3,h4{color:var(--text)!important;font-family:'IBM Plex Sans',sans-serif}
p,label{color:#c2d0e2}
.metric-card,.signal-card{background:var(--panel);border-left:3px solid var(--amber);padding:14px;margin-bottom:10px}
.metric-label{color:var(--muted);font-size:12px}.metric-sub{color:var(--muted);font-size:13px}
div[data-testid="stMetric"]{background:var(--panel);border:1px solid var(--line);padding:12px;border-radius:4px}
div[data-testid="stMetricValue"]{font-family:'IBM Plex Mono',monospace;color:var(--text)!important}
.stButton button,.stDownloadButton button{background:var(--amber);color:#07111f;border:0;border-radius:4px;min-height:44px;font-weight:700}
.stButton button p,.stDownloadButton button p{color:#07111f}
[data-testid="stDataFrame"]{border:1px solid var(--line);border-radius:4px}
@media(max-width:700px){.block-container{padding:3.2rem .6rem 2rem}h1{font-size:1.6rem!important}}
</style>
""", unsafe_allow_html=True)

st.markdown("""
<div style="border-bottom:1px solid #20344f;padding-bottom:10px;margin-bottom:14px;
font-family:'IBM Plex Mono',monospace;font-size:22px;font-weight:700;color:#ffb547">NEXUS BEI</div>
""", unsafe_allow_html=True)

# ------------------------------- API -------------------------------

BASE_URL = "https://use.api.co.id/idx/v2"
try:
    API_KEY = st.secrets.get("API_CO_ID_KEY", "")
except Exception:
    API_KEY = ""
API_KEY = API_KEY or os.getenv("API_CO_ID_KEY", "")

if not API_KEY:
    st.error("API key belum ditemukan. Isi API_CO_ID_KEY pada Streamlit Secrets.")
    st.stop()

HEADERS = {"x-api-co-id": API_KEY}
HTTP = requests.Session()


def api_get(path, params=None):
    response = HTTP.get(
        BASE_URL + path,
        headers=HEADERS,
        params=params or {},
        timeout=35
    )
    response.raise_for_status()
    payload = response.json()
    if isinstance(payload, dict) and payload.get("is_success") is False:
        raise RuntimeError(payload.get("message", "API returned is_success=false"))
    return payload


def unwrap_data(payload):
    if not isinstance(payload, dict):
        return []
    data = payload.get("data", {})
    if isinstance(data, dict):
        value = data.get("data", [])
        return value if isinstance(value, list) else []
    return data if isinstance(data, list) else []


def response_meta(payload):
    data = payload.get("data", {}) if isinstance(payload, dict) else {}
    return data.get("meta", {}) if isinstance(data, dict) else {}


def response_object(payload):
    data = payload.get("data", {}) if isinstance(payload, dict) else {}
    return data.get("data", {}) if isinstance(data, dict) else {}


@st.cache_data(ttl=3600, show_spinner=False)
def get_market():
    collected, cursor = [], None
    for _ in range(100):
        params = {"index": "IHSG", "limit": 100}
        if cursor:
            params["cursor"] = cursor
        payload = api_get("/instruments", params)
        collected.extend(unwrap_data(payload))
        cursor = response_meta(payload).get("cursor")
        if not cursor:
            break
    frame = pd.DataFrame(collected)
    if not frame.empty and "symbol" in frame.columns:
        frame["symbol"] = frame["symbol"].astype(str).str.upper().str.strip()
        frame = frame.drop_duplicates("symbol")
    return frame


@st.cache_data(ttl=1800, show_spinner=False)
def get_daily_history(symbol, days=420):
    end = date.today()
    start = end - timedelta(days=int(days))
    payload = api_get(
        f"/chart/daily/{symbol}",
        {"timeframe": "1d", "from": start.isoformat(),
         "to": end.isoformat(), "order": "asc"}
    )
    frame = pd.DataFrame(unwrap_data(payload))
    if frame.empty:
        return frame
    frame.columns = [str(c).lower() for c in frame.columns]
    for col in ["open", "high", "low", "close", "volume", "value",
                "foreign_buy", "foreign_sell", "foreign_net", "market_cap"]:
        if col in frame.columns:
            frame[col] = pd.to_numeric(frame[col], errors="coerce")
    date_col = next((c for c in ["date", "time", "datetime"] if c in frame.columns), None)
    if date_col:
        frame[date_col] = pd.to_datetime(frame[date_col], errors="coerce")
        frame = frame.sort_values(date_col).reset_index(drop=True)
    return frame


@st.cache_data(ttl=300, show_spinner=False)
def get_reports():
    payload = api_get(
        "/news",
        {"category": "reports", "limit": 100, "include_all_reports": "true"}
    )
    frame = pd.DataFrame(unwrap_data(payload))
    meta = response_meta(payload)
    if not frame.empty:
        frame["_feed_as_of"] = meta.get("as_of", "")
        frame["_feed_stale_seconds"] = meta.get("stale_seconds", None)
    return frame


@st.cache_data(ttl=900, show_spinner=False)
def get_calendar():
    payload = api_get(
        "/market/calendar",
        {"from": date.today().isoformat(),
         "to": (date.today() + timedelta(days=365)).isoformat()}
    )
    return pd.DataFrame(unwrap_data(payload))


@st.cache_data(ttl=1800, show_spinner=False)
def get_keystats(symbol):
    return api_get(f"/keystats/{symbol}", {"years": 5, "period_type": "annual"})


@st.cache_data(ttl=1800, show_spinner=False)
def get_quote(symbol):
    return response_object(api_get(f"/chart/quote/{symbol}"))


@st.cache_data(ttl=1800, show_spinner=False)
def get_broker_flow(symbol):
    return api_get(f"/broker-flow/{symbol}", {"investor_type": "all"})


@st.cache_data(ttl=3600, show_spinner=False)
def get_shareholders(symbol):
    return pd.DataFrame(unwrap_data(api_get(f"/shareholders/{symbol}")))


@st.cache_data(ttl=3600, show_spinner=False)
def get_corporate_actions(symbol):
    return pd.DataFrame(unwrap_data(api_get(f"/corporate-actions/{symbol}")))


@st.cache_data(ttl=900, show_spinner=False)
def get_top_foreign():
    return api_get("/market/top-foreign", {"side": "accumulation"})


@st.cache_data(ttl=900, show_spinner=False)
def get_market_movers():
    return api_get("/market/movers", {"by": "value", "stocks_only": "true", "limit": 50})


# --------------------------- DATA HELPERS ---------------------------

def num(value, default=None):
    try:
        if value is None or value == "":
            return default
        return float(str(value).replace(",", "").replace("%", "").strip())
    except (TypeError, ValueError):
        return default


def format_rupiah(value):
    value = num(value)
    if value is None:
        return "N/A"
    return f"Rp {value:,.0f}"


def cap_to_trillion(value):
    value = num(value)
    return value / 1_000_000_000_000 if value is not None else None


def safe_date(value):
    return pd.to_datetime(value, errors="coerce", utc=True)


# --------------------------- UNIVERSE FILTER -------------------------

def build_universe(market, sectors, boards, min_cap_t, max_cap_t,
                   exclude_lq45, exclude_banks, min_price, max_price):
    if market is None or market.empty:
        return pd.DataFrame()
    frame = market.copy()

    if sectors and "sector" in frame.columns:
        frame = frame[frame["sector"].fillna("Unknown").isin(sectors)]

    if boards and "board" in frame.columns:
        frame = frame[frame["board"].fillna("Unknown").isin(boards)]

    if exclude_lq45 and "indexes" in frame.columns:
        frame = frame[~frame["indexes"].apply(
            lambda x: any(i in ["LQ45", "IDX30"] for i in x)
            if isinstance(x, list) else False
        )]

    if exclude_banks and "sector" in frame.columns:
        frame = frame[~frame["sector"].astype(str).str.contains(
            r"bank|perbankan", case=False, na=False
        )]

    if "market_cap" in frame.columns:
        cap = pd.to_numeric(frame["market_cap"], errors="coerce") / 1_000_000_000_000
        frame = frame[(cap.isna()) | ((cap >= min_cap_t) & (cap <= max_cap_t))]

    if "last" in frame.columns:
        price = pd.to_numeric(frame["last"], errors="coerce")
        frame = frame[(price.isna()) | ((price >= min_price) & (price <= max_price))]

    return frame.reset_index(drop=True)


# ------------------------- TECHNICAL ENGINE --------------------------

def analyze_technical(frame):
    required = ["open", "high", "low", "close", "volume"]
    if frame is None or frame.empty or not all(c in frame.columns for c in required):
        return None

    df = frame.dropna(subset=required).copy()
    if len(df) < 60:
        return None

    close, high, low, volume = df["close"], df["high"], df["low"], df["volume"]
    price = num(close.iloc[-1], 0)
    if not price or price <= 0:
        return None

    ma20 = float(close.tail(20).mean())
    ma50 = float(close.tail(50).mean())
    ma200 = float(close.tail(200).mean()) if len(df) >= 200 else None
    median_volume = float(volume.tail(20).iloc[:-1].median())
    avg_value = float(df["value"].tail(20).median()) if "value" in df.columns else None
    volume_ratio = float(volume.iloc[-1] / median_volume) if median_volume > 0 else None

    ret5 = float((price / close.iloc[-6] - 1) * 100)
    ret20 = float((price / close.iloc[-21] - 1) * 100)
    ret60 = float((price / close.iloc[-61] - 1) * 100) if len(df) >= 61 else None

    prev_close = close.shift(1)
    tr = pd.concat([
        high - low,
        (high - prev_close).abs(),
        (low - prev_close).abs()
    ], axis=1).max(axis=1)
    atr = float(tr.tail(14).mean())
    atr_pct = atr / price * 100 if price else None

    resistance = float(high.tail(20).iloc[:-1].max())
    support = float(low.tail(20).iloc[:-1].min())
    breakout = price > resistance

    # Foreign flow is included only if the provider supplied settled values.
    foreign_5 = None
    foreign_20 = None
    if "foreign_net" in df.columns:
        fnet = pd.to_numeric(df["foreign_net"], errors="coerce").dropna()
        if len(fnet) >= 5:
            foreign_5 = float(fnet.tail(5).sum())
        if len(fnet) >= 20:
            foreign_20 = float(fnet.tail(20).sum())

    # Up-day volume share is only a price/volume proxy, not broker flow.
    up_vol = float(volume[close.diff() > 0].tail(20).sum())
    down_vol = float(volume[close.diff() < 0].tail(20).sum())
    up_volume_share = up_vol / (up_vol + down_vol) * 100 if up_vol + down_vol else None

    # Accumulation proxy: trend stability + volume + up-day volume share.
    accumulation = 0
    if price >= ma20: accumulation += 20
    if ma20 >= ma50: accumulation += 20
    if volume_ratio is not None and 1.15 <= volume_ratio <= 3.5: accumulation += 20
    if up_volume_share is not None and up_volume_share >= 55: accumulation += 20
    if ret20 is not None and -3 <= ret20 <= 15: accumulation += 10
    if atr_pct is not None and atr_pct <= 6: accumulation += 10

    # Trading technical score.
    technical = 0
    if price > ma20: technical += 15
    if ma20 > ma50: technical += 15
    if ma200 is not None and price > ma200: technical += 10
    if ret5 > 0: technical += 10
    if ret20 > 0: technical += 10
    if breakout: technical += 15
    if volume_ratio is not None and volume_ratio >= 1.3: technical += 10
    if up_volume_share is not None and up_volume_share >= 55: technical += 5
    if foreign_20 is not None and foreign_20 > 0: technical += 10

    # Risk penalty: volatile spikes and deep short-term extension.
    risk = 0
    if atr_pct is not None and atr_pct > 8: risk += 25
    if volume_ratio is not None and volume_ratio > 5: risk += 20
    if ret5 > 20: risk += 20
    if price < ma50: risk += 20
    if ret20 < -15: risk += 15
    risk = min(risk, 100)

    # Raw technical score; do not claim this is a trained AI probability.
    technical_score = max(0, min(100, round(technical - risk * 0.25 + accumulation * 0.10)))

    if technical_score >= 80 and risk < 65:
        signal = "STRONG BUY"
    elif technical_score >= 75 and risk < 65:
        signal = "BUY"
    elif technical_score >= 50:
        signal = "HOLD"
    elif technical_score >= 30:
        signal = "SELL"
    else:
        signal = "STRONG SELL"

    entry = price
    stop = max(0, min(support, price - 1.5 * atr))
    unit_risk = max(entry - stop, 0)

    return {
        "Harga": price,
        "Tanggal Data": next((str(df[c].iloc[-1])[:10] for c in ["date", "time", "datetime"] if c in df.columns), "N/A"),
        "Change 1D %": round(float((price / close.iloc[-2] - 1) * 100), 2),
        "Close Position %": round(float((price - low.iloc[-1]) / (high.iloc[-1] - low.iloc[-1]) * 100), 1) if high.iloc[-1] > low.iloc[-1] else None,
        "ATR": atr,
        "Technical Score": technical_score,
        "Sinyal": signal,
        "Akumulasi Proxy": accumulation,
        "Risk Score": risk,
        "Volume Ratio": round(volume_ratio, 2) if volume_ratio is not None else None,
        "Up-Day Volume %": round(up_volume_share, 1) if up_volume_share is not None else None,
        "Return 5D %": round(ret5, 2),
        "Return 20D %": round(ret20, 2),
        "Return 60D %": round(ret60, 2) if ret60 is not None else None,
        "Foreign Net 5D": foreign_5,
        "Foreign Net 20D": foreign_20,
        "Breakout": bool(breakout),
        "MA20": round(ma20, 2),
        "MA50": round(ma50, 2),
        "MA200": round(ma200, 2) if ma200 is not None else None,
        "ATR %": round(atr_pct, 2) if atr_pct is not None else None,
        "Support": round(support, 2),
        "Resistance": round(resistance, 2),
        "Entry Ref": round(entry, 2),
        "Stop Loss Ref": round(stop, 2),
        "TP1 Ref": round(entry + unit_risk * 1.5, 2),
        "TP2 Ref": round(entry + unit_risk * 2.0, 2),
        "TP3 Ref": round(entry + unit_risk * 3.0, 2),
        "Avg Traded Value 20D": avg_value
    }


# ------------------------- FUNDAMENTAL ENGINE ------------------------

def fundamental_summary(payload):
    data = payload.get("data", {}) if isinstance(payload, dict) else {}
    periods = data.get("data", []) if isinstance(data, dict) else []
    ratios = data.get("ratios", []) if isinstance(data, dict) else []

    hist = pd.DataFrame(periods)
    ratio_df = pd.DataFrame(ratios)

    result = {
        "history": hist,
        "ratios": ratio_df,
        "fundamental_score": None,
        "revenue_growth": None,
        "net_income_growth": None,
        "notes": []
    }

    if hist.empty:
        result["notes"].append("Riwayat pendapatan/laba tidak tersedia.")
        return result

    if "period_type" in hist.columns:
        hist = hist[hist["period_type"].astype(str).str.lower() == "annual"].copy()
    if "period_end" in hist.columns:
        hist = hist.sort_values("period_end")

    for col in ["revenue", "net_income", "eps"]:
        if col in hist.columns:
            hist[col] = pd.to_numeric(hist[col], errors="coerce")

    score = 50
    if "revenue" in hist.columns and hist["revenue"].notna().sum() >= 2:
        rev = hist["revenue"].dropna()
        growth = (rev.iloc[-1] / rev.iloc[-2] - 1) * 100 if rev.iloc[-2] else None
        result["revenue_growth"] = growth
        if growth is not None:
            score += 15 if growth > 15 else 10 if growth > 0 else -10
    if "net_income" in hist.columns and hist["net_income"].notna().sum() >= 2:
        ni = hist["net_income"].dropna()
        growth = (ni.iloc[-1] / ni.iloc[-2] - 1) * 100 if ni.iloc[-2] else None
        result["net_income_growth"] = growth
        if growth is not None:
            score += 20 if growth > 15 else 10 if growth > 0 else -20
        if ni.iloc[-1] < 0:
            score -= 20

    if not ratio_df.empty and {"name", "value"}.issubset(ratio_df.columns):
        for _, row in ratio_df.iterrows():
            name = str(row.get("name", "")).lower()
            value = num(row.get("value"))
            if value is None:
                continue
            if "roe" in name and value > 15:
                score += 5
            if re.search(r"debt.to.equity|\bder\b", name.replace("_", " ")) and value > 2:
                score -= 10

    result["fundamental_score"] = max(0, min(100, int(score)))
    return result


# ------------------------- CORPORATE RADAR ---------------------------

BDL_TERMS = [
    "perubahan pengendali", "pengendali baru", "pengambilalihan",
    "akuisisi", "merger", "penggabungan usaha", "inbreng",
    "penyertaan saham", "injeksi aset", "transaksi material",
    "perubahan kegiatan usaha", "pemegang saham pengendali",
    "reverse takeover", "backdoor listing", "pengambilalihan saham"
]
RIGHTS_TERMS = [
    "right issue", "rights issue", "hm_etd", "hmetd", "pmhmetd",
    "hak memesan efek terlebih dahulu",
    "penambahan modal dengan hak memesan efek terlebih dahulu"
]


def corporate_alerts(reports, lookback_days):
    if reports is None or reports.empty:
        return pd.DataFrame()
    frame = reports.copy()

    if "published_at" not in frame.columns:
        return pd.DataFrame()

    published = pd.to_datetime(frame["published_at"], errors="coerce", utc=True)
    cutoff = pd.Timestamp.now(tz="UTC") - pd.Timedelta(days=int(lookback_days))
    frame = frame.loc[published.notna() & (published >= cutoff)].copy()

    output = []
    for item in frame.to_dict("records"):
        title = str(item.get("title", "") or "")
        summary = str(item.get("summary", "") or "")
        combined = (title + " " + summary).lower()
        bdl = [x for x in BDL_TERMS if x in combined]
        rights = [x for x in RIGHTS_TERMS if x in combined]
        if not bdl and not rights:
            continue

        symbols = item.get("symbols", item.get("symbol", []))
        if not isinstance(symbols, list):
            symbols = [symbols] if symbols else []
        categories = []
        if bdl:
            categories.append("BDL / CHANGE OF CONTROL")
        if rights:
            categories.append("RIGHT ISSUE / HMETD")

        output.append({
            "Tanggal": item.get("published_at", ""),
            "Emiten": ", ".join(str(x) for x in symbols) or "Ticker belum terpetakan",
            "Kategori": " + ".join(categories),
            "Judul": title,
            "Kata Kunci": "; ".join(bdl + rights),
            "Ringkasan": summary,
            "URL": item.get("url", ""),
            "Status": "EARLY ALERT — perlu verifikasi dokumen"
        })

    return pd.DataFrame(output)


# -------------------------- SCAN ENGINE -----------------------------

def run_technical_scan(universe, scan_count):
    batch = universe.head(int(scan_count)).copy()
    results, failed = [], []
    progress = st.progress(0)
    status = st.empty()

    for idx, item in enumerate(batch.to_dict("records")):
        symbol = str(item.get("symbol", "")).upper().strip()
        status.write(f"Analisis {symbol} · {idx + 1}/{len(batch)}")
        try:
            history = get_daily_history(symbol, 420)
            analysis = analyze_technical(history)
            if analysis:
                results.append({
                    "Kode": symbol,
                    "Nama": item.get("name", ""),
                    "Sektor": item.get("sector", ""),
                    "Market Cap": item.get("market_cap", None),
                    **analysis
                })
        except Exception as exc:
            failed.append({"Kode": symbol, "Error": str(exc)[:160]})
        progress.progress((idx + 1) / max(len(batch), 1))

    progress.empty()
    status.empty()
    st.session_state["scan_failed"] = failed
    return pd.DataFrame(results)


# ------------------------------- NAV --------------------------------

st.sidebar.markdown("## NEXUS BEI")
st.sidebar.caption("DUAL ENGINE · CUSTOM UNIVERSE")
page = st.sidebar.radio("WORKSPACE", [
    "Top Signal",
    "Command Center",
    "Corporate Intelligence",
    "Investment Screener",
    "Trading Screener",
    "Stock Research",
    "Smart Money",
    "Market Universe",
    "Watchlist"
])

st.sidebar.divider()
st.sidebar.markdown("### UNIVERSE FILTERS")

market = st.session_state.get("market")
if market is None:
    market = pd.DataFrame()

sector_values = sorted(market["sector"].dropna().astype(str).unique().tolist()) if not market.empty and "sector" in market.columns else []
board_values = sorted(market["board"].dropna().astype(str).unique().tolist()) if not market.empty and "board" in market.columns else []

selected_sectors = st.sidebar.multiselect(
    "Sektor (kosong = semua)",
    sector_values,
    default=[]
)
selected_boards = st.sidebar.multiselect(
    "Papan pencatatan (kosong = semua)",
    board_values,
    default=[]
)
exclude_lq45 = st.sidebar.checkbox("Keluarkan LQ45 / IDX30", value=True)
exclude_banks = st.sidebar.checkbox("Keluarkan bank", value=True)
cap_range = st.sidebar.slider(
    "Market cap (Rp triliun)",
    min_value=0.0, max_value=1000.0, value=(0.0, 1000.0), step=5.0
)
price_range = st.sidebar.slider(
    "Harga saham (Rp)",
    min_value=1, max_value=50000, value=(1, 50000), step=100
)
scan_count = st.sidebar.selectbox(
    "Jumlah saham per scan",
    [40, 100, 200, 300, 5000],
    index=0,
    format_func=lambda x: "Semua kandidat (kuota tinggi)" if x == 5000 else str(x)
)
st.sidebar.caption("Scan teknikal memakai satu permintaan riwayat harian per emiten. Mulai dari 40 untuk mengendalikan kuota.")

universe = build_universe(
    market,
    selected_sectors,
    selected_boards,
    cap_range[0],
    cap_range[1],
    exclude_lq45,
    exclude_banks,
    price_range[0],
    price_range[1]
) if not market.empty else pd.DataFrame()


def load_universe():
    try:
        with st.spinner("Mengambil seluruh daftar instrumen IHSG dari API..."):
            st.session_state["market"] = get_market()
        st.success(f"{len(st.session_state['market'])} instrumen diterima dari penyedia data.")
        st.rerun()
    except Exception as exc:
        st.error(f"Gagal mengambil universe: {exc}")


def render_signal_results(frame):
    if frame is None or frame.empty:
        st.info("Belum ada hasil scan.")
        return

    labels = ["STRONG BUY", "BUY", "HOLD", "SELL", "STRONG SELL"]
    counts = frame["Sinyal"].value_counts()
    cols = st.columns(5)
    for col, label in zip(cols, labels):
        col.metric(label, int(counts.get(label, 0)))

    chosen = st.selectbox("Filter kategori sinyal", labels, key="result_signal_filter")
    filtered = frame[frame["Sinyal"] == chosen].sort_values(
        "Technical Score", ascending=False
    )

    st.subheader(f"{chosen} · {len(filtered)} emiten")
    columns = [
        "Kode", "Nama", "Sektor", "Harga", "Technical Score", "Sinyal",
        "Akumulasi Proxy", "Risk Score", "Volume Ratio",
        "Foreign Net 20D", "Entry Ref", "Stop Loss Ref", "TP1 Ref", "TP2 Ref", "TP3 Ref"
    ]
    st.dataframe(
        filtered[[c for c in columns if c in filtered.columns]],
        use_container_width=True,
        hide_index=True
    )
    st.download_button(
        "DOWNLOAD FILTERED RESULTS",
        filtered.to_csv(index=False).encode("utf-8"),
        f"nexus_{chosen.lower().replace(' ', '_')}.csv",
        "text/csv"
    )


# ============================================================
# TOP SIGNAL
# ============================================================

def tick(price):
    step = 1 if price < 200 else 2 if price < 500 else 5 if price < 2000 else 10 if price < 5000 else 25
    return int(round(price / step) * step)


def build_signals(scan, mode):
    if mode == "Swing":
        picked = scan[(scan["Technical Score"] >= 60) & (scan["Risk Score"] < 40)
                      & (scan["Harga"] > scan["MA20"]) & (scan["MA20"] > scan["MA50"])]
        stop_atr, targets = 1.5, (1.5, 2.5)
    else:
        picked = scan[(scan["Change 1D %"].between(0.5, 8)) & (scan["Close Position %"] >= 70)
                      & (scan["Volume Ratio"] >= 1.3) & (scan["Harga"] > scan["MA20"])
                      & (scan["Risk Score"] < 40)]
        stop_atr, targets = 0.8, (1.0, 1.5)
    rows = []
    for r in picked.sort_values("Technical Score", ascending=False).head(10).to_dict("records"):
        entry = r["Harga"]
        risk = max(stop_atr * r["ATR"], entry * 0.01)
        rows.append({
            "Kode": r["Kode"], "Skor": r["Technical Score"], "Entry": tick(entry),
            "Stop loss": tick(entry - risk), "TP1": tick(entry + risk * targets[0]),
            "TP2": tick(entry + risk * targets[1]), "Risiko %": round(risk / entry * 100, 1),
            "Volume": r["Volume Ratio"], "Data": r["Tanggal Data"],
        })
    return pd.DataFrame(rows)


def show_failed():
    failed = st.session_state.get("scan_failed", [])
    if failed:
        st.warning(f"{len(failed)} saham gagal diambil. Hasil scan tidak lengkap.")
        with st.expander("Lihat saham yang gagal"):
            st.dataframe(pd.DataFrame(failed), hide_index=True, use_container_width=True)


if page == "Top Signal":
    st.title("Top signal")
    st.caption("Swing dan BSJP dari data harian. Berbasis aturan, belum diuji backtest.")
    if market.empty:
        st.info("Muat daftar saham untuk mulai.")
        if st.button("Muat market", type="primary"):
            load_universe()
    else:
        if st.button(f"Scan {min(scan_count, len(universe))} saham", type="primary", use_container_width=True):
            get_daily_history.clear()
            st.session_state["scan_results"] = run_technical_scan(universe, scan_count)
        show_failed()
        scan = st.session_state.get("scan_results")
        if scan is not None and not scan.empty:
            for tab, mode in zip(st.tabs(["Swing", "BSJP"]), ["Swing", "BSJP"]):
                with tab:
                    if mode == "BSJP":
                        st.caption("Jalankan menjelang penutupan. Pastikan kolom Data bertanggal hari ini.")
                    signals = build_signals(scan, mode)
                    if signals.empty:
                        st.info("Belum ada saham yang lolos. Coba perbanyak jumlah saham per scan.")
                    else:
                        st.dataframe(signals, hide_index=True, use_container_width=True)
                        st.download_button(f"Unduh {mode}", signals.to_csv(index=False).encode("utf-8"),
                                           f"nexus_{mode.lower()}.csv", "text/csv")

# ============================================================
# COMMAND CENTER
# ============================================================

elif page == "Command Center":
    st.title("NEXUS Command Center")
    st.caption("Satu terminal untuk riset investasi, trading, dan corporate action.")

    left, right = st.columns([3, 1])
    left.markdown("### Market Universe & Intelligence")
    if right.button("LOAD / REFRESH MARKET", use_container_width=True):
        load_universe()

    total = len(market) if not market.empty else 0
    saved_scan = st.session_state.get("scan_results", pd.DataFrame())
    saved_corp = st.session_state.get("corp_alerts", pd.DataFrame())

    a, b, c, d = st.columns(4)
    a.metric("INSTRUMEN API", total if total else "—")
    b.metric("UNIVERSE FILTERED", len(universe) if not universe.empty else "—")
    c.metric("TECHNICAL SCANNED", len(saved_scan) if not saved_scan.empty else 0)
    d.metric("CORPORATE ALERTS", len(saved_corp) if not saved_corp.empty else 0)

    st.divider()
    st.subheader("Dual Intelligence Engines")
    x, y = st.columns(2)
    with x:
        st.markdown("""
        <div class="signal-card"><div class="metric-label">INVESTMENT INTELLIGENCE</div>
        <h3>Multibagger & Corporate Catalyst</h3>
        <p class="metric-sub">Fundamental growth, valuation, ownership, rights issue,
        acquisition, change of control, and early accumulation.</p></div>
        """, unsafe_allow_html=True)
    with y:
        st.markdown("""
        <div class="signal-card"><div class="metric-label">TRADING INTELLIGENCE</div>
        <h3>Day Trade & Swing Trade</h3>
        <p class="metric-sub">Trend, momentum, breakout, traded value, volatility,
        foreign flow where supplied, and risk-managed trade plans.</p></div>
        """, unsafe_allow_html=True)

    st.info("Mulai dengan LOAD / REFRESH MARKET. Setelah universe termuat, jalankan Investment Screener atau Trading Screener.")

    if not saved_scan.empty:
        st.subheader("Last Technical Scan")
        st.dataframe(saved_scan.sort_values("Technical Score", ascending=False).head(15),
                     use_container_width=True, hide_index=True)


# ============================================================
# CORPORATE INTELLIGENCE
# ============================================================

elif page == "Corporate Intelligence":
    st.title("Corporate Action Intelligence")
    st.caption("Backdoor listing clues · Right issue / HMETD · Change of control · Acquisition")

    lookback = st.selectbox(
        "Rentang laporan",
        [30, 60, 90, 180, 365],
        index=2,
        format_func=lambda d: f"{d} hari terakhir"
    )

    if st.button("REFRESH CORPORATE RADAR", type="primary", use_container_width=True):
        try:
            with st.spinner("Mengambil feed laporan dan kalender korporasi..."):
                get_reports.clear()
                get_calendar.clear()
                st.session_state["corp_reports"] = get_reports()
                st.session_state["corp_calendar"] = get_calendar()
        except Exception as exc:
            st.error(f"Corporate feed gagal: {exc}")

    reports = st.session_state.get("corp_reports", pd.DataFrame())
    calendar = st.session_state.get("corp_calendar", pd.DataFrame())
    alerts = corporate_alerts(reports, lookback)
    st.session_state["corp_alerts"] = alerts

    if reports is not None and not reports.empty:
        as_of = reports["_feed_as_of"].iloc[0] if "_feed_as_of" in reports.columns else "Tidak disediakan"
        stale = num(reports["_feed_stale_seconds"].iloc[0]) if "_feed_stale_seconds" in reports.columns else None
        a, b, c = st.columns(3)
        a.metric("REPORTS LOADED", len(reports))
        b.metric("MATCHED ALERTS", len(alerts))
        c.metric("FEED AS OF", str(as_of)[:19] or "N/A")
        if stale is not None and stale > 86400:
            st.warning(f"Feed terindikasi tertinggal {stale/3600:.1f} jam. Periksa sumber sebelum memakai alert.")

    tab1, tab2, tab3 = st.tabs(["BACKDOOR / CONTROL", "RIGHT ISSUE / HMETD", "ALL EVENTS"])

    with tab1:
        bdl = alerts[alerts["Kategori"].str.contains("BDL", case=False, na=False)] if not alerts.empty else pd.DataFrame()
        st.subheader(f"Backdoor Listing & Change of Control · {len(bdl)} alert")
        st.caption("Kata kunci hanya mendeteksi dokumen yang perlu diperiksa, bukan konfirmasi BDL.")
        if bdl.empty:
            st.info("Tidak ada alert dalam rentang tanggal yang dipilih atau feed belum dimuat.")
        else:
            for row in bdl.to_dict("records"):
                st.markdown('<div class="signal-card">', unsafe_allow_html=True)
                st.markdown(f"**{row['Emiten']}** · {row['Tanggal']}")
                st.markdown(f"**{row['Judul']}**")
                st.warning(row["Status"] + " · " + row["Kata Kunci"])
                if row["Ringkasan"]:
                    st.write(row["Ringkasan"])
                if row["URL"]:
                    st.markdown(f"[Buka dokumen sumber]({row['URL']})")
                st.markdown("</div>", unsafe_allow_html=True)

    with tab2:
        rights = alerts[alerts["Kategori"].str.contains("RIGHT ISSUE", case=False, na=False)] if not alerts.empty else pd.DataFrame()
        calendar_rights = pd.DataFrame()
        if not calendar.empty and "type" in calendar.columns:
            calendar_rights = calendar[calendar["type"].astype(str).str.contains("right|hm_etd|hmetd", case=False, na=False)]
        a, b = st.columns(2)
        a.metric("REPORT ALERTS", len(rights))
        b.metric("CALENDAR RIGHTS EVENTS", len(calendar_rights))
        if not calendar_rights.empty:
            st.markdown("#### Upcoming / scheduled rights events")
            st.dataframe(calendar_rights, use_container_width=True, hide_index=True)
        if not rights.empty:
            st.markdown("#### Reports mentioning HMETD")
            st.dataframe(rights.drop(columns=["Ringkasan"], errors="ignore"),
                         use_container_width=True, hide_index=True)
        if rights.empty and calendar_rights.empty:
            st.info("Belum ada event right issue pada feed atau kalender yang diterima.")

    with tab3:
        if calendar.empty:
            st.info("Kalender belum dimuat. Tekan REFRESH CORPORATE RADAR.")
        else:
            st.metric("Total calendar events", len(calendar))
            st.dataframe(calendar, use_container_width=True, hide_index=True)
            st.download_button("DOWNLOAD CORPORATE CALENDAR",
                calendar.to_csv(index=False).encode("utf-8"),
                "nexus_corporate_calendar.csv", "text/csv")
        if not alerts.empty:
            st.markdown("#### Report keyword alerts")
            st.dataframe(alerts.drop(columns=["Ringkasan"], errors="ignore"),
                         use_container_width=True, hide_index=True)

    st.caption("Untuk konfirmasi, buka dokumen keterbukaan informasi resmi emiten/BEI. Alert kata kunci tidak otomatis berarti transaksi BDL.")

# ============================================================
# INVESTMENT SCREENER
# ============================================================

elif page == "Investment Screener":
    st.title("Investment Intelligence")
    show_failed()
    st.caption("Multibagger candidate discovery · fundamental growth · corporate catalysts")

    if market.empty:
        st.warning("Load market universe terlebih dahulu di Command Center.")
    else:
        st.metric("Universe sesuai filter sidebar", len(universe))
        st.markdown("""
        <div class="signal-card"><b>Investment workflow</b>
        <p class="metric-sub">1. Pilih kandidat universe → 2. Jalankan technical pre-screen →
        3. Buka Stock Research untuk fundamental, ownership dan corporate action.</p></div>
        """, unsafe_allow_html=True)

        if st.button("RUN INVESTMENT PRE-SCREEN", type="primary", use_container_width=True):
            st.session_state["scan_results"] = run_technical_scan(universe, scan_count)
            st.session_state["scan_mode"] = "investment"
            st.rerun()

    scan = st.session_state.get("scan_results")
    if scan is not None and not scan.empty:
        st.subheader("Investment Candidate Ranking")
        view = scan.sort_values(
            ["Akumulasi Proxy", "Technical Score"],
            ascending=False
        )
        cols = ["Kode", "Nama", "Sektor", "Harga", "Market Cap",
                "Akumulasi Proxy", "Technical Score", "Return 20D %",
                "Return 60D %", "Foreign Net 20D", "Risk Score"]
        st.dataframe(view[[c for c in cols if c in view.columns]],
                     use_container_width=True, hide_index=True)
        st.download_button("DOWNLOAD INVESTMENT CANDIDATES",
            view.to_csv(index=False).encode("utf-8"),
            "nexus_investment_candidates.csv", "text/csv")

# ============================================================
# TRADING SCREENER
# ============================================================

elif page == "Trading Screener":
    st.title("Trading Intelligence")
    show_failed()
    st.caption("Day trade / swing trade technical ranking")

    if market.empty:
        st.warning("Load market universe terlebih dahulu di Command Center.")
    else:
        st.metric("Universe sesuai filter sidebar", len(universe))
        if st.button("RUN TRADING SCAN", type="primary", use_container_width=True):
            st.session_state["scan_results"] = run_technical_scan(universe, scan_count)
            st.session_state["scan_mode"] = "trading"
            st.rerun()

    scan = st.session_state.get("scan_results")
    if scan is not None and not scan.empty:
        render_signal_results(scan)
        st.caption("Score adalah rule-based technical score, bukan probabilitas profit atau rekomendasi otomatis.")

# ============================================================
# STOCK RESEARCH
# ============================================================

elif page == "Stock Research":
    st.title("Equity Research Workspace")
    st.caption("Fundamental · Technical · Ownership · Corporate actions · Broker flow")

    ticker = st.text_input("Kode emiten", placeholder="Contoh: CUAN").upper().strip()

    if st.button("LOAD FULL RESEARCH", type="primary", use_container_width=True) and ticker:
        try:
            with st.spinner(f"Mengambil data riset {ticker}..."):
                loaded = {
                    "research_history": get_daily_history(ticker, 500),
                    "research_stats": get_keystats(ticker),
                    "research_quote": get_quote(ticker),
                    "research_actions": get_corporate_actions(ticker),
                    "research_holders": get_shareholders(ticker),
                    "research_ticker": ticker,
                }
            st.session_state.pop("research_broker_flow", None)
            st.session_state.update(loaded)
        except Exception as exc:
            st.error(f"Data riset gagal dimuat, tampilan sebelumnya dipertahankan: {exc}")

    active_ticker = st.session_state.get("research_ticker")
    if active_ticker:
        hist = st.session_state.get("research_history", pd.DataFrame())
        stats = st.session_state.get("research_stats", {})
        quote = st.session_state.get("research_quote", {})
        actions = st.session_state.get("research_actions", pd.DataFrame())
        holders = st.session_state.get("research_holders", pd.DataFrame())

        st.subheader(f"{active_ticker} · {quote.get('name', '')}")
        q1, q2, q3 = st.columns(3)
        q1.metric("LAST PRICE", format_rupiah(quote.get("last")))
        q2.metric("CHANGE %", f"{num(quote.get('change_pct'), 0):.2f}%")
        q3.metric("MARKET STATUS", str(quote.get("market_status", "N/A")))

        fundamentals = fundamental_summary(stats)
        f1, f2, f3 = st.columns(3)
        f1.metric("FUNDAMENTAL SCORE", fundamentals["fundamental_score"] if fundamentals["fundamental_score"] is not None else "N/A")
        f2.metric("REVENUE GROWTH", f"{fundamentals['revenue_growth']:.1f}%" if fundamentals["revenue_growth"] is not None else "N/A")
        f3.metric("NET INCOME GROWTH", f"{fundamentals['net_income_growth']:.1f}%" if fundamentals["net_income_growth"] is not None else "N/A")

        ratios = fundamentals["ratios"]
        if not ratios.empty:
            st.markdown("#### Valuation & financial ratios")
            st.dataframe(ratios, use_container_width=True, hide_index=True)
        if not fundamentals["history"].empty:
            st.markdown("#### Annual / quarterly history")
            st.dataframe(fundamentals["history"], use_container_width=True, hide_index=True)

        tech = analyze_technical(hist)
        if tech:
            st.markdown("#### Technical snapshot")
            t1, t2, t3, t4 = st.columns(4)
            t1.metric("TECHNICAL SCORE", tech["Technical Score"])
            t2.metric("SIGNAL", tech["Sinyal"])
            t3.metric("ACCUMULATION PROXY", tech["Akumulasi Proxy"])
            t4.metric("RISK SCORE", tech["Risk Score"])

            date_col = next((c for c in ["date", "time", "datetime"] if c in hist.columns), None)
            if date_col:
                fig = go.Figure(go.Candlestick(
                    x=hist[date_col], open=hist["open"], high=hist["high"],
                    low=hist["low"], close=hist["close"], name=active_ticker
                ))
                fig.add_trace(go.Scatter(x=hist[date_col], y=hist["close"].rolling(20).mean(),
                                         name="MA20", line={"width": 1.4}))
                fig.add_trace(go.Scatter(x=hist[date_col], y=hist["close"].rolling(50).mean(),
                                         name="MA50", line={"width": 1.4}))
                fig.update_layout(template="plotly_dark", height=440,
                                  xaxis_rangeslider_visible=False,
                                  paper_bgcolor="#080f1c", plot_bgcolor="#080f1c")
                st.plotly_chart(fig, use_container_width=True)

        if not actions.empty:
            st.markdown("#### Corporate action history")
            st.dataframe(actions, use_container_width=True, hide_index=True)
        if not holders.empty:
            st.markdown("#### Latest shareholder composition")
            st.dataframe(holders, use_container_width=True, hide_index=True)

        st.markdown("#### Broker flow (on-demand; settled session)")
        if st.button("LOAD BROKER FLOW", key="load_broker_flow"):
            try:
                st.session_state["research_broker_flow"] = get_broker_flow(active_ticker)
            except Exception as exc:
                st.error(f"Broker flow tidak tersedia: {exc}")
        broker_payload = st.session_state.get("research_broker_flow")
        if broker_payload:
            broker_data = pd.DataFrame(unwrap_data(broker_payload))
            broker_wrapper = broker_payload.get("data", {}) if isinstance(broker_payload, dict) else {}
            broker_date = broker_wrapper.get("date", "N/A") if isinstance(broker_wrapper, dict) else "N/A"
            st.caption(f"Session data: {broker_date} · broker-level data settles after market close.")
            if not broker_data.empty:
                st.dataframe(broker_data, use_container_width=True, hide_index=True)

# ============================================================
# SMART MONEY
# ============================================================

elif page == "Smart Money":
    st.title("Smart Money & Foreign Flow")
    st.caption("Market-wide foreign accumulation ranking; not a substitute for full broker analysis.")

    if st.button("LOAD TOP FOREIGN ACCUMULATION", type="primary", use_container_width=True):
        try:
            st.session_state["top_foreign"] = get_top_foreign()
        except Exception as exc:
            st.error(f"Foreign ranking gagal dimuat: {exc}")

    payload = st.session_state.get("top_foreign")
    if payload:
        frame = pd.DataFrame(unwrap_data(payload))
        data_obj = response_object(payload)
        st.caption(f"Session: {data_obj.get('date', 'N/A')}")
        if not frame.empty:
            st.dataframe(frame, use_container_width=True, hide_index=True)
    else:
        st.info("Tekan tombol untuk mengambil ranking foreign accumulation.")

    st.divider()
    st.markdown("#### Market movers by traded value")
    if st.button("LOAD MARKET MOVERS"):
        try:
            st.session_state["market_movers"] = get_market_movers()
        except Exception as exc:
            st.error(f"Market movers gagal dimuat: {exc}")
    movers_payload = st.session_state.get("market_movers")
    if movers_payload:
        movers = pd.DataFrame(unwrap_data(movers_payload))
        if not movers.empty:
            st.dataframe(movers, use_container_width=True, hide_index=True)

# ============================================================
# MARKET UNIVERSE
# ============================================================

elif page == "Market Universe":
    st.title("Custom Market Universe")
    st.caption("Atur filter di sidebar. Universe dihitung ulang berdasarkan pilihan.")
    if st.button("LOAD / REFRESH UNIVERSE", type="primary"):
        load_universe()
    if not market.empty:
        a, b = st.columns(2)
        a.metric("API INSTRUMENTS", len(market))
        b.metric("FILTERED UNIVERSE", len(universe))
        if not universe.empty:
            st.dataframe(universe, use_container_width=True, hide_index=True)
            st.download_button("DOWNLOAD CUSTOM UNIVERSE",
                universe.to_csv(index=False).encode("utf-8"),
                "nexus_custom_universe.csv", "text/csv")
    else:
        st.info("Universe belum dimuat.")

# ============================================================
# WATCHLIST
# ============================================================

elif page == "Watchlist":
    st.title("Research Watchlist")
    ticker = st.text_input("Tambah ticker", placeholder="Contoh: BRMS").upper().strip()
    if st.button("ADD TICKER") and ticker:
        items = st.session_state.get("watchlist", [])
        if ticker not in items:
            items.append(ticker)
        st.session_state["watchlist"] = items

    items = st.session_state.get("watchlist", [])
    if items:
        for item in items:
            left, right = st.columns([4, 1])
            left.write(f"**{item}**")
            if right.button("REMOVE", key=f"remove_{item}"):
                items.remove(item)
                st.session_state["watchlist"] = items
                st.rerun()
    else:
        st.info("Watchlist masih kosong.")

# ------------------------------- FOOTER -------------------------------

st.divider()
st.caption(
    "NEXUS BEI · Hybrid data terminal. Technical and fundamental scores are transparent "
    "rule-based screening metrics, not trained-AI predictions or profit probabilities. "
    "Corporate keyword matches are alerts, not proof of backdoor listing. "
    "Verify material information with official IDX / issuer disclosures."
)
