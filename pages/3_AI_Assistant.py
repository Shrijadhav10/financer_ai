import streamlit as st

from main import setup

from components.chatbot import show_chatbot
from components.theme import apply_theme, show_hero

apply_theme()

db, all_data = setup()
all_data = all_data.copy()

# ---------------------------
# PAGE TITLE
# ---------------------------
show_hero(
    "AI financial assistant",
    "Ask about your spending in plain language and explore your finances with context.",
    icon="🤖",
)

# ---------------------------
# CHATBOT
# ---------------------------
show_chatbot(db, all_data)