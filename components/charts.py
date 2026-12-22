import streamlit as st
import plotly.express as px
import pandas as pd

from utils.helpers import format_inr


def style_currency_axis(fig, values, axis="y"):
    values = pd.Series(values).dropna()
    if values.empty:
        return fig

    low = min(0, float(values.min()))
    high = max(0, float(values.max()))
    if low == high:
        tick_values = [low]
    else:
        tick_values = [
            low + (high - low) * index / 4
            for index in range(5)
        ]

    axis_options = {
        "tickmode": "array",
        "tickvals": tick_values,
        "ticktext": [format_inr(value) for value in tick_values],
        "gridcolor": "#29313d",
        "zeroline": False,
    }
    if axis == "x":
        fig.update_xaxes(**axis_options, title_text="")
    else:
        fig.update_yaxes(**axis_options, title_text="")

    fig.update_layout(
        template="plotly_dark",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="#151a22",
        font={"family": "Inter, sans-serif", "color": "#e5e7eb"},
        margin={"l": 12, "r": 18, "t": 55, "b": 12},
    )
    return fig

def show_monthly_trend(filtered_data):

    st.subheader("📈 Monthly Spending Trend")

    monthly = (
        filtered_data
        .groupby(filtered_data['date'].dt.to_period('M'))['price']
        .sum()
    )

    monthly.index = monthly.index.astype(str)

    monthly_df = monthly.reset_index()
    monthly_df.columns = ['Month', 'Spend']
    monthly_df["Spend label"] = monthly_df["Spend"].map(format_inr)

    fig = px.line(
        monthly_df,
        x='Month',
        y='Spend',
        custom_data=["Spend label"],
        markers=True,
        title='Monthly spending',
        color_discrete_sequence=["#0f766e"],
    )
    fig.update_traces(
        line={"width": 3},
        marker={"size": 8},
        hovertemplate="%{x}<br>Spend: %{customdata[0]}<extra></extra>",
    )
    fig.update_xaxes(showgrid=False, title=None)
    style_currency_axis(fig, monthly_df["Spend"])

    st.plotly_chart(fig, use_container_width=True)


def show_yearly_trend(filtered_data):

    st.subheader("📊 Yearly Spending Trend")

    yearly = (
        filtered_data
        .groupby(filtered_data['date'].dt.year)['price']
        .sum()
        .reset_index()
    )
    yearly.columns = ['Year', 'Spend']
    yearly["Spend label"] = yearly["Spend"].map(format_inr)

    fig = px.bar(
        yearly,
        x='Year',
        y='Spend',
        text='Spend label',
        custom_data=["Spend label"],
        title='Yearly spending',
        color_discrete_sequence=["#0f766e"],
    )
    fig.update_traces(
        textposition="outside",
        hovertemplate="%{x}<br>Spend: %{customdata[0]}<extra></extra>",
    )
    fig.update_xaxes(showgrid=False, title=None)
    style_currency_axis(fig, yearly["Spend"])
    st.plotly_chart(fig, use_container_width=True)


def show_category_chart(filtered_data):

    st.subheader("📊 Category-wise Spending")

    category = (
        filtered_data.groupby('category')['price']
        .sum()
        .sort_values(ascending=False)
    )

    category_df = category.reset_index()
    category_df.columns = ['Category', 'Spend']

    # -------------------------
    # TOP 10 + OTHERS
    # -------------------------
    top_10 = category_df.head(10).copy()

    others_value = category_df.iloc[10:]['Spend'].sum()

    if others_value > 0:

        others_row = pd.DataFrame({
            'Category': ['Others'],
            'Spend': [others_value]
        })

        top_10 = pd.concat(
            [top_10, others_row],
            ignore_index=True
        )

    # -------------------------
    # BAR CHART
    # -------------------------
    top_10["Spend label"] = top_10["Spend"].map(format_inr)
    fig = px.bar(
        top_10,
        x='Category',
        y='Spend',
        text='Spend label',
        custom_data=["Spend label"],
        title='Top categories by spend',
        color_discrete_sequence=["#0f766e"],
    )
    fig.update_traces(
        textposition="outside",
        hovertemplate="%{x}<br>Spend: %{customdata[0]}<extra></extra>",
    )
    fig.update_xaxes(showgrid=False, title=None)
    style_currency_axis(fig, top_10["Spend"])

    st.plotly_chart(fig, use_container_width=True)

    # -------------------------
    # PIE CHART
    # -------------------------
    pie_fig = px.pie(
        top_10,
        names='Category',
        values='Spend',
        custom_data=["Spend label"],
        title='Category mix',
        color_discrete_sequence=[
            "#0f766e", "#2563eb", "#f59e0b", "#8b5cf6",
            "#ec4899", "#14b8a6", "#f97316", "#64748b",
        ],
    )
    pie_fig.update_traces(
        hole=0.46,
        hovertemplate="%{label}<br>Spend: %{customdata[0]}<br>Share: %{percent}<extra></extra>",
    )
    pie_fig.update_layout(
        template="plotly_dark",
        paper_bgcolor="rgba(0,0,0,0)",
        font={"family": "Inter, sans-serif", "color": "#e5e7eb"},
        margin={"l": 12, "r": 12, "t": 55, "b": 12},
        legend={"orientation": "h", "y": -0.15},
    )

    st.plotly_chart(pie_fig, use_container_width=True)

    return category