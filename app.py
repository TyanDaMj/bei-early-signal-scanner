
import os
import requests
import pandas as pd
import streamlit as st
import plotly.graph_objects as go
from datetime import date, timedelta

# ==================================================
# PAGE CONFIG
# ==================================================
st.set_page_config(
    page_title="BEI AI Trading Terminal",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ==================================================
# PROFESSIONAL DARK UI
# ==================================================
st.markdown("""
<style>
.stApp {
    background: #0b1220;
    color: #e5edf7;
}
[data-testid="stSidebar"] {
    background: #101a2b;
    border-right: 1px solid #26364d;
}
.block-container {
    padding-top: 1.5rem;
    padding-bottom: 3rem;
    max-width: 1500px;
}
h1, h2, h3 {
    color: #edf4ff !important;
}
p, label {
    color: #b7c6d9;
}
.metric-card {
    background: linear-gradient(145deg,#17263a,#111c2d);
    border: 1px solid #293d55;
    padding: 18px;
    border-radius: 14px;
    min-height: 112px;
}
.metric-label {
    color: #91a6bf;
    font-size: 12px;
    letter-spacing: 1px;
}
.metric-value {
    color: #f4f8ff;
    font-size: 27px;
    font-weight: 800;
    margin-top: 8px;
}
.metric-sub {
    color: #8da2b9;
    font-size: 11px;
}
.signal-card {
    background: #142237;
    border: 1px solid #2c405b;
    border-radius: 13px;
    padding: 16px;
    margin-bottom: 10px;
}
.green {color:#36d6a0 !important;}
.red {color:#ff707d !important;}
.yellow {color:#f5c66a !important;}
.blue {color:#72b7ff !important;}
.small-muted {
    color: #8298b1;
    font-size: 12px;
}
div[data-testid="stMetric"] {
    background: #142237;
    border: 1px solid #293d55;
    padding: 12px;
    border-radius: 12px;
}
.stButton button {
    border-radius: 9px;
    font-weight: 700;
    min-height: 42px;
}
[data-testid="stDataFrame"] {
    border: 1px solid #293d55;
    border-radius: 10px;
}
hr {
    border-color: #26364d;
}
</style>
""", unsafe_allow_html=True)

# ==================================================
# API CONFIG
# ==================================================
BASE = "https://use.api.co.id/idx/v2"
API_KEY = st.secrets.get(
    "API_CO_ID_KEY",
    os.getenv("API_CO_ID_KEY", "")
)

if not API_KEY:
    st.error("API Key belum ditemukan. Periksa Streamlit Secrets.")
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

    if result.get("is_success") is False:
        raise RuntimeError(result.get("message", "API error"))

    return result


def extract_rows(result):
    data = result.get("data", {})

    if isinstance(data, dict):
        rows = data.get("data", [])
        return rows if isinstance(rows, list) else []

    return data if isinstance(data, list) else []


@st.cache_data(ttl=3600)
def get_market():
    all_rows = []
    cursor = None

    for _ in range(100):
        params = {"index": "IHSG", "limit": 100}

        if cursor:
            params["cursor"] = cursor

        result = api_get("/instruments", params)
        all_rows.extend(extract_rows(result))

        meta = result.get("data", {}).get("meta", {})
        cursor = meta.get("cursor")

        if not cursor:
            break

    df = pd.DataFrame(all_rows)

    if not df.empty and "symbol" in df.columns:
        df = df.drop_duplicates("symbol")

    return df


@st.cache_data(ttl=1800)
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


@st.cache_data(ttl=900)
def get_news():
    return pd.DataFrame(
        extract_rows(
            api_get("/news", {"category": "reports", "limit": 100})
        )
    )


# ==================================================
# TECHNICAL SIGNAL ENGINE
# ==================================================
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
        if total_volume else 50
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

    # EARLY ACCUMULATION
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

    if risk >= 70:
        signal = "STRONG SELL"
    elif score >= 80 and price > ma20 and volume_ratio >= 1.3:
        signal = "STRONG BUY"
    elif score >= 68 and accumulation >= 55:
        signal = "BUY"
    elif score <= 30 or (price < ma50 and ret5 < -5):
        signal = "SELL"
    else:
        signal = "HOLD"

    # ESTIMATED TRADE PLAN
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
        "Resistance": round(resistance, 2)
    }


# ==================================================
# SIDEBAR NAVIGATION
# ==================================================
st.sidebar.markdown("## 📈 BEI TERMINAL")
st.sidebar.caption("AI STOCK INTELLIGENCE")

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
st.sidebar.markdown("### SCAN SETTINGS")

batch_size = st.sidebar.selectbox(
    "Saham per scan",
    [40, 100, 200, 300],
    index=1
)

exclude_bank = st.sidebar.checkbox("Filter non-bank", True)
exclude_lq = st.sidebar.checkbox("Filter non-LQ45 / IDX30", True)

st.sidebar.caption(
    "Data bergantung pada cakupan API dan ketersediaan historis."
)


# ==================================================
# DATA STATE
# ==================================================
market = st.session_state.get("market")
results = st.session_state.get("results")


def metric_card(label, value, sub=""):
    st.markdown(
        f"""
        <div class="metric-card">
            <div class="metric-label">{label}</div>
            <div class="metric-value">{value}</div>
            <div class="metric-sub">{sub}</div>
        </div>
        """,
        unsafe_allow_html=True
    )


def load_market_action():
    try:
        with st.spinner("Mengambil daftar saham..."):
            data = get_market()
        st.session_state["market"] = data
        st.success(f"{len(data)} instrumen berhasil dimuat.")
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
        st.warning("Muat daftar saham terlebih dahulu.")
        return

    candidates = prepare_candidates(market)
    batch = candidates.head(int(batch_size))

    if batch.empty:
        st.warning("Tidak ada kandidat saham untuk dipindai.")
        return

    output = []
    progress = st.progress(0)
    status = st.empty()

    for i, row in enumerate(batch.to_dict("records")):
        symbol = str(row.get("symbol", "")).strip()
        status.write(f"Menganalisis {symbol} ({i+1}/{len(batch)})")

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

        progress.progress((i + 1) / len(batch))

    progress.empty()
    status.empty()

    st.session_state["results"] = pd.DataFrame(output)
    st.rerun()


# ==================================================
# OVERVIEW
# ==================================================
if page == "Overview":

    st.title("Market Overview")
    st.caption("BEI AI Trading Intelligence Dashboard")

    c1, c2 = st.columns([3, 1])

    with c1:
        st.markdown("### MARKET COMMAND CENTER")
        st.markdown(
            '<span class="small-muted">Monitor pasar dan sinyal saham dalam satu dashboard.</span>',
            unsafe_allow_html=True
        )

    with c2:
        if st.button("🔄 LOAD MARKET", use_container_width=True):
            load_market_action()

    total = len(market) if market is not None else 0

    buy_count = 0
    sell_count = 0

    if results is not None and not results.empty:
        buy_count = int(results["Sinyal"].isin(
            ["BUY", "STRONG BUY"]
        ).sum())

        sell_count = int(results["Sinyal"].isin(
            ["SELL", "STRONG SELL"]
        ).sum())

    a, b, c, d = st.columns(4)

    with a:
        metric_card("TOTAL INSTRUMENTS", total or "--", "API market universe")

    with b:
        metric_card("BUY CANDIDATES", buy_count, "Current scan")

    with c:
        metric_card("SELL SIGNALS", sell_count, "Current scan")

    with d:
        metric_card(
            "SCAN STATUS",
            "READY" if results is not None else "WAITING",
            "Scanner status"
        )

    st.divider()
    st.subheader("AI SIGNAL LEADERBOARD")

    if results is not None and not results.empty:
        top = results.sort_values("Skor AI", ascending=False).head(10)

        st.dataframe(
            top[[
                "Kode", "Harga", "Skor AI", "Sinyal",
                "Akumulasi", "Momentum", "Risiko"
            ]],
            use_container_width=True,
            hide_index=True
        )
    else:
        st.info("Belum ada hasil scan. Muat pasar lalu jalankan scanner.")

    st.divider()
    st.caption(
        "Signal Engine adalah model aturan teknikal eksperimental, "
        "bukan prediksi AI yang menjamin keuntungan."
    )


# ==================================================
# FULL MARKET SCANNER
# ==================================================
elif page == "Full Market Scanner":

    st.title("Full Market Scanner")
    st.caption("Daftar instrumen yang dikembalikan oleh penyedia data.")

    if st.button("🌐 MUAT SELURUH DAFTAR SAHAM", type="primary"):
        load_market_action()

    if market is not None and not market.empty:
        st.metric("Instrumen tersedia", len(market))

        st.dataframe(
            market,
            use_container_width=True,
            hide_index=True
        )

        st.download_button(
            "Download CSV",
            market.to_csv(index=False).encode("utf-8"),
            "bei_full_market.csv",
            "text/csv"
        )


# ==================================================
# AI SIGNAL CENTER
# ==================================================
elif page == "AI Signal Center":

    st.title("AI Signal Center")
    st.caption("BUY • HOLD • SELL • Entry • Stop Loss • Take Profit")

    if market is None or market.empty:
        st.warning("Muat daftar saham di Full Market Scanner terlebih dahulu.")
    else:
        candidates = prepare_candidates(market)
        st.write(f"Jumlah kandidat: {len(candidates)}")

        if st.button("🚀 RUN AI SIGNAL SCAN", type="primary"):
            run_scan()

        results = st.session_state.get("results")

        if results is not None and not results.empty:
            results = results.sort_values(
                "Skor AI", ascending=False
            )

            st.subheader("Signal Summary")

            x1, x2, x3 = st.columns(3)

            x1.metric("BUY", int(results["Sinyal"].isin(
                ["BUY", "STRONG BUY"]
            ).sum()))

            x2.metric("HOLD", int(
                (results["Sinyal"] == "HOLD").sum()
            ))

            x3.metric("SELL", int(results["Sinyal"].isin(
                ["SELL", "STRONG SELL"]
            ).sum()))

            st.divider()

            selected = st.selectbox(
                "Filter signal",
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

            st.dataframe(
                view,
                use_container_width=True,
                hide_index=True
            )

            st.download_button(
                "Download AI Signal CSV",
                view.to_csv(index=False).encode("utf-8"),
                "bei_ai_signal.csv",
                "text/csv"
            )


# ==================================================
# EARLY ACCUMULATION
# ==================================================
elif page == "Early Accumulation":

    st.title("Early Accumulation Radar")
    st.caption("Volume behavior • Price structure • Early momentum")

    if results is None or results.empty:
        st.info("Jalankan AI Signal Scan terlebih dahulu.")
    else:
        early = results.sort_values(
            ["Akumulasi", "Volume Ratio"],
            ascending=False
        )

        st.dataframe(
            early[[
                "Kode", "Harga", "Akumulasi",
                "Volume Ratio", "Buying Pressure",
                "Return 5D", "Sinyal"
            ]],
            use_container_width=True,
            hide_index=True
        )

        st.caption(
            "Skor akumulasi merupakan proksi teknikal, bukan bukti transaksi bandar."
        )


# ==================================================
# CORPORATE RADAR
# ==================================================
elif page == "Corporate Radar":

    st.title("Corporate Action Radar")
    st.caption("Keyword monitoring dari feed laporan API.")

    if st.button("🔎 AMBIL LAPORAN"):
        try:
            with st.spinner("Mengambil feed laporan..."):
                st.session_state["news"] = get_news()
        except Exception as e:
            st.error(f"Gagal mengambil feed: {e}")

    news = st.session_state.get("news")

    if news is not None and not news.empty:
        keywords = [
            "akuisisi", "pengendali", "pengambilalihan",
            "merger", "right issue", "private placement",
            "perubahan pemegang saham", "divestasi",
            "rups", "perubahan bisnis"
        ]

        for item in news.to_dict("records"):
            title = str(item.get("title", ""))
            summary = str(item.get("summary", ""))
            text = (title + " " + summary).lower()

            found = [k for k in keywords if k in text]

            st.markdown(
                f'<div class="signal-card"><b>{title}</b></div>',
                unsafe_allow_html=True
            )

            if found:
                st.warning("Keyword: " + ", ".join(found))

            if summary:
                st.write(summary)

            if item.get("url"):
                st.markdown(f"[Buka laporan]({item['url']})")

            st.divider()
    else:
        st.info("Belum ada feed laporan yang dimuat.")


# ==================================================
# STOCK DETAIL
# ==================================================
elif page == "Stock Detail":

    st.title("Stock Intelligence")

    symbol = st.text_input(
        "Masukkan kode saham",
        placeholder="Contoh: HRUM"
    ).upper().strip()

    if st.button("ANALYZE STOCK", type="primary") and symbol:
        try:
            df = get_history(symbol)

            if df.empty:
                st.warning("Data historis tidak tersedia.")
            else:
                metrics = analyze(df)

                if metrics:
                    st.subheader(f"{symbol} Signal Analysis")

                    st.markdown(
                        f"""
                        <div class="signal-card">
                        <div class="metric-label">AI SIGNAL</div>
                        <h2>{metrics['Sinyal']}</h2>
                        <div class="metric-label">AI SCORE</div>
                        <h1 class="green">{metrics['Skor AI']}/100</h1>
                        </div>
                        """,
                        unsafe_allow_html=True
                    )

                    p1, p2, p3 = st.columns(3)
                    p1.metric("Entry", metrics["Entry"])
                    p2.metric("Stop Loss", metrics["Stop Loss"])
                    p3.metric("Risk Reward", metrics["Risk Reward"])

                    t1, t2, t3 = st.columns(3)
                    t1.metric("TP1", metrics["TP1"])
                    t2.metric("TP2", metrics["TP2"])
                    t3.metric("TP3", metrics["TP3"])

                date_col = next(
                    (x for x in ["date", "datetime", "time"] if x in df.columns),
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
                        height=520,
                        xaxis_rangeslider_visible=False,
                        paper_bgcolor="#0b1220",
                        plot_bgcolor="#0b1220"
                    )

                    st.plotly_chart(
                        fig,
                        use_container_width=True
                    )

                    st.subheader("Trading Volume")
                    st.bar_chart(
                        df.set_index(date_col)["volume"]
                    )

        except Exception as e:
            st.error(f"Analisis gagal: {e}")


# ==================================================
# WATCHLIST
# ==================================================
elif page == "My Watchlist":

    st.title("My Watchlist")
    st.caption("Daftar saham yang ingin dipantau.")

    watch_input = st.text_input(
        "Tambah kode saham",
        placeholder="Contoh: HRUM"
    ).upper().strip()

    if st.button("ADD TO WATCHLIST") and watch_input:
        watch = st.session_state.get("watchlist", [])

        if watch_input not in watch:
            watch.append(watch_input)

        st.session_state["watchlist"] = watch

    watch = st.session_state.get("watchlist", [])

    if watch:
        st.write("### Saved Stocks")

        for symbol in watch:
            c1, c2 = st.columns([4, 1])
            c1.markdown(f"**{symbol}**")

            if c2.button("Remove", key=f"remove_{symbol}"):
                watch.remove(symbol)
                st.session_state["watchlist"] = watch
                st.rerun()
    else:
        st.info("Watchlist masih kosong.")

# ==================================================
# FOOTER
# ==================================================
st.divider()

st.markdown(
    """
    <div style="text-align:center;color:#71859d;font-size:11px;">
    BEI AI TRADING TERMINAL • EARLY SIGNAL INTELLIGENCE<br>
    Experimental technical analysis. Verify all corporate actions
    through official IDX disclosures.
    </div>
    """,
    unsafe_allow_html=True
)
