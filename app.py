
import os
from datetime import date, timedelta

import requests
import pandas as pd
import streamlit as st
import plotly.graph_objects as go

# =========================================================
# NEXUS BEI — HYBRID EQUITY INTELLIGENCE TERMINAL
# =========================================================

st.set_page_config(
    page_title="NEXUS BEI | Equity Intelligence",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ------------------------- DESIGN -------------------------

st.markdown("""
<style>
:root {
    --bg:#080f1c;
    --panel:#101c2d;
    --line:rgba(148,163,184,.16);
    --muted:#91a4bb;
    --text:#edf4fc;
    --mint:#35d6a5;
    --blue:#62a9ff;
}

.stApp {
    background:
      radial-gradient(ellipse at 12% 0%,rgba(35,111,139,.18),transparent 34%),
      radial-gradient(ellipse at 88% 8%,rgba(49,92,168,.15),transparent 30%),
      var(--bg);
    color:var(--text);
}

[data-testid="stHeader"] {
    background:rgba(8,15,28,.8);
}

[data-testid="stSidebar"] {
    background:linear-gradient(180deg,#0d1929,#0a1422);
    border-right:1px solid var(--line);
}

.block-container {
    max-width:1600px;
    padding:1.3rem 1.5rem 3rem;
}

h1,h2,h3,h4 {
    color:var(--text)!important;
}

p,label {
    color:#c3d0df;
}

.metric-card,.signal-card {
    background:linear-gradient(145deg,#16273d,#0d1a2b);
    border:1px solid var(--line);
    border-radius:16px;
    padding:18px;
    margin-bottom:10px;
}

.metric-label {
    color:var(--muted);
    font-size:11px;
    font-weight:700;
    letter-spacing:1px;
}

.metric-value {
    color:#f4f8ff;
    font-size:27px;
    font-weight:800;
    margin-top:8px;
}

.metric-sub {
    color:var(--muted);
    font-size:11px;
}

.green {color:#35d6a5!important;}
.red {color:#ff7185!important;}
.yellow {color:#f5c66a!important;}
.blue {color:#62a9ff!important;}

div[data-testid="stMetric"] {
    background:#14263c;
    border:1px solid var(--line);
    padding:14px;
    border-radius:14px;
}

div[data-testid="stMetricLabel"] p {
    color:#91a4bb!important;
    font-size:11px;
}

div[data-testid="stMetricValue"] {
    color:#f4f8ff!important;
    font-weight:800;
}

.stButton button,.stDownloadButton button {
    background:linear-gradient(135deg,#167c70,#155b70);
    color:white;
    border:1px solid rgba(53,214,165,.3);
    border-radius:10px;
    min-height:42px;
    font-weight:750;
}

[data-testid="stDataFrame"] {
    border:1px solid var(--line);
    border-radius:12px;
}

hr {
    border-color:var(--line);
}

@media(max-width:700px) {
    .block-container {
        padding:.8rem .7rem 2rem;
    }
    .metric-value {
        font-size:22px;
    }
}
</style>
""", unsafe_allow_html=True)

st.markdown("""
<div style="
display:flex;justify-content:space-between;align-items:center;
padding:16px;margin-bottom:20px;
border:1px solid rgba(148,163,184,.16);
border-radius:16px;
background:linear-gradient(110deg,#132b3d,#0f1b2e);
">
 <div>
  <div style="font-size:23px;font-weight:900;color:#f2f7fc;">
   NEXUS <span style="color:#35d6a5;">BEI</span>
  </div>
  <div style="font-size:10px;letter-spacing:1.5px;color:#91a4bb;">
   HYBRID AI EQUITY INTELLIGENCE TERMINAL
  </div>
 </div>
 <div style="font-size:10px;color:#35d6a5;font-weight:800;">
   MARKET INTELLIGENCE
 </div>
</div>
""", unsafe_allow_html=True)

# ------------------------- API ----------------------------

BASE = "https://use.api.co.id/idx/v2"

API_KEY = st.secrets.get(
    "API_CO_ID_KEY",
    os.getenv("API_CO_ID_KEY", "")
)

if not API_KEY:
    st.error("API key belum ditemukan. Periksa Streamlit Secrets.")
    st.stop()

HEADERS = {"x-api-co-id": API_KEY}


def api_get(path, params=None):
    response = requests.get(
        BASE + path,
        headers=HEADERS,
        params=params,
        timeout=30
    )
    response.raise_for_status()
    result = response.json()

    if isinstance(result, dict) and result.get("is_success") is False:
        raise RuntimeError(result.get("message", "API error"))

    return result


def extract_rows(result):
    if not isinstance(result, dict):
        return []

    data = result.get("data", {})

    if isinstance(data, dict):
        rows = data.get("data", [])
        return rows if isinstance(rows, list) else []

    return data if isinstance(data, list) else []


@st.cache_data(ttl=3600, show_spinner=False)
def get_market():
    all_rows = []
    cursor = None

    for _ in range(100):
        params = {"index": "IHSG", "limit": 100}

        if cursor:
            params["cursor"] = cursor

        result = api_get("/instruments", params)
        all_rows.extend(extract_rows(result))

        data = result.get("data", {})
        meta = data.get("meta", {}) if isinstance(data, dict) else {}
        next_cursor = meta.get("cursor")

        if not next_cursor or next_cursor == cursor:
            break

        cursor = next_cursor

    df = pd.DataFrame(all_rows)

    if not df.empty and "symbol" in df.columns:
        df = df.drop_duplicates("symbol")

    return df


@st.cache_data(ttl=1800, show_spinner=False)
def get_history(symbol):
    end = date.today()
    start = end - timedelta(days=180)

    result = api_get(
        f"/chart/daily/{symbol}",
        {
            "timeframe": "1d",
            "from": start.isoformat(),
            "to": end.isoformat(),
            "order": "asc"
        }
    )

    df = pd.DataFrame(extract_rows(result))

    if df.empty:
        return df

    df.columns = [str(c).lower() for c in df.columns]

    for col in ["open", "high", "low", "close", "volume"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    return df


@st.cache_data(ttl=900, show_spinner=False)
def get_news():
    result = api_get(
        "/news",
        {"category": "reports", "limit": 100}
    )
    return pd.DataFrame(extract_rows(result))


# --------------------- TECHNICAL ENGINE -------------------

def analyze(df):
    required = ["open", "high", "low", "close", "volume"]

    if df.empty or not all(c in df.columns for c in required):
        return None

    df = df.dropna(subset=required).copy()

    if len(df) < 50:
        return None

    close = df["close"]
    high = df["high"]
    low = df["low"]
    volume = df["volume"]

    price = float(close.iloc[-1])

    if price <= 0:
        return None

    ma20 = float(close.tail(20).mean())
    ma50 = float(close.tail(50).mean())

    avg_volume = float(volume.tail(20).iloc[:-1].median())

    volume_ratio = (
        float(volume.iloc[-1]) / avg_volume
        if avg_volume > 0 else 0
    )

    ret5 = float((price / close.iloc[-6] - 1) * 100)
    ret20 = float((price / close.iloc[-21] - 1) * 100)

    up_volume = float(volume[close.diff() > 0].tail(20).sum())
    down_volume = float(volume[close.diff() < 0].tail(20).sum())
    total_volume = up_volume + down_volume

    buying_pressure = (
        up_volume / total_volume * 100
        if total_volume > 0 else 50
    )

    previous_close = close.shift(1)

    tr = pd.concat([
        high - low,
        (high - previous_close).abs(),
        (low - previous_close).abs()
    ], axis=1).max(axis=1)

    atr = float(tr.tail(14).mean())
    atr_pct = atr / price * 100

    support = float(low.tail(20).min())
    resistance = float(high.tail(20).iloc[:-1].max())

    # ACCUMULATION PROXY
    accumulation = 0

    if volume_ratio >= 1.3:
        accumulation += 20
    if volume_ratio >= 1.8:
        accumulation += 10
    if buying_pressure >= 55:
        accumulation += 20
    if price >= ma20:
        accumulation += 15
    if ma20 >= ma50:
        accumulation += 15
    if -5 <= ret20 <= 12:
        accumulation += 10
    if atr_pct <= 6:
        accumulation += 10

    # MOMENTUM
    momentum = 0

    if price > ma20:
        momentum += 20
    if ma20 > ma50:
        momentum += 20
    if ret5 > 0:
        momentum += 15
    if ret20 > 0:
        momentum += 15
    if price > resistance:
        momentum += 20
    if volume_ratio >= 1.5:
        momentum += 10

    accumulation = min(accumulation, 100)
    momentum = min(momentum, 100)

    # RISK
    risk = 0

    if atr_pct > 8:
        risk += 30
    if volume_ratio > 5:
        risk += 20
    if ret5 > 20:
        risk += 25
    if price < ma50:
        risk += 15
    if volume.iloc[-1] <= 0:
        risk += 50

    risk = min(risk, 100)

    score = round(
        accumulation * 0.45
        + momentum * 0.40
        + (100 - risk) * 0.15
    )

    # USER'S REQUESTED SCORE BANDS
    if score >= 80 and risk < 70:
        signal = "STRONG BUY"
    elif score >= 75 and risk < 70:
        signal = "BUY"
    elif score >= 50:
        signal = "HOLD"
    elif score >= 30:
        signal = "SELL"
    else:
        signal = "STRONG SELL"

    # TRADE PLAN ESTIMATES
    entry = price
    stop = max(0, min(support, price - 1.5 * atr))
    risk_per_share = max(entry - stop, 0)

    tp1 = entry + risk_per_share * 1.5
    tp2 = entry + risk_per_share * 2
    tp3 = entry + risk_per_share * 3

    rr = (
        (tp2 - entry) / risk_per_share
        if risk_per_share > 0 else 0
    )

    reasons = []

    if price > ma20:
        reasons.append("Harga di atas MA20")
    if ma20 > ma50:
        reasons.append("Tren MA20 di atas MA50")
    if volume_ratio >= 1.3:
        reasons.append("Volume meningkat")
    if buying_pressure >= 55:
        reasons.append("Tekanan volume naik dominan")
    if price > resistance:
        reasons.append("Harga menembus resistance")
    if risk >= 70:
        reasons.append("Risiko volatilitas tinggi")

    return {
        "Harga": price,
        "Skor AI": score,
        "Akumulasi": accumulation,
        "Momentum": momentum,
        "Risiko": risk,
        "Volume Ratio": round(volume_ratio, 2),
        "Buying Pressure": round(buying_pressure, 1),
        "Return 5D": round(ret5, 2),
        "Return 20D": round(ret20, 2),
        "Sinyal": signal,
        "Entry": round(entry, 2),
        "Stop Loss": round(stop, 2),
        "TP1": round(tp1, 2),
        "TP2": round(tp2, 2),
        "TP3": round(tp3, 2),
        "Risk Reward": round(rr, 2),
        "Support": round(support, 2),
        "Resistance": round(resistance, 2),
        "Alasan": "; ".join(reasons) if reasons else "Belum ada konfirmasi kuat"
    }


# ------------------------- SIDEBAR ------------------------

st.sidebar.markdown("## NEXUS BEI")
st.sidebar.caption("EQUITY INTELLIGENCE")

page = st.sidebar.radio(
    "NAVIGATION",
    [
        "Overview",
        "Full Market Scanner",
        "AI Signal Center",
        "Early Accumulation",
        "Corporate Radar",
        "Stock Detail",
        "My Watchlist"
    ]
)

st.sidebar.divider()
st.sidebar.markdown("### SCAN CONFIGURATION")

batch_size = st.sidebar.selectbox(
    "Jumlah saham per scan",
    [40, 100, 200, 300],
    index=1
)

exclude_bank = st.sidebar.checkbox("Filter sektor bank", True)
exclude_lq = st.sidebar.checkbox("Filter LQ45 / IDX30", True)

st.sidebar.caption(
    "Scan bertahap untuk mengendalikan penggunaan kuota API."
)

# ------------------------- STATE --------------------------

market = st.session_state.get("market")
results = st.session_state.get("results")


def metric_card(label, value, sub=""):
    st.markdown(f"""
    <div class="metric-card">
      <div class="metric-label">{label}</div>
      <div class="metric-value">{value}</div>
      <div class="metric-sub">{sub}</div>
    </div>
    """, unsafe_allow_html=True)


def load_market_action():
    try:
        with st.spinner("Mengambil daftar instrumen BEI..."):
            data = get_market()

        st.session_state["market"] = data
        st.success(f"{len(data)} instrumen diterima dari API.")
        st.rerun()

    except Exception as e:
        st.error(f"Gagal memuat pasar: {e}")


def prepare_candidates(data):
    candidates = data.copy()

    if exclude_bank and "sector" in candidates.columns:
        candidates = candidates[
            ~candidates["sector"].astype(str).str.contains(
                "bank|financial", case=False, na=False
            )
        ]

    if exclude_lq and "indexes" in candidates.columns:
        candidates = candidates[
            ~candidates["indexes"].apply(
                lambda x: any(
                    i in ["LQ45", "IDX30"] for i in x
                ) if isinstance(x, list) else False
            )
        ]

    return candidates


def run_scan():
    if market is None or market.empty:
        st.warning("Muat daftar instrumen terlebih dahulu.")
        return

    candidates = prepare_candidates(market).head(int(batch_size))

    if candidates.empty:
        st.warning("Tidak ada kandidat yang dapat dipindai.")
        return

    output = []
    progress = st.progress(0)
    status = st.empty()

    for i, row in enumerate(candidates.to_dict("records")):
        symbol = str(row.get("symbol", "")).strip()

        status.write(
            f"Menganalisis {symbol} ({i + 1}/{len(candidates)})"
        )

        try:
            history = get_history(symbol)
            metrics = analyze(history)

            if metrics:
                output.append({
                    "Kode": symbol,
                    "Nama": row.get("name", ""),
                    "Sektor": row.get("sector", ""),
                    **metrics
                })

        except Exception:
            pass

        progress.progress((i + 1) / len(candidates))

    progress.empty()
    status.empty()

    st.session_state["results"] = pd.DataFrame(output)
    st.rerun()


def show_signal_table(data):
    if data is None or data.empty:
        st.info("Belum ada hasil analisis.")
        return

    columns = [
        "Kode", "Nama", "Harga", "Skor AI", "Sinyal",
        "Akumulasi", "Momentum", "Risiko",
        "Volume Ratio", "Entry", "Stop Loss",
        "TP1", "TP2", "TP3"
    ]

    available = [c for c in columns if c in data.columns]

    st.dataframe(
        data[available],
        use_container_width=True,
        hide_index=True
    )


# =========================================================
# OVERVIEW
# =========================================================

if page == "Overview":

    st.title("Market Command Center")
    st.caption("Hybrid BEI market intelligence dashboard.")

    c1, c2 = st.columns([3, 1])

    with c1:
        st.markdown("### MARKET OVERVIEW")
        st.caption("Monitor instrumen dan sinyal teknikal dalam satu terminal.")

    with c2:
        if st.button("LOAD MARKET", use_container_width=True):
            load_market_action()

    total = len(market) if market is not None else 0

    buy_count = 0
    sell_count = 0
    hold_count = 0

    if results is not None and not results.empty:
        buy_count = int(
            results["Sinyal"].isin(["BUY", "STRONG BUY"]).sum()
        )
        sell_count = int(
            results["Sinyal"].isin(["SELL", "STRONG SELL"]).sum()
        )
        hold_count = int(
            (results["Sinyal"] == "HOLD").sum()
        )

    a, b, c, d = st.columns(4)

    with a:
        metric_card("INSTRUMENTS", total or "--", "API market universe")

    with b:
        metric_card("BUY SIGNALS", buy_count, "Hasil scan")

    with c:
        metric_card("SELL SIGNALS", sell_count, "Hasil scan")

    with d:
        metric_card(
            "SCAN STATUS",
            "READY" if results is not None else "WAITING",
            "Technical engine"
        )

    st.divider()
    st.subheader("AI SIGNAL LEADERBOARD")

    if results is not None and not results.empty:
        top = results.sort_values("Skor AI", ascending=False).head(10)
        show_signal_table(top)
    else:
        st.info("Belum ada hasil scan. Muat market lalu buka AI Signal Center.")

    st.divider()
    st.subheader("SIGNAL SCORE GUIDE")

    x1, x2, x3, x4, x5 = st.columns(5)

    x1.metric("80–100", "STRONG BUY")
    x2.metric("75–79", "BUY")
    x3.metric("50–74", "HOLD")
    x4.metric("30–49", "SELL")
    x5.metric("0–29", "STRONG SELL")


# =========================================================
# FULL MARKET SCANNER
# =========================================================

elif page == "Full Market Scanner":

    st.title("Full Market Scanner")
    st.caption("Daftar instrumen yang dikembalikan oleh penyedia data.")

    if st.button("LOAD FULL MARKET", type="primary"):
        load_market_action()

    if market is not None and not market.empty:
        st.metric("Instrumen diterima", len(market))

        st.dataframe(
            market,
            use_container_width=True,
            hide_index=True
        )

        st.download_button(
            "DOWNLOAD MARKET CSV",
            market.to_csv(index=False).encode("utf-8"),
            "nexus_bei_market.csv",
            "text/csv"
        )


# =========================================================
# AI SIGNAL CENTER
# =========================================================

elif page == "AI Signal Center":

    st.title("AI Signal Center")
    st.caption("Technical score • BUY / HOLD / SELL • Trade plan")

    if market is None or market.empty:
        st.warning("Muat daftar saham melalui Overview atau Full Market Scanner.")
    else:
        candidates = prepare_candidates(market)

        st.metric("Kandidat tersedia", len(candidates))

        if st.button("RUN AI SIGNAL SCAN", type="primary"):
            run_scan()

        results = st.session_state.get("results")

        if results is not None and not results.empty:

            results = results.sort_values(
                "Skor AI", ascending=False
            )

            a, b, c = st.columns(3)

            a.metric(
                "BUY",
                int(results["Sinyal"].isin(["BUY", "STRONG BUY"]).sum())
            )
            b.metric(
                "HOLD",
                int((results["Sinyal"] == "HOLD").sum())
            )
            c.metric(
                "SELL",
                int(results["Sinyal"].isin(["SELL", "STRONG SELL"]).sum())
            )

            st.divider()

            selected = st.selectbox(
                "Filter sinyal",
                [
                    "ALL",
                    "STRONG BUY",
                    "BUY",
                    "HOLD",
                    "SELL",
                    "STRONG SELL"
                ]
            )

            view = results.copy()

            if selected != "ALL":
                view = view[view["Sinyal"] == selected]

            show_signal_table(view)

            if not view.empty:
                detail_symbol = st.selectbox(
                    "Lihat alasan sinyal",
                    view["Kode"].tolist()
                )

                detail = view[view["Kode"] == detail_symbol].iloc[0]

                st.markdown("### " + detail_symbol)

                st.markdown(
                    f"""
                    <div class="signal-card">
                      <div class="metric-label">TECHNICAL SCORE</div>
                      <div class="metric-value green">{detail['Skor AI']}/100</div>
                      <h3>{detail['Sinyal']}</h3>
                      <p>{detail['Alasan']}</p>
                    </div>
                    """,
                    unsafe_allow_html=True
                )

                p1, p2, p3 = st.columns(3)
                p1.metric("ENTRY", detail["Entry"])
                p2.metric("STOP LOSS", detail["Stop Loss"])
                p3.metric("RISK REWARD", detail["Risk Reward"])

                t1, t2, t3 = st.columns(3)
                t1.metric("TP1", detail["TP1"])
                t2.metric("TP2", detail["TP2"])
                t3.metric("TP3", detail["TP3"])

            st.download_button(
                "DOWNLOAD SIGNAL CSV",
                view.to_csv(index=False).encode("utf-8"),
                "nexus_bei_signals.csv",
                "text/csv"
            )


# =========================================================
# EARLY ACCUMULATION
# =========================================================

elif page == "Early Accumulation":

    st.title("Early Accumulation Radar")
    st.caption("Volume behavior • Price structure • Momentum")

    if results is None or results.empty:
        st.info("Jalankan AI Signal Scan terlebih dahulu.")
    else:
        early = results.sort_values(
            ["Akumulasi", "Volume Ratio"],
            ascending=False
        )

        cols = [
            "Kode", "Nama", "Harga", "Skor AI",
            "Akumulasi", "Volume Ratio",
            "Buying Pressure", "Return 5D", "Sinyal"
        ]

        st.dataframe(
            early[[c for c in cols if c in early.columns]],
            use_container_width=True,
            hide_index=True
        )

        st.caption(
            "Akumulasi adalah proksi teknikal dari harga dan volume, "
            "bukan data transaksi broker atau bukti bandar membeli."
        )


# =========================================================
# CORPORATE RADAR
# =========================================================

elif page == "Corporate Radar":

    st.title("Corporate Action Radar")
    st.caption("Keyword screening pada feed berita/laporan penyedia data.")

    if st.button("FETCH CORPORATE NEWS", type="primary"):
        try:
            with st.spinner("Mengambil feed..."):
                st.session_state["news"] = get_news()
        except Exception as e:
            st.error(f"Feed gagal dimuat: {e}")

    news = st.session_state.get("news")

    if news is not None and not news.empty:

        keywords = [
            "akuisisi",
            "pengendali",
            "pengambilalihan",
            "merger",
            "right issue",
            "private placement",
            "perubahan pemegang saham",
            "divestasi",
            "rups",
            "perubahan bisnis",
            "backdoor listing"
        ]

        for item in news.to_dict("records"):

            title = str(item.get("title", ""))
            summary = str(item.get("summary", ""))
            combined = (title + " " + summary).lower()

            found = [k for k in keywords if k in combined]

            st.markdown(
                f'<div class="signal-card"><b>{title}</b></div>',
                unsafe_allow_html=True
            )

            if found:
                st.warning("Keyword terdeteksi: " + ", ".join(found))

            if summary:
                st.write(summary)

            url = item.get("url")

            if url:
                st.markdown(f"[Buka sumber laporan]({url})")

            st.divider()

    else:
        st.info(
            "Belum ada feed. Endpoint dan cakupan berita perlu diverifikasi "
            "jika penyedia data tidak mengembalikan laporan."
        )


# =========================================================
# STOCK DETAIL
# =========================================================

elif page == "Stock Detail":

    st.title("Stock Intelligence")
    st.caption("Analisis historis saham individual.")

    symbol = st.text_input(
        "Kode saham",
        placeholder="Contoh: HRUM"
    ).upper().strip()

    if st.button("ANALYZE STOCK", type="primary") and symbol:

        try:
            with st.spinner("Menganalisis data historis..."):
                df = get_history(symbol)

            if df.empty:
                st.warning("Data historis tidak tersedia.")
            else:
                metrics = analyze(df)

                if metrics:

                    st.markdown(
                        f"""
                        <div class="signal-card">
                          <div class="metric-label">TECHNICAL SIGNAL</div>
                          <h2>{metrics['Sinyal']}</h2>
                          <div class="metric-label">SCORE</div>
                          <div class="metric-value green">
                            {metrics['Skor AI']}/100
                          </div>
                          <p>{metrics['Alasan']}</p>
                        </div>
                        """,
                        unsafe_allow_html=True
                    )

                    a, b, c = st.columns(3)
                    a.metric("ENTRY", metrics["Entry"])
                    b.metric("STOP LOSS", metrics["Stop Loss"])
                    c.metric("RISK REWARD", metrics["Risk Reward"])

                    x, y, z = st.columns(3)
                    x.metric("TP1", metrics["TP1"])
                    y.metric("TP2", metrics["TP2"])
                    z.metric("TP3", metrics["TP3"])

                date_col = next(
                    (
                        col for col in ["date", "datetime", "time"]
                        if col in df.columns
                    ),
                    None
                )

                if date_col:
                    df[date_col] = pd.to_datetime(df[date_col])

                    fig = go.Figure()

                    fig.add_trace(go.Candlestick(
                        x=df[date_col],
                        open=df["open"],
                        high=df["high"],
                        low=df["low"],
                        close=df["close"],
                        name=symbol
                    ))

                    fig.update_layout(
                        template="plotly_dark",
                        title=f"{symbol} DAILY CHART",
                        height=480,
                        xaxis_rangeslider_visible=False,
                        paper_bgcolor="#080f1c",
                        plot_bgcolor="#080f1c"
                    )

                    st.plotly_chart(fig, use_container_width=True)

                    st.subheader("Volume")
                    st.bar_chart(
                        df.set_index(date_col)["volume"]
                    )

        except Exception as e:
            st.error(f"Analisis gagal: {e}")


# =========================================================
# WATCHLIST
# =========================================================

elif page == "My Watchlist":

    st.title("My Watchlist")
    st.caption("Daftar saham yang ingin dipantau.")

    symbol_input = st.text_input(
        "Tambah kode saham",
        placeholder="Contoh: HRUM"
    ).upper().strip()

    if st.button("ADD STOCK") and symbol_input:

        watch = st.session_state.get("watchlist", [])

        if symbol_input not in watch:
            watch.append(symbol_input)

        st.session_state["watchlist"] = watch

    watch = st.session_state.get("watchlist", [])

    if watch:

        for symbol in watch:

            a, b = st.columns([4, 1])
            a.markdown(f"**{symbol}**")

            if b.button("REMOVE", key=f"remove_{symbol}"):
                watch.remove(symbol)
                st.session_state["watchlist"] = watch
                st.rerun()

    else:
        st.info("Watchlist masih kosong.")


# =========================================================
# FOOTER
# =========================================================

st.divider()

st.markdown("""
<div style="text-align:center;color:#71859d;font-size:11px;">
NEXUS BEI • HYBRID EQUITY INTELLIGENCE TERMINAL<br>
Technical scores are rule-based indicators, not trained AI predictions.
Accumulation is a price-volume proxy, not broker-flow data.
Verify corporate actions through official IDX disclosures.
</div>
""", unsafe_allow_html=True)
