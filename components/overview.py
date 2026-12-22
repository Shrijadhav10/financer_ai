import streamlit as st

from utils.helpers import format_inr

def show_overview(all_data, filtered_data):

    st.subheader("📊 Overall Overview")

    col1, col2, col3 = st.columns(3)

    col1.metric(
        "Total Records",
        len(all_data)
    )

    col2.metric(
        "Total Spend",
        format_inr(all_data["price"].sum())
    )

    col3.metric(
        "Date Range",
        f"{all_data['date'].min().strftime('%b %Y')} → {all_data['date'].max().strftime('%b %Y')}"
    )

    st.subheader("📊 Filtered Overview")

    col1, col2, col3 = st.columns(3)

    col1.metric(
        "Records",
        len(filtered_data)
    )

    col2.metric(
        "Spend",
        format_inr(filtered_data["price"].sum())
    )

    col3.metric(
        "Date Range",
        f"{filtered_data['date'].min().strftime('%b %Y')} → {filtered_data['date'].max().strftime('%b %Y')}"
    )