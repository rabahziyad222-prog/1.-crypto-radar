import streamlit as st
import ccxt
import pandas as pd
import smtplib
from email.mime.text import MIMEText
from google import genai
import threading
import time

st.set_page_config(page_title="رادار وتحليل الكريبتو", page_icon="📈", layout="centered")

GEMINI_KEY = st.secrets.get("GEMINI_API_KEY", "")
EMAIL_SENDER = st.secrets.get("EMAIL_SENDER", "")
EMAIL_PASSWORD = st.secrets.get("EMAIL_PASSWORD", "")

@st.cache_resource
def get_exchange():
    ex = ccxt.okx({'enableRateLimit': True})
    ex.load_markets()
    return ex

exchange = get_exchange()

def send_email(subject, body):
    if not (EMAIL_SENDER and EMAIL_PASSWORD):
        return
    try:
        msg = MIMEText(body, 'plain', 'utf-8')
        msg['Subject'] = subject
        msg['From'] = EMAIL_SENDER
        msg['To'] = EMAIL_SENDER
        smtp_host = "smtp." + "gmail.com"
        with smtplib.SMTP_SSL(smtp_host, 465) as server:
            server.login(EMAIL_SENDER, EMAIL_PASSWORD)
            server.send_message(msg)
    except Exception as e:
        print("Email Error:", e)

def volume_radar_worker():
    alerted = set()
    usdt_pairs = [s for s in exchange.symbols if s.endswith('/USDT') and ':' not in s][:100]
    while True:
        try:
            for symbol in usdt_pairs:
                ohlcv = exchange.fetch_ohlcv(symbol, timeframe='15m', limit=22)
                if len(ohlcv) < 22:
                    continue
                vols = [x[5] for x in ohlcv[:-1]]
                avg_vol = sum(vols) / len(vols)
                current_vol = ohlcv[-2][5]
                price = ohlcv[-1][4]
                if avg_vol > 0 and current_vol >= avg_vol * 3.0:
                    key = f"{symbol}_{ohlcv[-2][0]}"
                    if key not in alerted:
                        alerted.add(key)
                        ratio = round(current_vol / avg_vol, 1)
                        send_email(
                            f"🚨 انفجار فوليوم: {symbol} ({ratio}x)",
                            f"العملة: {symbol}\nالسعر الحالي: {price}\nالفوليوم قفز بمقدار {ratio} ضعف المتوسط على فريم 15 دقيقة (OKX Spot)."
                        )
                time.sleep(0.3)
        except Exception as e:
            print("Radar loop error:", e)
        time.sleep(60)

@st.cache_resource
def start_radar():
    t = threading.Thread(target=volume_radar_worker, daemon=True)
    t.start()
    return True

start_radar()

st.title("📈 منصتي لتحليل الكريبتو ورادار الفوليوم")
st.caption("رادار الفوليوم يعمل تلقائياً في الخلفية ويرسل التنبيهات إلى بريدك Gmail")

symbols = sorted([s for s in exchange.symbols if s.endswith('/USDT') and ':' not in s])
default_idx = symbols.index('BTC/USDT') if 'BTC/USDT' in symbols else 0

col1, col2 = st.columns(2)
with col1:
    selected_coin = st.selectbox("اختر العملة (Spot):", symbols, index=default_idx)
with col2:
    selected_tf = st.selectbox("اختر الفريم:", ["5m", "15m", "1h", "4h", "1d"], index=2)

st.subheader("اختر مدرسة التحليل:")
school = None
b1, b2 = st.columns(2)
with b1:
    if st.button("🏦 مدرسة SMC / ICT", use_container_width=True):
        school = "SMC و ICT (تحديد مناطق Order Blocks، الفجوات السعرية FVG، سحب السيولة، وتغيير الهيكل Market Structure)"
    if st.button("📊 تحليل الفوليوم والسيولة", use_container_width=True):
        school = "تحليل الفوليوم والزخم VSA (مقارنة أحجام التداول بالشموع، كشف التجميع والتصريف، والانفجارات السعرية)"
with b2:
    if st.button("📐 التحليل الكلاسيكي", use_container_width=True):
        school = "التحليل الفني الكلاسيكي (الدعوم والمقاومات الرئيسية، خطوط الاتجاه، والنماذج السعرية)"
    if st.button("🕯️ البرايس أكشن", use_container_width=True):
        school = "البرايس أكشن Price Action (سلوك الشموع اليابانية، مناطق العرض والطلب، والارتدادات)"

if school:
    if not GEMINI_KEY:
        st.error("⚠️ يرجى إضافة مفتاح GEMINI_API_KEY في إعدادات Secrets في Streamlit أولاً.")
    else:
        with st.spinner(f"جاري سحب بيانات {selected_coin} وتحليلها بمدرسة {school.split('(')[0]}..."):
            try:
                candles = exchange.fetch_ohlcv(selected_coin, timeframe=selected_tf, limit=60)
                df = pd.DataFrame(candles, columns=['Time', 'Open', 'High', 'Low', 'Close', 'Volume'])
                df['Time'] = pd.to_datetime(df['Time'], unit='ms').dt.strftime('%Y-%m-%d %H:%M')
                data_str = df.tail(45).to_string(index=False)

                prompt = f"""أنت محلل أسواق مالية محترف متخصص في العملات الرقمية (Spot).
حلل العملة {selected_coin} على فريم {selected_tf} باستخدام: {school}.
بيانات آخر 45 شمعة (الوقت، الافتتاح، الأعلى، الأدنى، الإغلاق، الفوليوم):
{data_str}

المطلوب في ردك باللغة العربية وبشكل منظم وواضح للهاتف:
1. الاتجاه العام وقراءة السوق حسب المدرسة المختارة.
2. أهم المناطق السعرية الحالية (دعوم/مقاومات أو مناطق طلب/عرض أو أوردربلوك).
3. سيناريو الدخول المقترح للصفقة (منطقة الدخول، الأهداف، ووقف الخسارة) مع تذكير بإدارة المخاطر."""

                client = genai.Client(api_key=GEMINI_KEY)
                response = client.models.generate_content(
                    model='gemini-2.5-flash',
                    contents=prompt
                )
                st.success(f"تم التحليل بنجاح: {selected_coin} ({selected_tf})")
                st.markdown(response.text)
            except Exception as e:
                st.error(f"حدث خطأ أثناء التحليل: {e}")
