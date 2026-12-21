import os
from datetime import date, timedelta

import pandas as pd
import requests
import streamlit as st
import plotly.graph_objects as go

# =========================================================
# NEXUS BEI — HYBRID CORPORATE & EQUITY INTELLIGENCE
# =========================================================
st.set_page_config(
    page_title="NEXUS BEI | Corporate Intelligence",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded"
)

st.markdown("""
<style>
:root{--bg:#080f1c;--panel:#101c2d;--line:rgba(148,163,184,.16);
--muted:#91a4bb;--text:#edf4fc;--mint:#35d6a5;--blue:#62a9ff}
.stApp{background:radial-gradient(ellipse at 12% 0%,rgba(35,111,139,.18),transparent 34%),
radial-gradient(ellipse at 88% 8%,rgba(49,92,168,.15),transparent 30%),var(--bg);color:var(--text)}
[data-testid="stHeader"]{background:rgba(8,15,28,.8)}
[data-testid="stSidebar"]{background:linear-gradient(180deg,#0d1929,#0a1422);border-right:1px solid var(--line)}
.block-container{max-width:1600px;padding:1.2rem 1.4rem 3rem}
h1,h2,h3,h4{color:var(--text)!important}
p,label{color:#c3d0df}
.metric-card,.signal-card{background:linear-gradient(145deg,#16273d,#0d1a2b);
border:1px solid var(--line);border-radius:16px;padding:17px;margin-bottom:10px}
.metric-label{color:var(--muted);font-size:11px;font-weight:700;letter-spacing:1px}
.metric-value{color:#f4f8ff;font-size:26px;font-weight:800;margin-top:8px}
.metric-sub{color:var(--muted);font-size:11px}
div[data-testid="stMetric"]{background:#14263c;border:1px solid var(--line);padding:13px;border-radius:14px}
div[data-testid="stMetricLabel"] p{color:#91a4bb!important;font-size:11px}
div[data-testid="stMetricValue"]{color:#f4f8ff!important;font-weight:800}
.stButton button,.stDownloadButton button{background:linear-gradient(135deg,#167c70,#155b70);
color:white;border:1px solid rgba(53,214,165,.3);border-radius:10px;min-height:42px;font-weight:750}
[data-testid="stDataFrame"]{border:1px solid var(--line);border-radius:12px}
hr{border-color:var(--line)}
@media(max-width:700px){.block-container{padding:.7rem .65rem 2rem}}
</style>
""", unsafe_allow_html=True)

st.markdown("""
<div style="display:flex;justify-content:space-between;align-items:center;padding:15px;
margin-bottom:18px;border:1px solid rgba(148,163,184,.16);border-radius:16px;
background:linear-gradient(110deg,#132b3d,#0f1b2e)">
<div><div style="font-size:23px;font-weight:900;color:#f2f7fc">NEXUS
<span style="color:#35d6a5">BEI</span></div>
<div style="font-size:10px;letter-spacing:1.5px;color:#91a4bb">
CORPORATE & EQUITY INTELLIGENCE TERMINAL</div></div>
<div style="font-size:10px;color:#35d6a5;font-weight:800">HYBRID RADAR</div>
</div>
""", unsafe_allow_html=True)

BASE = "https://use.api.co.id/idx/v2"
API_KEY = st.secrets.get("API_CO_ID_KEY", os.getenv("API_CO_ID_KEY", ""))
if not API_KEY:
    st.error("API key belum ditemukan. Periksa Streamlit Secrets.")
    st.stop()
HEADERS = {"x-api-co-id": API_KEY}


def api_get(path, params=None):
    response = requests.get(BASE + path, headers=HEADERS, params=params, timeout=30)
    response.raise_for_status()
    payload = response.json()
    if isinstance(payload, dict) and payload.get("is_success") is False:
        raise RuntimeError(payload.get("message", "API error"))
    return payload


def rows(payload):
    data = payload.get("data", {}) if isinstance(payload, dict) else {}
    if isinstance(data, dict):
        result = data.get("data", [])
        return result if isinstance(result, list) else []
    return data if isinstance(data, list) else []


@st.cache_data(ttl=3600, show_spinner=False)
def get_market():
    collected, cursor = [], None
    for _ in range(100):
        params = {"index": "IHSG", "limit": 100}
        if cursor:
            params["cursor"] = cursor
        payload = api_get("/instruments", params)
        collected.extend(rows(payload))
        data = payload.get("data", {})
        meta = data.get("meta", {}) if isinstance(data, dict) else {}
        next_cursor = meta.get("cursor")
        if not next_cursor or next_cursor == cursor:
            break
        cursor = next_cursor
    frame = pd.DataFrame(collected)
    if not frame.empty and "symbol" in frame.columns:
        frame = frame.drop_duplicates("symbol")
    return frame


@st.cache_data(ttl=1800, show_spinner=False)
def get_history(symbol):
    end = date.today()
    start = end - timedelta(days=220)
    payload = api_get(
        f"/chart/daily/{symbol}",
        {"timeframe": "1d", "from": start.isoformat(),
         "to": end.isoformat(), "order": "asc"}
    )
    frame = pd.DataFrame(rows(payload))
    if frame.empty:
        return frame
    frame.columns = [str(c).lower() for c in frame.columns]
    for col in ["open", "high", "low", "close", "volume"]:
        if col in frame.columns:
            frame[col] = pd.to_numeric(frame[col], errors="coerce")
    return frame


@st.cache_data(ttl=300, show_spinner=False)
def get_reports():
    # Feed is newest-first. Keep the provider freshness metadata visible.
    payload = api_get(
        "/news",
        {"category": "reports", "limit": 100, "include_all_reports": "true"}
    )
    frame = pd.DataFrame(rows(payload))
    data = payload.get("data", {}) if isinstance(payload, dict) else {}
    meta = data.get("meta", {}) if isinstance(data, dict) else {}
    frame["_feed_as_of"] = meta.get("as_of", "")
    frame["_feed_stale_seconds"] = meta.get("stale_seconds", None)
    return frame


@st.cache_data(ttl=900, show_spinner=False)
def get_calendar():
    return pd.DataFrame(rows(api_get(
        "/market/calendar",
        {"from": date.today().isoformat(),
         "to": (date.today() + timedelta(days=365)).isoformat()}
    )))


BDL_TERMS = [
    "backdoor listing", "reverse takeover", "perubahan pengendali",
    "pengendali baru", "pengambilalihan", "akuisisi", "merger",
    "penggabungan usaha", "inbreng", "penyertaan saham",
    "injeksi aset", "transaksi material", "perubahan kegiatan usaha",
    "pemegang saham pengendali", "pengendalian perusahaan",
    "pengambilalihan saham"
]
RIGHTS_TERMS = [
    "right issue", "rights issue", "hm_etd", "hmetd", "pmhmetd",
    "hak memesan efek terlebih dahulu",
    "penambahan modal dengan hak memesan efek terlebih dahulu"
]


def build_report_alerts(frame, lookback_days=90):
    output = []
    if frame is None or frame.empty:
        return pd.DataFrame()

    # Exclude stale reports from the active opportunity radar.
    records = frame.copy()
    if "published_at" in records.columns:
        published = pd.to_datetime(records["published_at"], utc=True, errors="coerce")
        cutoff = pd.Timestamp.now(tz="UTC") - pd.Timedelta(days=int(lookback_days))
        records = records.loc[published.notna() & (published >= cutoff)].copy()

    for item in records.to_dict("records"):
        title = str(item.get("title", "") or "")
        summary = str(item.get("summary", "") or "")
        body = (title + " " + summary).lower()
        bdl = [word for word in BDL_TERMS if word in body]
        rights = [word for word in RIGHTS_TERMS if word in body]
        if not bdl and not rights:
            continue
        symbols = item.get("symbols", [])
        if not isinstance(symbols, list):
            symbols = [symbols] if symbols else []
        kinds = []
        if bdl:
            kinds.append("POTENSI BDL / PERUBAHAN KONTROL")
        if rights:
            kinds.append("RIGHT ISSUE / HMETD")
        output.append({
            "Tanggal": item.get("published_at", ""),
            "Emiten": ", ".join(str(x) for x in symbols) or "Ticker belum terpetakan",
            "Kategori": " + ".join(kinds),
            "Judul": title,
            "Kata kunci": "; ".join(bdl + rights),
            "Ringkasan": summary,
            "URL": item.get("url", "")
        })
    return pd.DataFrame(output)


def analyze(frame):
    required = ["open", "high", "low", "close", "volume"]
    if frame.empty or not all(c in frame.columns for c in required):
        return None
    frame = frame.dropna(subset=required).copy()
    if len(frame) < 50:
        return None
    close, high, low, volume = frame["close"], frame["high"], frame["low"], frame["volume"]
    price = float(close.iloc[-1])
    if price <= 0:
        return None
    ma20, ma50 = float(close.tail(20).mean()), float(close.tail(50).mean())
    median_vol = float(volume.tail(20).iloc[:-1].median())
    vol_ratio = float(volume.iloc[-1]) / median_vol if median_vol > 0 else 0
    ret5 = float((price / close.iloc[-6] - 1) * 100)
    ret20 = float((price / close.iloc[-21] - 1) * 100)
    up = float(volume[close.diff() > 0].tail(20).sum())
    down = float(volume[close.diff() < 0].tail(20).sum())
    pressure = up / (up + down) * 100 if up + down else 50
    prev = close.shift(1)
    tr = pd.concat([high-low, (high-prev).abs(), (low-prev).abs()], axis=1).max(axis=1)
    atr = float(tr.tail(14).mean())
    atr_pct = atr / price * 100
    support = float(low.tail(20).min())
    resistance = float(high.tail(20).iloc[:-1].max())

    acc = 0
    if vol_ratio >= 1.3: acc += 20
    if vol_ratio >= 1.8: acc += 10
    if pressure >= 55: acc += 20
    if price >= ma20: acc += 15
    if ma20 >= ma50: acc += 15
    if -5 <= ret20 <= 12: acc += 10
    if atr_pct <= 6: acc += 10

    mom = 0
    if price > ma20: mom += 20
    if ma20 > ma50: mom += 20
    if ret5 > 0: mom += 15
    if ret20 > 0: mom += 15
    if price > resistance: mom += 20
    if vol_ratio >= 1.5: mom += 10

    risk = 0
    if atr_pct > 8: risk += 30
    if vol_ratio > 5: risk += 20
    if ret5 > 20: risk += 25
    if price < ma50: risk += 15
    if volume.iloc[-1] <= 0: risk += 50
    risk = min(risk, 100)
    score = round(min(acc, 100)*.45 + min(mom, 100)*.40 + (100-risk)*.15)

    if score >= 80 and risk < 70: signal = "STRONG BUY"
    elif score >= 75 and risk < 70: signal = "BUY"
    elif score >= 50: signal = "HOLD"
    elif score >= 30: signal = "SELL"
    else: signal = "STRONG SELL"

    entry = price
    stop = max(0, min(support, price - 1.5*atr))
    unit_risk = max(entry-stop, 0)
    reasons = []
    if price > ma20: reasons.append("Harga di atas MA20")
    if ma20 > ma50: reasons.append("MA20 di atas MA50")
    if vol_ratio >= 1.3: reasons.append("Volume meningkat")
    if pressure >= 55: reasons.append("Tekanan volume naik dominan")
    if price > resistance: reasons.append("Menembus resistance")
    if risk >= 70: reasons.append("Risiko tinggi")
    return {
        "Harga": price, "Skor": score, "Sinyal": signal,
        "Akumulasi": acc, "Momentum": mom, "Risiko": risk,
        "Volume Ratio": round(vol_ratio, 2), "Buying Pressure": round(pressure, 1),
        "Return 5D": round(ret5, 2), "Return 20D": round(ret20, 2),
        "Entry": round(entry, 2), "Stop Loss": round(stop, 2),
        "TP1": round(entry + unit_risk*1.5, 2),
        "TP2": round(entry + unit_risk*2, 2),
        "TP3": round(entry + unit_risk*3, 2),
        "Alasan": "; ".join(reasons) or "Belum ada konfirmasi teknikal kuat"
    }


def run_scan(universe, limit):
    output = []
    batch = universe.head(int(limit))
    progress = st.progress(0)
    status = st.empty()
    for i, row in enumerate(batch.to_dict("records")):
        ticker = str(row.get("symbol", "")).strip()
        status.write(f"Menganalisis {ticker} — {i+1}/{len(batch)}")
        try:
            values = analyze(get_history(ticker))
            if values:
                output.append({
                    "Kode": ticker,
                    "Nama": row.get("name", ""),
                    "Sektor": row.get("sector", ""),
                    **values
                })
        except Exception:
            pass
        progress.progress((i+1)/len(batch))
    progress.empty()
    status.empty()
    return pd.DataFrame(output)


# -------------------------- NAV ---------------------------
st.sidebar.markdown("## NEXUS BEI")
st.sidebar.caption("CORPORATE INTELLIGENCE FIRST")
page = st.sidebar.radio("NAVIGATION", [
    "Corporate Radar", "AI Signal Center", "Overview",
    "Early Accumulation", "Full Market Scanner",
    "Stock Detail", "My Watchlist"
])
st.sidebar.divider()
scan_limit = st.sidebar.selectbox("Jumlah saham per scan", [40, 100, 200, 300], index=1)
exclude_bank = st.sidebar.checkbox("Filter sektor bank", True)
exclude_lq = st.sidebar.checkbox("Filter LQ45 / IDX30", True)

market = st.session_state.get("market")
signals = st.session_state.get("signals")


def get_candidates():
    if market is None or market.empty:
        return pd.DataFrame()
    frame = market.copy()
    if exclude_bank and "sector" in frame.columns:
        frame = frame[~frame["sector"].astype(str).str.contains("bank|financial", case=False, na=False)]
    if exclude_lq and "indexes" in frame.columns:
        frame = frame[~frame["indexes"].apply(
            lambda v: any(x in ["LQ45", "IDX30"] for x in v) if isinstance(v, list) else False
        )]
    return frame


def load_market():
    try:
        with st.spinner("Mengambil daftar instrumen..."):
            st.session_state["market"] = get_market()
        st.success(f"{len(st.session_state['market'])} instrumen diterima dari API.")
        st.rerun()
    except Exception as exc:
        st.error(f"Gagal memuat market: {exc}")


# =========================================================
# CORPORATE RADAR — PRIMARY WORKSPACE
# =========================================================
if page == "Corporate Radar":
    st.title("Corporate Action Intelligence")
    st.caption("BACKDOOR LISTING • RIGHT ISSUE / HMETD • CHANGE OF CONTROL")
    st.markdown("""
    <div class="signal-card"><b>Screening berbasis dokumen dan kalender korporasi</b>
    <p class="metric-sub">EARLY ALERT adalah indikasi kata kunci, bukan bukti transaksi atau konfirmasi backdoor listing.
    Selalu buka dokumen sumber dan keterbukaan informasi emiten.</p></div>
    """, unsafe_allow_html=True)

    lookback_days = st.selectbox(
        "Tampilkan laporan terbaru dalam",
        [30, 60, 90, 180],
        index=2,
        format_func=lambda days: f"{days} hari terakhir"
    )

    if st.button("SCAN CORPORATE ACTIONS", type="primary", use_container_width=True):
        try:
            with st.spinner("Mengambil laporan dan kalender aksi korporasi terbaru..."):
                get_reports.clear()
                get_calendar.clear()
                st.session_state["corp_reports"] = get_reports()
                st.session_state["corp_calendar"] = get_calendar()
            st.success("Permintaan data terbaru selesai.")
        except Exception as exc:
            st.error(f"Gagal mengambil feed: {exc}")

    reports = st.session_state.get("corp_reports", pd.DataFrame())
    calendar = st.session_state.get("corp_calendar", pd.DataFrame())
    alerts = build_report_alerts(reports, lookback_days)

    if reports is not None and not reports.empty:
        feed_as_of = str(reports["_feed_as_of"].iloc[0]) if "_feed_as_of" in reports.columns else ""
        stale_value = reports["_feed_stale_seconds"].iloc[0] if "_feed_stale_seconds" in reports.columns else None
        f1, f2, f3 = st.columns(3)
        f1.metric("Laporan diterima", len(reports))
        f2.metric("Laporan sesuai periode", len(alerts))
        f3.metric("Feed updated at", feed_as_of or "Tidak disediakan")
        try:
            stale_seconds = float(stale_value)
            if stale_seconds > 86400:
                st.warning(f"Feed penyedia data terindikasi stale sekitar {stale_seconds/3600:.1f} jam. Jangan anggap sebagai informasi terkini.")
        except (TypeError, ValueError):
            pass

    tab1, tab2, tab3 = st.tabs(["BACKDOOR LISTING RADAR", "RIGHT ISSUE RADAR", "ALL CORPORATE EVENTS"])

    with tab1:
        st.subheader("Backdoor Listing / Change of Control")
        st.caption("Kata kunci: akuisisi, perubahan pengendali, merger, inbreng, injeksi aset, transaksi material.")
        if alerts.empty:
            st.info(f"Belum ada laporan indikasi dalam {lookback_days} hari terakhir. Coba perluas periode atau periksa kembali setelah feed diperbarui.")
        else:
            bdl = alerts[alerts["Kategori"].str.contains("BDL", case=False, na=False)]
            st.metric("Laporan indikasi", len(bdl))
            if bdl.empty:
                st.info("Tidak ada kata kunci indikasi BDL pada feed yang diterima.")
            for item in bdl.to_dict("records"):
                st.markdown('<div class="signal-card">', unsafe_allow_html=True)
                st.markdown(f"**{item['Emiten']}** · {item['Tanggal']}")
                st.markdown(f"**{item['Judul']}**")
                st.warning("EARLY ALERT — " + item["Kata kunci"])
                if item["Ringkasan"]:
                    st.write(item["Ringkasan"])
                if item["URL"]:
                    st.markdown(f"[Buka sumber laporan]({item['URL']})")
                st.markdown("</div>", unsafe_allow_html=True)

    with tab2:
        st.subheader("Rights Issue / HMETD")
        rights_cal = pd.DataFrame()
        if not calendar.empty and "type" in calendar.columns:
            rights_cal = calendar[calendar["type"].astype(str).str.contains("right|hm_etd|hmetd", case=False, na=False)]
        rights_reports = alerts[alerts["Kategori"].str.contains("RIGHT ISSUE", case=False, na=False)] if not alerts.empty else pd.DataFrame()
        c1, c2 = st.columns(2)
        c1.metric("Event kalender", len(rights_cal))
        c2.metric("Laporan terdeteksi", len(rights_reports))
        if not rights_cal.empty:
            st.markdown("#### Jadwal rights issue dari kalender")
            fields = [c for c in ["symbol", "name", "type", "date", "cum_date", "record_date", "payment_date", "note"] if c in rights_cal.columns]
            st.dataframe(rights_cal[fields], use_container_width=True, hide_index=True)
        else:
            st.info("Tidak ada event rights issue pada kalender yang dikembalikan.")
        if not rights_reports.empty:
            st.markdown("#### Laporan yang menyebut HMETD / right issue")
            for item in rights_reports.to_dict("records"):
                st.markdown('<div class="signal-card">', unsafe_allow_html=True)
                st.markdown(f"**{item['Emiten']}** · {item['Tanggal']}")
                st.markdown(f"**{item['Judul']}**")
                st.caption("Perlu verifikasi dokumen · " + item["Kata kunci"])
                if item["Ringkasan"]:
                    st.write(item["Ringkasan"])
                if item["URL"]:
                    st.markdown(f"[Buka sumber laporan]({item['URL']})")
                st.markdown("</div>", unsafe_allow_html=True)

    with tab3:
        st.subheader("Upcoming Corporate Action Calendar")
        if calendar.empty:
            st.info("Kalender belum dimuat. Tekan SCAN CORPORATE ACTIONS.")
        else:
            st.metric("Jumlah event", len(calendar))
            st.dataframe(calendar, use_container_width=True, hide_index=True)
            st.download_button("DOWNLOAD CALENDAR CSV", calendar.to_csv(index=False).encode("utf-8"),
                               "nexus_corporate_calendar.csv", "text/csv")
        if not alerts.empty:
            st.markdown("#### Laporan korporasi terdeteksi")
            st.dataframe(alerts.drop(columns=["Ringkasan", "URL"], errors="ignore"),
                         use_container_width=True, hide_index=True)

    st.caption("Sumber data: API.co.id IDX calendar dan reports feed. Verifikasi keputusan melalui keterbukaan informasi resmi BEI dan emiten.")

# =========================================================
# AI SIGNAL CENTER — INTERACTIVE FILTERS
# =========================================================
elif page == "AI Signal Center":
    st.title("AI Signal Center")
    st.caption("Pilih kategori sinyal untuk melihat seluruh emiten hasil scan.")
    if market is None or market.empty:
        st.warning("Muat daftar saham terlebih dahulu di Full Market Scanner.")
    else:
        universe = get_candidates()
        st.metric("Kandidat setelah filter", len(universe))
        if st.button("RUN SCAN", type="primary", use_container_width=True):
            st.session_state["signals"] = run_scan(universe, scan_limit)
            st.rerun()

    signals = st.session_state.get("signals")
    if signals is not None and not signals.empty:
        categories = ["STRONG BUY", "BUY", "HOLD", "SELL", "STRONG SELL"]
        counts = signals["Sinyal"].value_counts()
        cols = st.columns(5)
        for col, category in zip(cols, categories):
            with col:
                st.metric(category, int(counts.get(category, 0)))
                if st.button("VIEW", key="filter_"+category, use_container_width=True):
                    st.session_state["signal_filter"] = category
        chosen = st.session_state.get("signal_filter", "STRONG BUY")
        st.markdown(f"### {chosen} — EMITEN TERDETEKSI")
        filtered = signals[signals["Sinyal"] == chosen].sort_values("Skor", ascending=False)
        if filtered.empty:
            st.info("Belum ada emiten pada kategori ini dari hasil scan terakhir.")
        else:
            fields = ["Kode", "Nama", "Harga", "Skor", "Sinyal", "Entry", "Stop Loss", "TP1", "TP2", "TP3", "Alasan"]
            st.dataframe(filtered[[c for c in fields if c in filtered.columns]],
                         use_container_width=True, hide_index=True)
        st.download_button("DOWNLOAD SIGNAL CSV", filtered.to_csv(index=False).encode("utf-8"),
                           "nexus_signal_filter.csv", "text/csv")
    else:
        st.info("Hasil emiten akan muncul setelah RUN SCAN selesai.")

# =========================================================
# OVERVIEW
# =========================================================
elif page == "Overview":
    st.title("Market Command Center")
    a, b = st.columns([3, 1])
    with a:
        st.caption("Hybrid market intelligence dashboard.")
    with b:
        if st.button("LOAD MARKET", use_container_width=True):
            load_market()
    total = len(market) if market is not None else 0
    buy = int(signals["Sinyal"].isin(["BUY", "STRONG BUY"]).sum()) if signals is not None and not signals.empty else 0
    sell = int(signals["Sinyal"].isin(["SELL", "STRONG SELL"]).sum()) if signals is not None and not signals.empty else 0
    c1, c2, c3 = st.columns(3)
    c1.metric("INSTRUMENTS", total or "--")
    c2.metric("BUY CANDIDATES", buy)
    c3.metric("SELL SIGNALS", sell)
    st.subheader("Latest Signal Leaderboard")
    if signals is not None and not signals.empty:
        st.dataframe(signals.sort_values("Skor", ascending=False).head(15),
                     use_container_width=True, hide_index=True)
    else:
        st.info("Belum ada hasil scan.")

# =========================================================
# EARLY ACCUMULATION
# =========================================================
elif page == "Early Accumulation":
    st.title("Early Accumulation Radar")
    if signals is None or signals.empty:
        st.info("Jalankan scan terlebih dahulu.")
    else:
        st.dataframe(signals.sort_values(["Akumulasi", "Volume Ratio"], ascending=False),
                     use_container_width=True, hide_index=True)
        st.caption("Akumulasi adalah proksi teknikal harga-volume, bukan data broker flow.")

# =========================================================
# FULL MARKET
# =========================================================
elif page == "Full Market Scanner":
    st.title("Full Market Scanner")
    if st.button("LOAD INSTRUMENTS", type="primary"):
        load_market()
    if market is not None and not market.empty:
        st.metric("Instrumen diterima dari API", len(market))
        st.dataframe(market, use_container_width=True, hide_index=True)
        st.download_button("DOWNLOAD MARKET CSV", market.to_csv(index=False).encode("utf-8"),
                           "nexus_market.csv", "text/csv")

# =========================================================
# STOCK DETAIL
# =========================================================
elif page == "Stock Detail":
    st.title("Stock Intelligence")
    ticker = st.text_input("Kode saham", placeholder="Contoh: HRUM").upper().strip()
    if st.button("ANALYZE STOCK", type="primary") and ticker:
        try:
            history = get_history(ticker)
            result = analyze(history)
            if result:
                st.metric("TECHNICAL SCORE", f"{result['Skor']}/100")
                st.subheader(result["Sinyal"])
                p1, p2, p3 = st.columns(3)
                p1.metric("ENTRY", result["Entry"])
                p2.metric("STOP LOSS", result["Stop Loss"])
                p3.metric("TP1", result["TP1"])
            if not history.empty:
                dcol = next((x for x in ["date", "datetime", "time"] if x in history.columns), None)
                if dcol:
                    history[dcol] = pd.to_datetime(history[dcol])
                    fig = go.Figure(go.Candlestick(x=history[dcol], open=history["open"],
                        high=history["high"], low=history["low"], close=history["close"], name=ticker))
                    fig.update_layout(template="plotly_dark", height=450,
                        xaxis_rangeslider_visible=False, paper_bgcolor="#080f1c", plot_bgcolor="#080f1c")
                    st.plotly_chart(fig, use_container_width=True)
        except Exception as exc:
            st.error(f"Analisis gagal: {exc}")

# =========================================================
# WATCHLIST
# =========================================================
elif page == "My Watchlist":
    st.title("My Watchlist")
    ticker = st.text_input("Tambah kode saham", placeholder="Contoh: HRUM").upper().strip()
    if st.button("ADD TO WATCHLIST") and ticker:
        watch = st.session_state.get("watchlist", [])
        if ticker not in watch:
            watch.append(ticker)
        st.session_state["watchlist"] = watch
    watch = st.session_state.get("watchlist", [])
    for item in watch:
        left, right = st.columns([4, 1])
        left.write(item)
        if right.button("REMOVE", key="remove_"+item):
            watch.remove(item)
            st.session_state["watchlist"] = watch
            st.rerun()
    if not watch:
        st.info("Watchlist masih kosong.")

st.divider()
st.caption("NEXUS BEI · Rule-based technical scoring. Corporate keyword alerts are screening signals, not proof of backdoor listing. Verify filings through official IDX disclosures.")
