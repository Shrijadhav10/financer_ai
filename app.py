import streamlit as st

from main import setup
from components.overview import show_overview
from components.charts import (
    show_monthly_trend,
    show_category_chart,
    show_yearly_trend
)
from components.insights import show_advisor_dashboard, show_smart_insights
from components.theme import apply_theme, show_hero
from utils.helpers import format_inr

st.set_page_config(
    page_title="Finance AI Advisor",
    page_icon="💸",
    layout="wide"
)
apply_theme()

db, all_data = setup()
all_data = all_data.copy()

all_data["year"] = all_data["date"].dt.year
all_data["month"] = all_data["date"].dt.month
all_data["day"] = all_data["date"].dt.day

all_data = all_data.sort_values("date")

total_spend = all_data["price"].sum()
months_covered = all_data["date"].dt.to_period("M").nunique()
avg_monthly = total_spend / months_covered if months_covered else 0
years_covered = len(sorted(all_data["year"].unique()))

show_hero(
    "Finance AI Advisor",
    "A clear view of your spending, category trends, and opportunities to save.",
    icon="💼",
)

# ---------------------------
# KPI CARDS
# ---------------------------
metrics = st.columns(4)
metrics[0].metric("Transactions", format_inr(len(all_data)))
metrics[1].metric("Total spend", format_inr(total_spend))
metrics[2].metric("Monthly average", format_inr(avg_monthly))
metrics[3].metric("Data coverage", f"{years_covered} years · {months_covered} months")

st.markdown("---")

# ---------------------------
# Advisor and overview panels
# ---------------------------
show_advisor_dashboard(all_data)

st.markdown("---")

# ---------------------------
# Trend charts
# ---------------------------
trend_left, trend_right = st.columns(2)
with trend_left:
    show_yearly_trend(all_data)
with trend_right:
    show_monthly_trend(all_data)

st.markdown("---")

# ---------------------------
# Category and insights
# ---------------------------
chart_col, insight_col = st.columns([3, 2])
with chart_col:
    category = show_category_chart(all_data)
with insight_col:
    show_smart_insights(all_data, category)

st.markdown("---")

st.caption("Explore Overview, Category Analysis, and AI Assistant from the sidebar.")