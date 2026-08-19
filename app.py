import streamlit as st
import pandas as pd
import plotly.graph_objects as go
import yfinance as yf
from datetime import datetime

# ----------------------------------------------------------------------------
# Page config & mobile-friendly styling
# ----------------------------------------------------------------------------
st.set_page_config(
    page_title="Stock & IPO Analyzer",
    page_icon="📈",
    layout="centered",
    initial_sidebar_state="collapsed",
)

st.markdown(
    """
    <style>
        .block-container {padding-top: 1.5rem; padding-bottom: 3rem; max-width: 760px;}
        div[data-testid="stMetric"] {
            background: rgba(120,120,120,0.07);
            border-radius: 10px;
            padding: 10px 8px;
        }
        .signal-box {
            padding: 16px 18px;
            border-radius: 12px;
            font-size: 1.05rem;
            line-height: 1.5;
            margin: 10px 0 16px 0;
        }
        .signal-green {background: rgba(34,197,94,0.15); border: 1px solid rgba(34,197,94,0.4);}
        .signal-amber {background: rgba(234,179,8,0.15); border: 1px solid rgba(234,179,8,0.45);}
        .signal-red {background: rgba(239,68,68,0.15); border: 1px solid rgba(239,68,68,0.4);}
        @media (max-width: 640px) {
            div[data-testid="stMetric"] {padding: 6px 4px;}
        }
    </style>
    """,
    unsafe_allow_html=True,
)

st.title("📈 Stock & IPO Analyzer")
st.caption(
    "Educational tool only — **not financial advice**. GMP and DRHP figures are "
    "user-supplied. Always do your own research or consult a SEBI-registered "
    "advisor before investing."
)

mode = st.radio(
    "Choose what to analyze",
    ["Listed Stock", "Upcoming IPO"],
    horizontal=True,
)

# ----------------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------------
def signal_box(label: str, color: str, points: list[str]):
    bullets = "".join(f"<li>{p}</li>" for p in points)
    st.markdown(
        f"""<div class="signal-box signal-{color}">
        <strong>{label}</strong>
        <ul style="margin:8px 0 0 0; padding-left:20px;">{bullets}</ul>
        </div>""",
        unsafe_allow_html=True,
    )


@st.cache_data(ttl=600, show_spinner=False)
def search_ticker(query: str):
    try:
        res = yf.Search(query, max_results=8)
        quotes = res.quotes or []
        out = []
        for q in quotes:
            sym = q.get("symbol")
            name = q.get("shortname") or q.get("longname") or sym
            exch = q.get("exchDisp") or q.get("exchange") or ""
            if sym:
                out.append((f"{name} — {sym} ({exch})", sym))
        return out
    except Exception:
        return []


@st.cache_data(ttl=300, show_spinner=False)
def fetch_history(symbol: str, period: str):
    try:
        t = yf.Ticker(symbol)
        hist = t.history(period=period)
    except Exception as e:
        return None, {}, str(e)
    try:
        info = t.info
    except Exception:
        info = {}
    return hist, info, None


# ----------------------------------------------------------------------------
# MODE 1: Listed stock
# ----------------------------------------------------------------------------
if mode == "Listed Stock":
    st.subheader("Look up a listed company")
    st.caption(
        "Tip: for Indian NSE stocks add **.NS** (e.g. `RELIANCE.NS`), for BSE add "
        "**.BO**. US stocks: just the ticker (e.g. `AAPL`)."
    )

    query = st.text_input("Company name or ticker symbol", placeholder="e.g. Reliance Industries or RELIANCE.NS")

    symbol = None
    if query:
        looks_like_ticker = (" " not in query.strip()) and (
            "." in query or query.strip().isupper() or len(query.strip()) <= 6
        )
        matches = search_ticker(query) if not looks_like_ticker else []
        if matches:
            choice = st.selectbox("Select the exact listing", [m[0] for m in matches])
            symbol = dict(matches)[choice]
        else:
            symbol = query.strip().upper()

    period = st.select_slider(
        "Price history range", options=["1mo", "3mo", "6mo", "1y", "2y", "5y"], value="1y"
    )

    if symbol and st.button("Fetch data", type="primary", use_container_width=True):
        with st.spinner(f"Fetching {symbol}..."):
            hist, info, err = fetch_history(symbol, period)

        if err:
            st.error(
                f"Couldn't fetch data for '{symbol}' right now. This is usually a "
                "temporary network/rate-limit issue with the data provider — try "
                "again in a moment. (Details: {})".format(err)
            )
        elif hist is None or hist.empty:
            st.error(
                f"No data found for '{symbol}'. Double-check the ticker "
                "(e.g. add .NS for NSE-listed Indian companies)."
            )
        else:
            name = info.get("longName") or info.get("shortName") or symbol
            st.markdown(f"### {name}  \n`{symbol}`")

            last_close = float(hist["Close"].iloc[-1])
            prev_close = float(hist["Close"].iloc[-2]) if len(hist) > 1 else last_close
            change = last_close - prev_close
            pct = (change / prev_close * 100) if prev_close else 0

            c1, c2, c3 = st.columns(3)
            c1.metric("Last close", f"{last_close:,.2f}", f"{pct:+.2f}%")
            c2.metric("52w High", f"{info.get('fiftyTwoWeekHigh', 'N/A')}")
            c3.metric("52w Low", f"{info.get('fiftyTwoWeekLow', 'N/A')}")

            c4, c5, c6 = st.columns(3)
            c4.metric("P/E (TTM)", f"{info.get('trailingPE', 'N/A')}")
            mcap = info.get("marketCap")
            c5.metric("Market cap", f"{mcap:,.0f}" if isinstance(mcap, (int, float)) else "N/A")
            c6.metric("Beta", f"{info.get('beta', 'N/A')}")

            fig = go.Figure()
            fig.add_trace(
                go.Scatter(x=hist.index, y=hist["Close"], mode="lines", name="Close", line=dict(width=2))
            )
            fig.update_layout(
                margin=dict(l=10, r=10, t=10, b=10),
                height=320,
                xaxis_title=None,
                yaxis_title="Price",
                showlegend=False,
            )
            st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})

            # --- simple heuristic technical signal ---
            reasons = []
            score = 0
            close = hist["Close"]
            if len(close) >= 50:
                ma50 = close.rolling(50).mean().iloc[-1]
                if last_close > ma50:
                    score += 1
                    reasons.append(f"Price ({last_close:,.2f}) is above its 50-day average ({ma50:,.2f}).")
                else:
                    score -= 1
                    reasons.append(f"Price ({last_close:,.2f}) is below its 50-day average ({ma50:,.2f}).")
            if len(close) >= 200:
                ma200 = close.rolling(200).mean().iloc[-1]
                if last_close > ma200:
                    score += 1
                    reasons.append(f"Price is above its 200-day average ({ma200:,.2f}) — longer-term uptrend.")
                else:
                    score -= 1
                    reasons.append(f"Price is below its 200-day average ({ma200:,.2f}) — longer-term downtrend.")

            high52 = info.get("fiftyTwoWeekHigh")
            low52 = info.get("fiftyTwoWeekLow")
            if isinstance(high52, (int, float)) and isinstance(low52, (int, float)) and high52 > low52:
                pos = (last_close - low52) / (high52 - low52)
                reasons.append(f"Currently at {pos*100:.0f}% of its 52-week range.")
                if pos > 0.85:
                    reasons.append("Trading close to its 52-week high — momentum is strong but valuation may be stretched.")
                elif pos < 0.15:
                    reasons.append("Trading close to its 52-week low — could reflect weakness or a value opportunity.")

            pe = info.get("trailingPE")
            if isinstance(pe, (int, float)):
                if pe < 15:
                    score += 1
                    reasons.append(f"P/E of {pe:.1f} is on the lower side — potentially reasonably valued.")
                elif pe > 40:
                    score -= 1
                    reasons.append(f"P/E of {pe:.1f} is high — priced for strong future growth.")

            if score >= 2:
                signal_box("🟢 Signal: Favorable technical/valuation setup", "green", reasons)
            elif score <= -2:
                signal_box("🔴 Signal: Weak technical/valuation setup", "red", reasons)
            else:
                signal_box("🟡 Signal: Mixed — no strong lean either way", "amber", reasons)

            st.caption(
                "This signal is a simple, transparent rule-based summary of trend and "
                "valuation data only. It is **not** investment advice and ignores news, "
                "sector outlook and company-specific risk. Verify independently."
            )

# ----------------------------------------------------------------------------
# MODE 2: Upcoming IPO
# ----------------------------------------------------------------------------
else:
    st.subheader("Analyze an upcoming IPO")
    st.caption(
        "Enter details from the DRHP/RHP and the current grey market premium (GMP). "
        "GMP is unofficial market chatter, not a guarantee of listing price."
    )

    with st.form("ipo_form"):
        st.markdown("**Basic details**")
        company = st.text_input("Company name", placeholder="e.g. XYZ Industries Ltd")
        col1, col2 = st.columns(2)
        price_low = col1.number_input("Price band — lower (₹)", min_value=0.0, step=1.0)
        price_high = col2.number_input("Price band — upper (₹)", min_value=0.0, step=1.0)
        col3, col4 = st.columns(2)
        lot_size = col3.number_input("Lot size (shares)", min_value=0, step=1)
        gmp = col4.number_input("Current GMP (₹ per share)", step=1.0)

        st.markdown("**Financials (from DRHP, ₹ in Cr or Lakh — be consistent)**")
        col5, col6 = st.columns(2)
        rev_latest = col5.number_input("Revenue — latest FY", min_value=0.0, step=1.0)
        rev_prev = col6.number_input("Revenue — previous FY", min_value=0.0, step=1.0)
        col7, col8 = st.columns(2)
        profit_latest = col7.number_input("Net profit/(loss) — latest FY", step=1.0)
        profit_prev = col8.number_input("Net profit/(loss) — previous FY", step=1.0)

        col9, col10 = st.columns(2)
        issue_pe = col9.number_input("Issue P/E (as per RHP, optional)", min_value=0.0, step=0.1)
        industry_pe = col10.number_input("Industry average P/E (optional)", min_value=0.0, step=0.1)

        objects_issue = st.text_area("Objects of the issue (summary)", height=80)
        risk_factors = st.text_area("Key risk factors (summary)", height=100)

        submitted = st.form_submit_button("Analyze IPO", type="primary", use_container_width=True)

    if submitted:
        if price_high <= 0:
            st.error("Please enter a valid price band to continue.")
        else:
            st.markdown(f"### {company or 'This IPO'}")

            gmp_pct = (gmp / price_high * 100) if price_high else 0
            est_listing = price_high + gmp

            c1, c2, c3 = st.columns(3)
            c1.metric("Price band", f"₹{price_low:.0f} – ₹{price_high:.0f}")
            c2.metric("GMP", f"₹{gmp:.0f}", f"{gmp_pct:+.1f}%")
            c3.metric("Est. listing price*", f"₹{est_listing:.0f}")
            st.caption("*Price band upper + GMP. Purely indicative — GMP changes daily and often collapses before listing.")

            reasons = []
            score = 0

            if gmp_pct >= 20:
                score += 2
                reasons.append(f"GMP is strong at {gmp_pct:.1f}% of the upper price band — market expects healthy listing gains.")
            elif gmp_pct >= 5:
                score += 1
                reasons.append(f"GMP is moderate at {gmp_pct:.1f}% of the upper price band.")
            elif gmp_pct > 0:
                reasons.append(f"GMP is thin at {gmp_pct:.1f}% — limited listing-gain expectation priced in.")
            else:
                score -= 2
                reasons.append("GMP is zero or negative — grey market is not pricing in listing gains, sometimes a caution sign.")

            if rev_prev > 0:
                rev_growth = (rev_latest - rev_prev) / rev_prev * 100
                if rev_growth > 15:
                    score += 1
                    reasons.append(f"Revenue grew {rev_growth:.1f}% YoY — healthy top-line momentum.")
                elif rev_growth >= 0:
                    reasons.append(f"Revenue grew {rev_growth:.1f}% YoY — modest growth.")
                else:
                    score -= 1
                    reasons.append(f"Revenue declined {abs(rev_growth):.1f}% YoY — worth investigating why.")

            if profit_latest > 0 and profit_prev > 0:
                profit_growth = (profit_latest - profit_prev) / profit_prev * 100
                if profit_growth > 0:
                    score += 1
                    reasons.append(f"Profit is growing ({profit_growth:.1f}% YoY) and the company is profitable.")
                else:
                    reasons.append("Company is profitable but profit growth has slowed or declined YoY.")
            elif profit_latest > 0 and profit_prev <= 0:
                score += 1
                reasons.append("Company has turned profitable versus a loss in the prior year.")
            elif profit_latest <= 0:
                score -= 1
                reasons.append("Company is currently loss-making — common for growth-stage IPOs but adds risk.")

            if issue_pe > 0 and industry_pe > 0:
                if issue_pe < industry_pe:
                    score += 1
                    reasons.append(f"Issue P/E ({issue_pe:.1f}) is below the industry average ({industry_pe:.1f}) — relatively reasonably priced.")
                else:
                    score -= 1
                    reasons.append(f"Issue P/E ({issue_pe:.1f}) is above the industry average ({industry_pe:.1f}) — priced at a premium to peers.")

            if score >= 3:
                signal_box("🟢 Potentially attractive — several positive signals line up", "green", reasons)
            elif score >= 0:
                signal_box("🟡 Mixed — proceed with caution and read the full DRHP", "amber", reasons)
            else:
                signal_box("🔴 Higher risk — multiple caution signs present", "red", reasons)

            if objects_issue:
                with st.expander("Objects of the issue (as entered)"):
                    st.write(objects_issue)
            if risk_factors:
                with st.expander("Key risk factors (as entered)"):
                    st.write(risk_factors)

            st.caption(
                "This is a transparent, rule-based summary of the figures **you** entered "
                "— it is not financial advice and does not replace reading the full DRHP/RHP, "
                "checking the anchor book, subscription numbers and promoter background, or "
                "consulting a SEBI-registered investment advisor."
            )
