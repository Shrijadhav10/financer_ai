import streamlit as st
import plotly.express as px

from components.charts import style_currency_axis
from utils.helpers import format_inr


def show_category_drilldown(filtered_data, category):

    st.subheader("🔍 Explore Category Details")

    selected_category = st.selectbox(
        "Select Category",
        category.index.tolist()
    )

    category_data = filtered_data[
        filtered_data['category'] == selected_category
    ]

    st.metric(
        f"Total Spend in {selected_category}",
        format_inr(category_data["price"].sum())
    )

    item_breakdown = (
        category_data.groupby('expense')['price']
        .sum()
        .sort_values(ascending=False)
    )

    st.write(f"### 📌 Items inside {selected_category}")

    item_df = item_breakdown.reset_index()
    item_df.columns = ['Expense', 'Spend']
    item_df["Spend label"] = item_df["Spend"].map(format_inr)
    display_df = item_df[["Expense", "Spend label"]].rename(
        columns={"Spend label": "Spend"}
    )
    st.dataframe(display_df, use_container_width=True, hide_index=True)

    fig = px.bar(
        item_df,
        x='Expense',
        y='Spend',
        text="Spend label",
        custom_data=["Spend label"],
        title=f'{selected_category} breakdown',
        color_discrete_sequence=["#0f766e"],
    )
    fig.update_traces(
        textposition="outside",
        hovertemplate="%{x}<br>Spend: %{customdata[0]}<extra></extra>",
    )
    fig.update_xaxes(showgrid=False, title=None)
    style_currency_axis(fig, item_df["Spend"])

    st.plotly_chart(fig, use_container_width=True)