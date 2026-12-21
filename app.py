
import os
import time
import requests
import pandas as pd
import streamlit as st
import plotly.graph_objects as go
from datetime import date, timedelta

# =========================
# CONFIGURATION
# =========================
st.set_page_config(
    page_title="BEI Early Signal Scanner",
    page_icon="📈",
    layout="wide"
)

BASE = "https://use.api.co.id/idx/v2"
API_KEY = st.secrets.get(
    "API_CO_ID_KEY",
    os.getenv("API_CO_ID_KEY", "")
)

st.title("📈 BEI EARLY SIGNAL SCANNER")
st.caption("Full Market • Early Accumulation • Pre-Breakout • Corporate Action Radar")

if not API_KEY:
    st.error("API Key belum ditemukan. Periksa Streamlit Secrets.")
    st.stop()

HEADERS = {"x-api-co-id": API_KEY}

# =========================
# API HELPERS
# =========================
def request_api(path, params=None):
    response = requests.get(
        BASE + path,
        headers=HEADERS,
        params=params,
        timeout=30
    )
    response.raise_for_status()
    result = response.json()

    if result.get("is_success") is False:
        raise RuntimeError(result.get("message", "API gagal"))

    return result


def response_data(result):
    data = result.get("data", {})
    if isinstance(data, dict):
        return data.get("data", [])
    return data


def get_all_instruments():
    all_rows = []
    cursor = None

    for _ in range(100):
        params = {"index": "IHSG", "limit": 100}
        if cursor:
            params["cursor"] = cursor

        result = request_api("/instruments", params)
        rows = response_data(result)

        if isinstance(rows, list):
            all_rows.extend(rows)

        meta = result.get("data", {}).get("meta", {})
        cursor = meta.get("cursor")

        if not cursor:
            break

    df = pd.DataFrame(all_rows)

    if not df.empty and "symbol" in df.columns:
        df = df.drop_duplicates("symbol")

    return df


def get_daily(symbol):
    end = date.today()
    start = end - timedelta(days=180)

    result = request_api(
        f"/chart/daily/{symbol}",
        {
            "timeframe": "1d",
            "from": start.isoformat(),
            "to": end.isoformat(),
            "order": "asc"
        }
    )

    df = pd.DataFrame(response_data(result))

    if df.empty:
        return df

    for col in ["open", "high", "low", "close", "volume"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    return df


def get_news(symbol):
    result = request_api(
        f"/news/{symbol}",
        {"limit": 30}
    )
    return pd.DataFrame(response_data(result))


# =========================
# TECHNICAL ANALYSIS
# =========================
def analyze_stock(df):
    required = ["close", "high", "low", "volume"]

    if df.empty or not all(c in df.columns for c in required):
        return None

    df = df.dropna(subset=required).copy()

    if len(df) < 25:
        return None

    close = df["close"]
    high = df["high"]
    low = df["low"]
    volume = df["volume"]

    last = close.iloc[-1]
    prev = close.iloc[-2]
    median_volume = volume.tail(20).median()

    volume_ratio = (
        volume.iloc[-1] / median_volume
        if median_volume > 0 else 0
    )

    return5 = (
        (last / close.iloc[-6] - 1) * 100
        if close.iloc[-6] else 0
    )

    ma20 = close.tail(20).mean()
    ma50 = close.tail(50).mean() if len(df) >= 50 else None

    up_volume = volume[close.diff() > 0].tail(20).sum()
    down_volume = volume[close.diff() < 0].tail(20).sum()

    volume_balance = (
        up_volume / (up_volume + down_volume) * 100
        if up_volume + down_volume > 0 else 50
    )

    range20 = (
        (high.tail(20).max() - low.tail(20).min())
        / last * 100
        if last else 0
    )

    score_acc = 0
    score_momentum = 0
    signals = []

    if volume_ratio >= 1.5:
        score_acc += 25
        signals.append("Volume meningkat")

    if volume_balance >= 55:
        score_acc += 20
        signals.append("Dominasi volume naik")

    if last >= ma20:
        score_acc += 15
        signals.append("Di atas MA20")

    if range20 <= 15:
        score_acc += 15
        signals.append("Konsolidasi relatif rapat")

    if return5 > 0:
        score_momentum += 20

    if last > prev:
        score_momentum += 15

    if ma50 and last > ma50:
        score_momentum += 20

    if volume_ratio >= 1.5 and return5 > 3:
        score_momentum += 25
        signals.append("Momentum kuat")

    if last > high.iloc[-21:-1].max():
        score_momentum += 20
        signals.append("Breakout 20 hari")

    score_acc = min(score_acc, 100)
    score_momentum = min(score_momentum, 100)

    if score_acc >= 60:
        category = "EARLY ACCUMULATION"
    elif score_momentum >= 65:
        category = "PRE-BREAKOUT / MOMENTUM"
    else:
        category = "MONITOR"

    return {
        "Harga": last,
        "Volume Ratio": round(volume_ratio, 2),
        "Volume Naik (%)": round(volume_balance, 1),
        "Return 5D (%)": round(return5, 2),
        "MA20": round(ma20, 2),
        "Skor Akumulasi": score_acc,
        "Skor Momentum": score_momentum,
        "Kategori": category,
        "Sinyal": ", ".join(signals)
    }


# =========================
# MARKET UNIVERSE
# =========================
@st.cache_data(ttl=3600)
def cached_instruments():
    return get_all_instruments()


@st.cache_data(ttl=1800)
def cached_daily(symbol):
    return get_daily(symbol)


# =========================
# SIDEBAR
# =========================
st.sidebar.header("Pengaturan Scanner")

scan_limit = st.sidebar.number_input(
    "Jumlah saham dianalisis",
    min_value=10,
    max_value=1000,
    value=40,
    step=10
)

exclude_bank = st.sidebar.checkbox(
    "Prioritaskan non-bank", value=True
)

exclude_lq = st.sidebar.checkbox(
    "Keluarkan LQ45 dan IDX30", value=True
)

st.sidebar.caption(
    "Daftar saham tetap mencakup seluruh instrumen yang dikembalikan API. "
    "Jumlah analisis harga dapat dibatasi untuk menghemat kuota."
)

# =========================
# TABS
# =========================
tab1, tab2, tab3, tab4 = st.tabs([
    "🌐 Full Market",
    "🔎 Early Signal",
    "📰 Corporate Radar",
    "📊 Detail Saham"
])


# =========================
# TAB 1: FULL MARKET
# =========================
with tab1:
    st.subheader("Seluruh saham BEI")

    if st.button("Muat Seluruh Daftar Saham"):
        try:
            with st.spinner("Mengambil daftar instrumen pasar..."):
                market = cached_instruments()
                st.session_state["market"] = market

            st.success(
                f"{len(market)} instrumen berhasil dimuat dari API."
            )

        except Exception as e:
            st.error(f"Gagal mengambil daftar saham: {e}")

    market = st.session_state.get("market")

    if market is not None and not market.empty:
        st.metric("Total instrumen ditemukan", len(market))

        if "market_cap" in market.columns:
            market["market_cap"] = pd.to_numeric(
                market["market_cap"], errors="coerce"
            )

        st.dataframe(
            market,
            use_container_width=True,
            hide_index=True
        )

        st.download_button(
            "Unduh daftar saham CSV",
            market.to_csv(index=False).encode("utf-8"),
            "daftar_saham_bei.csv",
            "text/csv"
        )


# =========================
# TAB 2: EARLY SIGNAL
# =========================
with tab2:
    st.subheader("Pemindai Early Accumulation")

    market = st.session_state.get("market")

    if market is None or market.empty:
        st.info("Muat seluruh daftar saham terlebih dahulu di tab Full Market.")
    else:
        candidates = market.copy()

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
                        i in ["LQ45", "IDX30"]
                        for i in x
                    ) if isinstance(x, list) else False
                )
            ]

        st.write(
            f"Kandidat setelah filter: {len(candidates)} saham"
        )

        st.caption(
            "Scan harga memakai satu permintaan riwayat harian per saham. "
            "Mulai dengan jumlah kecil untuk menjaga kuota API."
        )

        if st.button("🚀 MULAI SCAN", type="primary"):
            candidates = candidates.head(int(scan_limit))
            results = []

            progress = st.progress(0)
            status = st.empty()

            for i, row in enumerate(
                candidates.to_dict("records")
            ):
                symbol = str(row.get("symbol", "")).strip()

                status.write(
                    f"Menganalisis {symbol} ({i+1}/{len(candidates)})"
                )

                try:
                    history = cached_daily(symbol)
                    metrics = analyze_stock(history)

                    if metrics:
                        results.append({
                            "Kode": symbol,
                            "Nama": row.get("name", ""),
                            "Sektor": row.get("sector", ""),
                            "Market Cap": row.get("market_cap", ""),
                            **metrics
                        })

                except Exception:
                    pass

                progress.progress((i + 1) / len(candidates))

            progress.empty()
            status.empty()

            output = pd.DataFrame(results)
            st.session_state["scan_results"] = output

        output = st.session_state.get("scan_results")

        if output is not None and not output.empty:
            output = output.sort_values(
                ["Skor Akumulasi", "Skor Momentum"],
                ascending=False
            )

            st.success(
                f"{len(output)} saham berhasil dianalisis."
            )

            st.dataframe(
                output,
                use_container_width=True,
                hide_index=True
            )

            st.download_button(
                "Unduh hasil scan CSV",
                output.to_csv(index=False).encode("utf-8"),
                "hasil_early_signal.csv",
                "text/csv"
            )

            st.subheader("Ranking Early Signal")
            st.bar_chart(
                output.head(15).set_index("Kode")[
                    ["Skor Akumulasi", "Skor Momentum"]
                ]
            )


# =========================
# TAB 3: CORPORATE RADAR
# =========================
with tab3:
    st.subheader("Radar Berita dan Aksi Korporasi")

    symbol_news = st.text_input(
        "Masukkan kode saham",
        placeholder="Contoh: HRUM"
    ).upper().strip()

    if st.button("Cari Berita dan Laporan"):
        if symbol_news:
            try:
                news = get_news(symbol_news)

                if news.empty:
                    st.info("Belum ada berita yang dikembalikan API.")
                else:
                    keywords = [
                        "akuisisi", "pengendali", "pengambilalihan",
                        "merger", "right issue", "private placement",
                        "perubahan pengendali", "divestasi",
                        "investasi", "RUPS", "modal"
                    ]

                    for item in news.to_dict("records"):
                        title = str(item.get("title", ""))
                        matched = [
                            k for k in keywords
                            if k in title.lower()
                        ]

                        st.markdown(f"**{title}**")

                        if matched:
                            st.warning(
                                "Kata kunci terdeteksi: " +
                                ", ".join(matched)
                            )

                        st.caption(
                            str(item.get("published_at", ""))
                        )

                        if item.get("summary"):
                            st.write(item["summary"])

                        if item.get("url"):
                            st.markdown(
                                f"[Buka sumber]({item['url']})"
                            )

                        st.divider()

            except Exception as e:
                st.error(f"Gagal mengambil berita: {e}")
        else:
            st.warning("Masukkan kode saham.")


# =========================
# TAB 4: DETAIL
# =========================
with tab4:
    st.subheader("Grafik Detail Saham")

    detail_symbol = st.text_input(
        "Kode saham untuk detail",
        placeholder="Contoh: HRUM",
        key="detail_symbol"
    ).upper().strip()

    if st.button("Tampilkan Detail"):
        if detail_symbol:
            try:
                history = get_daily(detail_symbol)

                if history.empty:
                    st.warning("Data harga tidak tersedia.")
                else:
                    history["date"] = pd.to_datetime(
                        history["date"]
                    )

                    fig = go.Figure()

                    fig.add_trace(go.Candlestick(
                        x=history["date"],
                        open=history["open"],
                        high=history["high"],
                        low=history["low"],
                        close=history["close"],
                        name=detail_symbol
                    ))

                    fig.update_layout(
                        title=f"Grafik Harian {detail_symbol}",
                        xaxis_rangeslider_visible=False,
                        height=500
                    )

                    st.plotly_chart(
                        fig, use_container_width=True
                    )

                    st.subheader("Volume")
                    st.bar_chart(
                        history.set_index("date")["volume"]
                    )

                    st.dataframe(
                        history.tail(30),
                        use_container_width=True
                    )

            except Exception as e:
                st.error(f"Gagal menampilkan detail: {e}")


# =========================
# FOOTER
# =========================
st.divider()

st.caption(
    "BEI Early Signal Scanner | Analisis teknikal eksperimental. "
    "Skor bukan bukti transaksi bandar, rekomendasi beli, "
    "atau konfirmasi backdoor listing. Verifikasi aksi korporasi "
    "dan perubahan pengendali melalui keterbukaan informasi resmi BEI."
)
