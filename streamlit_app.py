
# streamlit_ubidots.py
#
# Streamlit dashboard (ONLY) to read ESP32 DHT11 data from Ubidots (v1.6 API)
# and display KPIs + time-series charts. No hardware code here.
#
# How to run:
#   pip install streamlit requests pandas python-dateutil
#   streamlit run streamlit_ubidots.py
#
# You need your Ubidots API Token. Works for Industrial or STEM.
import os
import time
import requests
import pandas as pd
from dateutil import tz
from datetime import datetime, timedelta
import streamlit as st

st.set_page_config(page_title="Ubidots DHT11 Dashboard", layout="wide")

# ---------------------------
# Sidebar: Settings
# ---------------------------
st.title("Ubidots DHT11 Dashboard")

with st.sidebar:
    st.header("Koneksi Ubidots")
    token = st.text_input("API Token", os.getenv("UBIDOTS_TOKEN", ""), type="password")
    base = st.selectbox("Base API", ["industrial.api.ubidots.com", "things.ubidots.com"], index=0)
    st.caption("Pilih sesuai jenis akun: Industrial vs STEM (things).")

    st.header("Perangkat & Variabel")
    device_label = st.text_input("Device label", os.getenv("UBIDOTS_DEVICE", "esp32-dht11"))
    temp_label = st.text_input("Temperature variable", os.getenv("UBIDOTS_TEMP", "temperature"))
    hum_label  = st.text_input("Humidity variable", os.getenv("UBIDOTS_HUM", "humidity"))

    st.header("Tampilan Data")
    range_choice = st.selectbox("Rentang data", ["2 jam terakhir", "6 jam", "12 jam", "24 jam", "3 hari", "7 hari", "Semua (by page size)"], index=3)
    page_size = st.number_input("Jumlah titik (per variabel)", min_value=50, max_value=5000, value=500, step=50)
    auto_refresh = st.checkbox("Auto refresh (10s)", value=False)

# ---------------------------
# Helpers
# ---------------------------
def _headers(tok):
    return {"X-Auth-Token": tok, "Content-Type": "application/json"}

@st.cache_data(show_spinner=False, ttl=30)
def fetch_values(base_host: str, token: str, device: str, var_label: str, page_size: int = 500) -> pd.DataFrame:
    """Fetch variable values from Ubidots and return a dataframe with a datetime index."""
    url = f"https://{base_host}/api/v1.6/devices/{device}/{var_label}/values"
    params = {"page_size": int(page_size)}
    r = requests.get(url, headers=_headers(token), params=params, timeout=15)
    r.raise_for_status()
    data = r.json()
    results = data.get("results", [])
    df = pd.DataFrame([{"timestamp": x.get("timestamp"), "value": x.get("value")} for x in results])
    if df.empty:
        return df
    df["datetime"] = pd.to_datetime(df["timestamp"], unit="ms", utc=True).dt.tz_convert(tz.tzlocal())
    df = df.sort_values("datetime").set_index("datetime")
    return df[["value"]]

def filter_range(df: pd.DataFrame, choice: str) -> pd.DataFrame:
    if df.empty or choice == "Semua (by page size)":
        return df
    now = pd.Timestamp.now(tz=tz.tzlocal())
    delta_map = {
        "2 jam terakhir": timedelta(hours=2),
        "6 jam": timedelta(hours=6),
        "12 jam": timedelta(hours=12),
        "24 jam": timedelta(hours=24),
        "3 hari": timedelta(days=3),
        "7 hari": timedelta(days=7),
    }
    td = delta_map.get(choice)
    if not td:
        return df
    start_time = now - td
    return df.loc[df.index >= start_time]

def kpi(label: str, value: float | None, unit: str):
    if value is None:
        st.metric(label, "—")
    else:
        try:
            st.metric(label, f"{float(value):.1f}{unit}")
        except Exception:
            st.metric(label, f"{value}{unit}")

# ---------------------------
# Main content
# ---------------------------
if not token:
    st.info("Masukkan **API Token** Ubidots di sidebar untuk mulai.")
    st.stop()

col1, col2 = st.columns(2)

try:
    df_t = fetch_values(base, token, device_label, temp_label, page_size)
    df_h = fetch_values(base, token, device_label, hum_label, page_size)
except requests.HTTPError as e:
    st.error(f"Gagal mengambil data dari Ubidots (HTTP): {e}")
    st.stop()
except requests.RequestException as e:
    st.error(f"Network error Ubidots: {e}")
    st.stop()

df_t = filter_range(df_t, range_choice)
df_h = filter_range(df_h, range_choice)

with col1:
    st.subheader("Temperature (°C)")
    if df_t.empty:
        st.write("Belum ada data temperature untuk rentang ini.")
    else:
        latest_t = df_t["value"].iloc[-1]
        kpi("Latest Temperature", latest_t, "°C")
        st.line_chart(df_t["value"], height=260)

with col2:
    st.subheader("Humidity (%)")
    if df_h.empty:
        st.write("Belum ada data humidity untuk rentang ini.")
    else:
        latest_h = df_h["value"].iloc[-1]
        kpi("Latest Humidity", latest_h, "%")
        st.line_chart(df_h["value"], height=260)

# Merge and show a tidy table if both available
if not df_t.empty or not df_h.empty:
    st.subheader("Data (Tabel)")
    df_join = pd.DataFrame(index=df_t.index.union(df_h.index))
    if not df_t.empty: df_join["temperature"] = df_t["value"]
    if not df_h.empty: df_join["humidity"] = df_h["value"]
    st.dataframe(df_join.tail(500))

st.caption("Sumber data: Ubidots v1.6 API. Pastikan label device & variable sesuai dengan yang dikirim dari ESP32.")

if auto_refresh:
    time.sleep(10)
    st.experimental_rerun()


