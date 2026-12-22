import streamlit as st

from main import setup
from components.filters import apply_filters
from components.charts import show_category_chart
from components.category_drilldown import show_category_drilldown
from components.theme import apply_theme, show_hero

apply_theme()

db, all_data = setup()
all_data = all_data.copy()

# ---------------------------
# DATE PARTS
# ---------------------------
all_data['year'] = all_data['date'].dt.year
all_data['month'] = all_data['date'].dt.month
all_data['day'] = all_data['date'].dt.day

# ---------------------------
# FILTERS
# ---------------------------
filtered_data = apply_filters(all_data)

# ---------------------------
# TITLE
# ---------------------------
show_hero(
    "Category analysis",
    "Explore where your money goes, from broad categories to individual expenses.",
    icon="📂",
)

# ---------------------------
# CHARTS
# ---------------------------
category = show_category_chart(filtered_data)

# ---------------------------
# DRILLDOWN
# ---------------------------
show_category_drilldown(
    filtered_data,
    category
)