import streamlit as st
import yfinance as yf
import pandas as pd
import pandas_ta as ta
import numpy as np
import json
import os
from datetime import datetime, timedelta
import plotly.graph_objects as go

# -----------------------------------------------------------------------------
# 1. SAYFA AYARLARI & TASARIM
# -----------------------------------------------------------------------------
st.set_page_config(page_title="BIST Portföy Yöneticisi", layout="wide", page_icon="📈")

# Özel CSS (Dark Mode & Neon Yeşil)
st.markdown("""
    <style>
    .stApp {
        background-color: #0e1117;
        color: #ffffff;
    }
    .stButton>button {
        background-color: #00ff41;
        color: #000000;
        font-weight: bold;
        border: none;
        padding: 10px 24px;
        border-radius: 5px;
        width: 100%;
    }
    .stButton>button:hover {
        background-color: #00cc33;
        color: #fff;
    }
    h1, h2, h3, .stMarkdown {
        color: #ffffff;
    }
    .stMetric {
        background-color: #1f2937;
        padding: 15px;
        border-radius: 10px;
        border: 1px solid #333;
    }
    div[data-testid="stMetricValue"] {
        color: #00ff41;
    }
    div[data-testid="stMetricLabel"] {
        color: #aaaaaa;
    }
    .css-1aumxhk {
        color: #00ff41;
    }
    /* Tablo Renkleri */
    div[data-testid="stDataFrame"] {
        color: #fff;
    }
    </style>
    """, unsafe_allow_html=True)

# -----------------------------------------------------------------------------
# 2. YARDIMCI FONKSİYONLAR (HATA AYIKLAMALI)
# -----------------------------------------------------------------------------

def get_bist_tickers():
    # BIST 30 + Hacimli Hisseler
    return [
        "THYAO.IS", "ASELS.IS", "GARAN.IS", "AKBNK.IS", "EREGL.IS", "TUPRS.IS", 
        "SASA.IS", "KCHOL.IS", "SAHOL.IS", "BIMAS.IS", "MGROS.IS", "FROTO.IS", 
        "TOASO.IS", "TCELL.IS", "TTKOM.IS", "HEKTS.IS", "ALARK.IS", "DOHOL.IS",
        "ISCTR.IS", "YKBNK.IS", "HALKB.IS", "VAKBN.IS", "KOZAL.IS", "GLYHO.IS",
        "ENKAI.IS", "AKSA.IS", "PETKM.IS", "TTRAK.IS", "MAVI.IS", "AEFES.IS",
        "SOKM.IS", "CCOLA.IS", "ANSGR.IS", "PGSUS.IS", "ULKER.IS"
    ]

def fetch_stock_data(ticker):
    """Veriyi çeker ve sütun isimlerini düzeltir."""
    try:
        df = yf.download(ticker, period="1y", progress=False)
        if df.empty:
            return None
        
        # yfinance MultiIndex sorunu düzeltme
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        
        # Gerekli sütunlar yoksa çık
        if 'Close' not in df.columns or 'Volume' not in df.columns:
            return None
            
        return df
    except Exception:
        return None

def calculate_indicators(df):
    """Teknik indikatörleri hesaplar."""
    df = df.copy()
    close_col = 'Close'
    
    # RSI
    df['RSI'] = ta.rsi(df[close_col], length=14)
    
    # MACD (Güvenli Sütun İsimlendirme)
    try:
        macd_df = ta.macd(df[close_col], fast=12, slow=26, signal=9)
        # Sütun isimlerini temizle
        macd_df.columns = [c.replace('MACD_', '').replace('macd_', '') for c in macd_df.columns]
        
        # MACD ve Signal sütunlarını bul
        macd_col = [c for c in macd_df.columns if 'macd' in c.lower() and 'signal' not in c.lower() and 'hist' not in c.lower()]
        signal_col = [c for c in macd_df.columns if 'signal' in c.lower() or 'macds' in c.lower()]
        
        if macd_col and signal_col:
            df['MACD'] = macd_df[macd_col[0]]
            df['MACD_SIGNAL'] = macd_df[signal_col[0]]
        else:
            df['MACD'] = 0
            df['MACD_SIGNAL'] = 0
    except:
        df['MACD'] = 0
        df['MACD_SIGNAL'] = 0
    
    # SMA 50
    df['SMA50'] = ta.sma(df[close_col], length=50)
    
    return df

def get_fundamentals(ticker):
    """Temel verileri çeker."""
    try:
        stock = yf.Ticker(ticker)
        info = stock.info
        pe = info.get('trailingPE', 999)
        pb = info.get('priceToBook', 999)
        sector = info.get('sector', 'Genel')
        return pe, pb, sector
    except:
        return 999, 999, 'Genel'

def analyze_market():
    """Piyasayı tarar ve en iyi 5 hisseyi seçer."""
    tickers = get_bist_tickers()
    candidates = []
    
    progress_bar = st.progress(0)
    status_text = st.empty()
    
    for i, ticker in enumerate(tickers):
        status_text.text(f"Taranıyor: {ticker} ({i+1}/{len(tickers)})")
        
        df = fetch_stock_data(ticker)
        if df is None or len(df) < 60:
            continue
            
        df = calculate_indicators(df)
        last = df.iloc[-1]
        prev = df.iloc[-2]
        
        # Veri temizliği (NaN kontrolü)
        if pd.isna(last['RSI']) or pd.isna(last['SMA50']) or pd.isna(last['MACD']):
            continue
            
        # Teknik Filtreler
        rsi_ok = last['RSI'] > 50
        sma_ok = last['Close'] > last['SMA50']
        macd_ok = last['MACD'] > last['MACD_SIGNAL']
        
        # Temel Filtreler (Makul Değerler)
        pe, pb, sector = get_fundamentals(ticker)
        fundamental_ok = (pe < 25) and (pb < 6) and (pe > 0)
        
        if rsi_ok and sma_ok and macd_ok and fundamental_ok:
            # Momentum (Son 1 ay)
            momentum = (last['Close'] / df.iloc[-30]['Close']) - 1 if len(df) >= 30 else 0
            
            candidates.append({
                'Hisse': ticker,
                'Fiyat': float(last['Close']),
                'RSI': float(last['RSI']),
                'F/K': float(pe) if pe else 999,
                'PD/DD': float(pb) if pb else 999,
                'Momentum': float(momentum),
                'Sektör': sector
            })
        
        progress_bar.progress((i + 1) / len(tickers))
    
    status_text.text("Analiz Tamamlandı!")
    
    if not candidates:
        return pd.DataFrame()
    
    df_candidates = pd.DataFrame(candidates)
    # En yüksek momentumlu 5 hisse
    top5 = df_candidates.sort_values(by='Momentum', ascending=False).head(5)
    return top5

# -----------------------------------------------------------------------------
# 3. PORTFÖY YÖNETİMİ (KİLİT SİSTEMİ)
# -----------------------------------------------------------------------------
PORTFOLIO_FILE = 'portfoy_kilit.json'

def load_portfolio():
    if os.path.exists(PORTFOLIO_FILE):
        try:
            with open(PORTFOLIO_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except:
            return None
    return None

def save_portfolio(data):
    with open(PORTFOLIO_FILE, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=4)

def delete_portfolio():
    if os.path.exists(PORTFOLIO_FILE):
        os.remove(PORTFOLIO_FILE)

# -----------------------------------------------------------------------------
# 4. ANA UYGULAMA
# -----------------------------------------------------------------------------
def main():
    st.title("🚀 BIST Portföy Yöneticisi v2.0")
    st.markdown("### 🇹🇷 Yerli ve Milli Algoritma | 30 Gün Kilitli Strateji")
    st.info("⚠️ **Yatırım Tavsiyesi Değildir.** Bu uygulama sadece teknik bir projedir.")
    
    st.divider()
    
    # Kenar Çubuğu
    st.sidebar.header("⚙️ Panel")
    current_date = datetime.now()
    portfolio = load_portfolio()
    
    days_left = 0
    is_locked = False
    
    if portfolio:
        try:
            start_date = datetime.strptime(portfolio['start_date'], '%Y-%m-%d')
            end_date = start_date + timedelta(days=30)
            days_left = (end_date - current_date).days
            
            if days_left > 0:
                is_locked = True
                st.sidebar.error(f"🔒 Portföy Kilitli\n{days_left} gün kaldı.")
            else:
                st.sidebar.success("✅ Süre Doldu\nYeni seçim yapabilirsin.")
                if st.sidebar.button("Portföyü Sıfırla"):
                    delete_portfolio()
                    st.rerun()
        except:
            st.sidebar.error("Veri hatası. Lütfen sıfırlayın.")
            if st.sidebar.button("Veriyi Temizle"):
                delete_portfolio()
                st.rerun()
    else:
        st.sidebar.info("📭 Aktif Portföy Yok")
    
    # Üst Metrikler
    c1, c2, c3 = st.columns(3)
    c1.metric("Durum", "KİLİTLİ 🔒" if is_locked else "AÇIK ✅")
    c2.metric("Bugün", current_date.strftime("%d.%m.%Y"))
    if portfolio and 'start_date' in portfolio:
        c3.metric("Kilit Bitiş", (datetime.strptime(portfolio['start_date'], '%Y-%m-%d') + timedelta(days=30)).strftime("%d.%m.%Y"))
    else:
        c3.metric("Kilit Bitiş", "-")
    
    st.divider()
    
    # ---------------------------------------------------------------------
    # SENARYO 1: PORTFÖY OLUŞTURMA
    # ---------------------------------------------------------------------
    if not is_locked:
        st.subheader("📊 Yeni Portföy Oluştur")
        st.write("Aşağıdaki butona bastığında son 1 yılın verileri taranacak, F/K, RSI ve MACD filtrelerinden geçen **En İyi 5 Hisse** seçilecek.")
        
        if st.button("🔍 PİYASAYI TARAY VE PORTFÖYÜ KİLİTLE"):
            with st.spinner('⏳ Lütfen bekleyin, veri çekiliyor... (1-2 dakika sürebilir)'):
                top5 = analyze_market()
                
                if not top5.empty:
                    portfolio_data = {
                        'start_date': current_date.strftime('%Y-%m-%d'),
                        'stocks': top5.to_dict(orient='records')
                    }
                    save_portfolio(portfolio_data)
                    st.success("🎉 Tebrikler! Portföy oluşturuldu ve 30 gün boyunca kilitlendi.")
                    st.balloons()
                    st.rerun()
                else:
                    st.warning("⚠️ Şu an filtrelerinize uygun hiç hisse bulunamadı. Piyasa çok düşük veya çok yüksek olabilir. Birkaç gün sonra tekrar deneyin.")
    
    # ---------------------------------------------------------------------
    # SENARYO 2: PORTFÖY GÖSTERİMİ (KİLİTLİ)
    # ---------------------------------------------------------------------
    else:
        st.subheader("🔒 Aktif Portföyünüz (Değiştirilemez)")
        st.write(f"Bu portföy **{portfolio['start_date']}** tarihinde oluşturuldu. **{days_left}** gün daha takip edilecek.")
        
        stocks = portfolio['stocks']
        display_data = []
        total_invested = 0
        current_value = 0
        
        # Her hisse için güncel fiyatı çek
        for stock in stocks:
            ticker = stock['Hisse']
            entry_price = float(stock['Fiyat'])
            
            try:
                # Güncel veriyi çek
                df_now = fetch_stock_data(ticker)
                if df_now is not None and not df_now.empty:
                    current_price = float(df_now['Close'].iloc[-1])
                else:
                    current_price = entry_price
                
                profit_pct = ((current_price - entry_price) / entry_price) * 100
                
                display_data.append({
                    'Hisse': ticker,
                    'Alış Fiyatı': f"{entry_price:.2f} ₺",
                    'Güncel Fiyat': f"{current_price:.2f} ₺",
                    'Kar/Zarar %': f"%{profit_pct:.2f}",
                    'RSI (Alış)': f"{stock['RSI']:.1f}",
                    'F/K': f"{stock['F/K']:.1f}"
                })
                
                # Simülasyon (Her hisseye eşit 1000 TL)
                total_invested += 1000
                current_value += 1000 * (1 + profit_pct/100)
                
            except:
                display_data.append({
                    'Hisse': ticker,
                    'Alış Fiyatı': f"{entry_price:.2f} ₺",
                    'Güncel Fiyat': "Veri Yok",
                    'Kar/Zarar %': "-",
                    'RSI (Alış)': "-",
                    'F/K': "-"
                })
        
        # Tabloyu Göster
        df_display = pd.DataFrame(display_data)
        st.dataframe(df_display, use_container_width=True, hide_index=True)
        
        # Genel Durum
        total_profit = current_value - total_invested
        p1, p2 = st.columns(2)
        p1.metric("Toplam Yatırım (Simülasyon)", f"{total_invested:.2f} ₺")
        p2.metric("Güncel Değer", f"{current_value:.2f} ₺", delta=f"{total_profit:.2f} ₺")
        
        st.success("📈 Portföyünüz güncel fiyatlarla takip ediliyor. Kilidin açılmasına gerek yok, her gün fiyatlar otomatik güncellenir.")

if __name__ == "__main__":
    main()
