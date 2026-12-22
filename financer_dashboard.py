"""A polished Streamlit dashboard for the curated finance data.

Run with: streamlit run financer_dashboard.py
Set FINANCE_DATA_FILE to use a different CSV/XLSX source.
"""

import os
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

from components.charts import style_currency_axis
from components.theme import apply_theme, show_hero
from data_loader import load_data
from utils.helpers import format_inr


DEFAULT_DATA_FILE = r"G:\My Drive\Finanace\finance_curated.csv"
COLORS = ["#635BFF", "#14B8A6", "#F59E0B", "#EC4899", "#3B82F6", "#8B5CF6", "#22C55E"]

# Only reliable rules are included here. Names that cannot be reliably inferred
# remain in "Needs review" rather than being assigned a misleading category.
EXACT_CATEGORY_FIXES = {
    "splitwise": "shared expenses", "deposit": "housing", "buds": "shopping",
    "trends": "shopping", "flipkart": "shopping", "myntra": "shopping",
    "zudio": "shopping", "cutting": "food", "khana": "food",
    "mcdonald's": "food", "7/12 hotel": "food", "cylinder": "utilities",
    "tv repair": "home maintenance", "washing machine repair": "home maintenance",
    "wallputti": "home maintenance", "pesticide": "home maintenance",
    "wet & joy": "leisure", "movie": "leisure", "go karting": "leisure",
    "marathon": "fitness", "run": "fitness", "gift": "gifts & events",
    "marriage": "gifts & events", "fair": "gifts & events", "festival": "gifts & events",
    "insurance": "investment", "anna pancard": "financial fees",
    "debit card charge": "financial fees", "debit card fee": "financial fees",
    "annual maintaince": "financial fees", "ticket": "transport",
    "car wash": "transport", "return to pune": "transport", "pune": "transport",
}


@st.cache_data(show_spinner=False)
def get_data(data_file, file_mtime):
    _, data = load_data(data_file)
    data = data[~data["expense"].str.startswith("total", na=False)].copy()
    data["category"] = data.apply(clean_category, axis=1)
    data["month_label"] = data["date"].dt.strftime("%b %Y")
    return data


def clean_category(row):
    expense = str(row["expense"]).strip().lower()
    if expense in EXACT_CATEGORY_FIXES:
        return EXACT_CATEGORY_FIXES[expense]
    if row["category"] != "unrecognized":
        return row["category"]
    if any(word in expense for word in ("marriage", "farewell", "pooja", "gift")):
        return "gifts & events"
    if any(word in expense for word in ("hotel", "nasta", "snaks", "restaurant")):
        return "food"
    if any(word in expense for word in ("repair", "home key", "room key")):
        return "home maintenance"
    return "needs review"


def main():
    st.set_page_config(page_title="Financer AI", page_icon="💸", layout="wide")
    apply_theme()
    data_file = os.getenv("FINANCE_DATA_FILE", DEFAULT_DATA_FILE)
    if not Path(data_file).exists():
        st.error(f"Finance data was not found: {data_file}")
        st.stop()
    data = get_data(data_file, Path(data_file).stat().st_mtime_ns)

    st.sidebar.title("💸 Financer AI")
    st.sidebar.caption("Your personal spending cockpit")
    st.sidebar.divider()
    years = sorted(data.date.dt.year.unique(), reverse=True)
    selected_years = st.sidebar.multiselect("Years", years, default=years)
    available = data[data.date.dt.year.isin(selected_years)]
    categories = sorted(available.category.unique())
    selected_categories = st.sidebar.multiselect("Categories", categories, default=categories)
    start, end = st.sidebar.date_input("Date range", (available.date.min().date(), available.date.max().date()))
    view = available[
        available.category.isin(selected_categories)
        & available.date.between(pd.Timestamp(start), pd.Timestamp(end))
    ].copy()

    show_hero(
        "A calmer view of your money",
        "Explore patterns, understand your categories, and find the next smart saving opportunity.",
        icon="💸",
    )
    st.markdown('<p class="eyebrow">Your selected period</p>', unsafe_allow_html=True)
    months = view.date.dt.to_period("M").nunique()
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total spend", format_inr(view.price.sum()))
    c2.metric("Transactions", f"{len(view):,}")
    c3.metric(
        "Monthly average",
        format_inr(view.price.sum() / months if months else 0),
    )
    c4.metric("Top category", view.groupby("category").price.sum().idxmax().title() if not view.empty else "—")

    if view.empty:
        st.warning("No transactions match these filters.")
        st.stop()

    category = view.groupby("category", as_index=False).price.sum().sort_values("price", ascending=False)
    monthly = (
        view.assign(month=view["date"].dt.to_period("M"))
        .groupby("month", as_index=False)["price"]
        .sum()
    )
    monthly["month"] = monthly["month"].astype(str)
    monthly["Spend label"] = monthly["price"].map(format_inr)
    left, right = st.columns([1.28, 1])
    with left:
        st.markdown('<p class="eyebrow">Spending momentum</p>', unsafe_allow_html=True)
        fig = px.area(
            monthly,
            x="month",
            y="price",
            custom_data=["Spend label"],
            markers=True,
            color_discrete_sequence=[COLORS[0]],
        )
        fig.update_traces(
            hovertemplate="%{x}<br>Spend: %{customdata[0]}<extra></extra>"
        )
        fig.update_xaxes(showgrid=False, title=None)
        style_currency_axis(fig, monthly["price"])
        st.plotly_chart(fig, use_container_width=True)
    with right:
        st.markdown('<p class="eyebrow">Category mix</p>', unsafe_allow_html=True)
        category["Spend label"] = category["price"].map(format_inr)
        pie = px.pie(
            category.head(8),
            names="category",
            values="price",
            custom_data=["Spend label"],
            hole=.46,
            color_discrete_sequence=COLORS,
        )
        pie.update_traces(
            hovertemplate="%{label}<br>Spend: %{customdata[0]}<br>Share: %{percent}<extra></extra>"
        )
        pie.update_layout(
            template="plotly_dark",
            paper_bgcolor="rgba(0,0,0,0)",
            font={"family": "Inter, sans-serif", "color": "#e5e7eb"},
            margin=dict(l=10, r=10, t=35, b=10),
            legend={"orientation": "h", "y": -0.15},
        )
        st.plotly_chart(pie, use_container_width=True)

    st.markdown('<p class="eyebrow">Category leaderboard</p>', unsafe_allow_html=True)
    leaderboard = category.head(12).copy()
    bar = px.bar(
        leaderboard,
        x="price",
        y="category",
        orientation="h",
        text="Spend label",
        custom_data=["Spend label"],
        color="price",
        color_continuous_scale=["#b9ded5", "#0f766e"],
    )
    bar.update_traces(
        textposition="outside",
        hovertemplate="%{y}<br>Spend: %{customdata[0]}<extra></extra>",
    )
    bar.update_layout(
        yaxis={"categoryorder": "total ascending", "title": None},
        coloraxis_showscale=False,
    )
    style_currency_axis(bar, leaderboard["price"], axis="x")
    st.plotly_chart(bar, use_container_width=True)

    review = view[view.category.eq("needs review")][["date", "expense", "price"]].sort_values("price", ascending=False)
    with st.expander(f"Review {len(review)} ambiguous transactions", expanded=False):
        st.caption("These labels are deliberately not guessed. Add a rule when you know what they represent.")
        review_display = review.copy()
        review_display["price"] = review_display["price"].map(
            lambda amount: format_inr(amount, 2)
        )
        st.dataframe(review_display, use_container_width=True, hide_index=True)

    st.markdown('<p class="eyebrow">Recent transactions</p>', unsafe_allow_html=True)
    recent = view.sort_values("date", ascending=False)[["date", "expense", "category", "price"]].head(20)
    recent_display = recent.rename(
        columns={
            "date": "Date",
            "expense": "Expense",
            "category": "Category",
            "price": "Amount",
        }
    ).copy()
    recent_display["Amount"] = recent_display["Amount"].map(
        lambda amount: format_inr(amount, 2)
    )
    st.dataframe(recent_display, use_container_width=True, hide_index=True)


if __name__ == "__main__":
    main()
