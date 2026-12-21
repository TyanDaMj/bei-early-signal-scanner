
import os
import requests
import pandas as pd
import streamlit as st
import plotly.graph_objects as go
from datetime import date, timedelta

st.set_page_config(
    page_title="BEI Early Signal Scanner",
    page_icon="📈",
    layout="wide"
)

BASE_URL = "https://use.api.co.id/idx/v2"

st.title("📈 BEI Early Signal Scanner")
st.caption("Early Accumulation • Backdoor Listing Radar")

api_key = os.getenv("API_CO_ID_KEY")

if not api_key:
    st.error("API Key belum terbaca. Pastikan Secret API_CO_ID_KEY sudah dipasang di aplikasi.")
    st.stop()

HEADERS = {"x-api-co-id": api_key}

@st.cache_data(ttl=300)
def api_get(path, params=None):
    response = requests.get(
        f"{BASE_URL}{path}",
        headers=HEADERS,
        params=params,
        timeout=25
    )
    response.raise_for_status()
    result = response.json()

    if result.get("is_success") is False:
        raise ValueError(result.get("message", "API request gagal"))

    return result

def unwrap(result):
    data = result.get("data", {})
    if isinstance(data, dict) and "data" in data:
        return data["data"]
    return data

def get_instruments():
    result = api_get("/instruments", {"index": "IHSG", "limit": 100})
    rows = unwrap(result)
    return pd.DataFrame(rows if isinstance(rows, list) else [])

def get_daily(symbol):
    end = date.today()
    start = end - timedelta(days=180)
    result = api_get(
        f"/chart/daily/{symbol}",
        {"timeframe": "1d", "from": start.isoformat(),
         "to": end.isoformat(), "order": "asc"}
    )
    rows = unwrap(result)
    df = pd.DataFrame(rows if isinstance(rows, list) else [])
    if df.empty:
        return df

    df.columns = [str(c).lower() for c in df.columns]
    for col in ["open", "high", "low", "close", "volume"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    return df

def score_stock(df):
    if df.empty or "close" not in df or "volume" not in df:
        return None

    df = df.dropna(subset=["close", "volume"]).copy()
    if len(df) < 25:
        return None

    close = df["close"]
    volume = df["volume"]

    last = close.iloc[-1]
    ma20 = close.tail(20).mean()
    vol20 = volume.tail(20).median()
    vol_ratio = volume.iloc[-1] / vol20 if vol20 and vol20 > 0 else 0
    return5 = (last / close.iloc[-6] - 1) * 100 if close.iloc[-6] else 0

    score = 0
    signals = []

    if vol_ratio >= 1.5:
        score += 25
        signals.append("Volume meningkat")
    if last > ma20:
        score += 20
        signals.append("Harga di atas MA20")
    if return5 > 0:
        score += 15
        signals.append("Return 5 hari positif")
    if len(df) >= 50 and last > close.tail(50).mean():
        score += 20
        signals.append("Harga di atas MA50")
    if return5 > 3 and vol_ratio >= 1.5:
        score += 20
        signals.append("Momentum dan volume kuat")

    return {
        "Harga": last,
        "Volume / Median 20D": round(vol_ratio, 2),
        "Return 5D (%)": round(return5, 2),
        "Skor": score,
        "Sinyal": ", ".join(signals) if signals else "Belum ada sinyal kuat"
    }

@st.cache_data(ttl=600)
def get_news(symbol):
    result = api_get(f"/news/{symbol}", {"limit": 30})
    rows = unwrap(result)
    return pd.DataFrame(rows if isinstance(rows, list) else [])

tab1, tab2, tab3 = st.tabs(
    ["🔎 Scanner", "📰 Backdoor Radar", "📊 Detail Saham"]
)

with tab1:
    st.subheader("Pemindaian saham BEI")
    st.caption("Pemindaian awal menggunakan anggota IHSG yang dikembalikan API. Periksa cakupan hasil sebelum menganggapnya seluruh saham BEI.")

    if st.button("Mulai Scan", type="primary"):
        try:
            with st.spinner("Mengambil daftar saham..."):
                instruments = get_instruments()

            if instruments.empty or "symbol" not in instruments.columns:
                st.warning("Daftar instrumen kosong atau format respons berubah.")
            else:
                # Hindari saham indeks besar sebagai fokus awal.
                if "indexes" in instruments.columns:
                    instruments["indexes"] = instruments["indexes"].apply(
                        lambda x: x if isinstance(x, list) else []
                    )
                    instruments = instruments[
                        ~instruments["indexes"].apply(
                            lambda x: any(i in ["LQ45", "IDX30"] for i in x)
                        )
                    ]

                instruments = instruments.head(40)
                results = []

                progress = st.progress(0)
                status = st.empty()

                for i, row in enumerate(instruments.to_dict("records")):
                    symbol = str(row.get("symbol", "")).strip()
                    if not symbol:
                        continue
                    status.write(f"Menganalisis {symbol}...")
                    try:
                        history = get_daily(symbol)
                        metrics = score_stock(history)
                        if metrics:
                            results.append({
                                "Kode": symbol,
                                "Nama": row.get("name", ""),
                                **metrics
                            })
                    except Exception:
                        pass
                    progress.progress((i + 1) / len(instruments))

                progress.empty()
                status.empty()

                if results:
                    output = pd.DataFrame(results).sort_values(
                        "Skor", ascending=False
                    )
                    st.success(f"Scan selesai: {len(output)} saham berhasil dianalisis.")
                    st.dataframe(output, use_container_width=True, hide_index=True)
                    st.download_button(
                        "Unduh hasil CSV",
                        output.to_csv(index=False).encode("utf-8"),
                        "bei_scanner.csv",
                        "text/csv"
                    )
                else:
                    st.warning("Belum ada data harga yang berhasil dianalisis.")
        except Exception as e:
            st.error(f"Gagal mengambil data: {e}")

with tab2:
    st.subheader("Radar berita dan keterbukaan informasi")
    news_symbol = st.text_input("Kode saham", value="").upper().strip()
    if st.button("Cari Berita"):
        if news_symbol:
            try:
                news = get_news(news_symbol)
                if news.empty:
                    st.info("Belum ada berita pada respons API.")
                else:
                    for item in news.to_dict("records"):
                        st.markdown(f"**{item.get('title', 'Tanpa judul')}**")
                        st.caption(
                            f"{item.get('published_at', '')} • "
                            f"{item.get('category', '')}"
                        )
                        if item.get("summary"):
                            st.write(item["summary"])
                        if item.get("url"):
                            st.markdown(f"[Buka sumber]({item['url']})")
                        st.divider()
            except Exception as e:
                st.error(f"Gagal mengambil berita: {e}")
        else:
            st.warning("Masukkan kode saham terlebih dahulu.")

with tab3:
    st.subheader("Grafik dan riwayat saham")
    symbol = st.text_input("Kode saham untuk grafik", value="").upper().strip()
    if st.button("Tampilkan Grafik"):
        if symbol:
            try:
                history = get_daily(symbol)
                if history.empty:
                    st.warning("Riwayat harga tidak tersedia.")
                else:
                    date_col = next(
                        (c for c in history.columns if c in ["date", "datetime", "time"]),
                        None
                    )
                    if date_col:
                        history[date_col] = pd.to_datetime(history[date_col])
                        fig = go.Figure()
                        fig.add_trace(go.Candlestick(
                            x=history[date_col],
                            open=history["open"],
                            high=history["high"],
                            low=history["low"],
                            close=history["close"],
                            name=symbol
                        ))
                        fig.update_layout(
                            title=f"Grafik Harian {symbol}",
                            xaxis_rangeslider_visible=False,
                            height=500
                        )
                        st.plotly_chart(fig, use_container_width=True)

                    if "volume" in history.columns:
                        st.bar_chart(history.set_index(date_col)["volume"])
                    st.dataframe(history.tail(30), use_container_width=True)
            except Exception as e:
                st.error(f"Gagal mengambil grafik: {e}")
        else:
            st.warning("Masukkan kode saham.")

st.divider()
st.caption(
    "Skor adalah indikator teknikal eksperimental, bukan bukti akumulasi bandar. "
    "Radar berita bukan konfirmasi backdoor listing. Verifikasi setiap aksi korporasi "
    "melalui keterbukaan informasi resmi BEI."
)
