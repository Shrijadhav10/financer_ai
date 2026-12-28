"""Shared visual language for the Financer AI Streamlit pages."""

import streamlit as st


def apply_theme():
    """Apply a cohesive, accessible visual theme on every dashboard page."""
    st.markdown(
        """
        <style>
          :root {
            --ink: #f3f4f6;
            --muted: #a4afbd;
            --brand: #5eead4;
            --line: #29313d;
            --surface: #151a22;
          }
          .stApp {
            background:
              radial-gradient(ellipse at 12% 0%, rgba(20,184,166,.09), transparent 34rem),
              #0b0e13;
            color: var(--ink);
            font-family: Inter, ui-sans-serif, system-ui, -apple-system, "Segoe UI", sans-serif;
          }
          [data-testid="stAppViewContainer"] { background: transparent; }
          [data-testid="stHeader"] { background: rgba(11,14,19,.9); }
          main .block-container { max-width: 1480px; padding: 1.7rem 2rem 3rem; }
          [data-testid="stSidebar"] {
            background: linear-gradient(180deg, #202127 0%, #24262d 100%);
          }
          [data-testid="stSidebar"] * { color: #f1f3f5; }
          [data-testid="stSidebar"] .stSelectbox div[data-baseweb="select"] > div,
          [data-testid="stSidebar"] .stMultiSelect div[data-baseweb="select"] > div {
            background: #30323a;
            border-color: #454852;
          }
          [data-testid="stSidebar"] .stSelectbox div[data-baseweb="select"] *,
          [data-testid="stSidebar"] .stMultiSelect div[data-baseweb="select"] * {
            color: #f1f3f5;
          }
          [data-testid="stSidebar"] [data-baseweb="tag"] {
            background: #0f766e;
            border-color: #14b8a6;
          }
          [data-testid="stSidebar"] [data-baseweb="tag"] * {
            color: #ffffff !important;
          }
          [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p {
            color: #b6bec9;
          }
          .hero {
            position: relative;
            overflow: hidden;
            padding: 2rem 2.2rem;
            border: 1px solid rgba(255,255,255,.14);
            border-radius: 24px;
            color: #fff;
            background: linear-gradient(118deg, #151b24 0%, #123638 58%, #0f766e 100%);
            margin: 0 0 1.5rem;
            box-shadow: 0 18px 42px rgba(0,0,0,.32);
          }
          .hero::after {
            content: "";
            position: absolute;
            width: 18rem;
            height: 18rem;
            right: -5rem;
            top: -10rem;
            border: 1px solid rgba(255,255,255,.16);
            border-radius: 50%;
            box-shadow: 0 0 0 2.8rem rgba(255,255,255,.035), 0 0 0 5.6rem rgba(255,255,255,.025);
          }
          .hero h1 { position: relative; z-index: 1; margin: 0; color: #ffffff; font-size: 2.2rem; line-height: 1.15; letter-spacing: -.035em; }
          .hero p { position: relative; z-index: 1; max-width: 48rem; margin: .65rem 0 0;           color: #c7e9e3; font-size: 1rem; line-height: 1.6; }
          .section-label, .eyebrow {
            font-size: .73rem;
            font-weight: 750;
            letter-spacing: .12em;
            color: var(--brand);
            text-transform: uppercase;
            margin: 1.55rem 0 .45rem;
          }
          h1, h2, h3 {           color: var(--ink); letter-spacing: -.025em; }
          div[data-testid="stMetric"] {
            min-height: 7rem;
            background: var(--surface);
            border: 1px solid var(--line);
            border-radius: 18px;
            padding: 1rem 1.1rem;
            box-shadow: 0 8px 26px rgba(0,0,0,.22);
            transition: transform .18s ease, box-shadow .18s ease;
          }
          div[data-testid="stMetric"]:hover {
            transform: translateY(-2px);
            box-shadow: 0 12px 30px rgba(0,0,0,.34);
          }
          div[data-testid="stMetricLabel"] { color: var(--muted); font-weight: 600; }
          div[data-testid="stMetricValue"] {
            color: #f8fafc;
            font-size: clamp(1.1rem, 1.8vw, 1.7rem);
            font-weight: 720;
            white-space: nowrap;
          }
          div[data-testid="stMetricDelta"] { font-weight: 600; }
          div[data-testid="stPlotlyChart"] {
            background: var(--surface);
            border: 1px solid var(--line);
            border-radius: 18px;
            padding: .45rem;
            box-shadow: 0 8px 24px rgba(0,0,0,.2);
          }
          [data-testid="stDataFrame"] {
            border: 1px solid var(--line);
            border-radius: 16px;
            overflow: hidden;
            box-shadow: 0 6px 20px rgba(0,0,0,.2);
          }
          [data-testid="stAlert"] { border-radius: 14px; }
          div[data-testid="stChatMessage"] {
            width: 100%;
            max-width: 900px;
            min-width: 0;
            box-sizing: border-box;
            margin: .55rem auto;
            padding: .55rem .85rem;
            border: 1px solid var(--line);
            border-radius: 16px;
            background: rgba(21,26,34,.72);
          }
          div[data-testid="stChatMessage"] [data-testid="stMarkdownContainer"] {
            width: 100%;
            min-width: 0;
          }
          div[data-testid="stChatMessage"] [data-testid="stMarkdownContainer"] p {
            line-height: 1.65;
          }
          div[data-testid="stChatMessage"] [data-testid="stMarkdownContainer"] table {
            display: block;
            max-width: 100%;
            overflow-x: auto;
          }
          .stButton button {
            border-radius: 11px;
            font-weight: 650;
            transition: transform .15s ease, box-shadow .15s ease;
          }
          .stButton button:hover { transform: translateY(-1px); }
          [data-testid="stExpander"] {
            background: #151a22;
            border: 1px solid var(--line);
            border-radius: 14px;
          }
          [data-testid="stTextInput"] input,
          [data-testid="stDateInput"] input,
          [data-testid="stNumberInput"] input,
          [data-testid="stTextArea"] textarea {
            color: #f3f4f6;
            background: #151a22;
            border-color: #38414e;
          }
          @media (max-width: 1100px) {
            div[data-testid="stHorizontalBlock"]:has(div[data-testid="stMetric"]) {
              flex-wrap: wrap;
            }
            div[data-testid="stHorizontalBlock"]:has(div[data-testid="stMetric"])
              > div[data-testid="column"] {
              flex: 1 1 calc(50% - .75rem) !important;
              min-width: calc(50% - .75rem) !important;
            }
          }
          @media (max-width: 760px) {
            main .block-container {
              width: 100%;
              max-width: 100%;
              padding: 1rem .8rem 2rem;
            }
            .hero { padding: 1.35rem 1.1rem; border-radius: 18px; }
            .hero h1 { font-size: 1.65rem; }
            .hero p { font-size: .95rem; }
            div[data-testid="stHorizontalBlock"]:has(div[data-testid="stMetric"]) {
              flex-direction: column !important;
              gap: .7rem;
            }
            div[data-testid="stHorizontalBlock"]:has(div[data-testid="stMetric"])
              > div[data-testid="column"] {
              flex: 1 1 100% !important;
              width: 100% !important;
              min-width: 100% !important;
            }
            div[data-testid="stMetric"] { min-height: 5.5rem; padding: .8rem; }
            div[data-testid="stMetricValue"] {
              font-size: clamp(1.05rem, 5vw, 1.45rem);
              white-space: normal;
              overflow-wrap: anywhere;
            }
            div[data-testid="stChatMessage"] {
              padding: .45rem .55rem;
              border-radius: 13px;
            }
          }
        </style>
        """,
        unsafe_allow_html=True,
    )


def show_hero(title, subtitle, icon="✦"):
    st.markdown(f'<div class="hero"><h1>{icon} {title}</h1><p>{subtitle}</p></div>', unsafe_allow_html=True)
