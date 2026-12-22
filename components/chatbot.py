import streamlit as st
from agents.finance_agent import run_finance_agent


CHAT_AVATARS = {
    "user": "👤",
    "assistant": "💼",
}


def show_chatbot(db, all_data):

    answer_mode_label = st.selectbox(
        "Answer mode",
        ("Auto", "AI explanation", "Calculations only"),
        index=0,
        key="finance_answer_mode",
        help=(
            "Auto routes each question. AI explanation uses verified spending "
            "facts for advice. Calculations only returns supported Python results."
        ),
    )
    answer_mode = {
        "Auto": "auto",
        "AI explanation": "ai",
        "Calculations only": "calculations",
    }[answer_mode_label]
    with st.expander("How answer routing works"):
        st.markdown(
            "- **Auto:** In this mode, `Use AI:` and `Use calculations:` prefixes "
            "override automatic routing. Otherwise, the finance agent and intent "
            "classifier choose a path.\n"
            "- **Intent classifier:** In Auto mode, the classifier assigns a finance "
            "intent such as total spend, date spend, category spend, item spend, "
            "forecast, savings advice, or open-ended analysis. Date parsing and "
            "ledger arithmetic remain Python responsibilities.\n"
            "- **AI explanation:** The LLM explains the question using compact, "
            "Python-verified summaries and, when useful, a few retrieved records. "
            "The embeddings retrieve records; they do not train the hosted model.\n"
            "- **Calculations only:** Supported totals, category/date breakdowns, "
            "exclusions, percentages, transaction lookups, and forecasts use Python. "
            "Unsupported questions return guidance instead of an LLM-generated answer.\n"
            "- **Priority:** A selected UI mode takes precedence over a text prefix. "
            "Text prefixes take precedence over Auto routing."
        )

    if "messages" not in st.session_state:
        st.session_state.messages = []

    if st.session_state.messages and st.button(
        "Clear conversation",
        key="clear_finance_conversation",
    ):
        st.session_state.messages = []
        st.rerun()

    for msg in st.session_state.messages:
        role = msg["role"]
        with st.chat_message(role, avatar=CHAT_AVATARS.get(role)):
            st.markdown(msg["content"])

    if not st.session_state.messages:
        st.markdown(
            "#### Ask about your finances\n"
            "Try an exact total, a spending trend, or a question about saving. "
            "Choose **Auto** for the assistant to route it, or select a mode above."
        )
        suggestions = (
            "How much did I spend in June 2026?",
            "When did I spend on athithi?",
            "Forecast my spending for the next 6 months.",
            "How can I save more?",
        )
        suggestion_columns = st.columns(2)
        for index, suggestion in enumerate(suggestions):
            with suggestion_columns[index % 2]:
                if st.button(
                    suggestion,
                    key=f"finance_suggestion_{index}",
                ):
                    st.session_state["pending_finance_prompt"] = suggestion

    query = st.chat_input("Ask about your spending, trends, or budget...")
    if query is None:
        query = st.session_state.pop("pending_finance_prompt", None)

    if query:
        history = "\n".join(
            f"{message['role']}: {message['content']}"
            for message in st.session_state.messages[-6:]
        )

        st.session_state.messages.append({
            "role": "user",
            "content": query
        })

        with st.chat_message("user", avatar=CHAT_AVATARS["user"]):
            st.markdown(query)

        with st.chat_message("assistant", avatar=CHAT_AVATARS["assistant"]):
            status_placeholder = st.empty()
            status_placeholder.caption("Checking your records...")
            answer_placeholder = st.empty()
            answer_parts = []

            def show_token(token):
                answer_parts.append(token)
                status_placeholder.empty()
                answer_placeholder.markdown("".join(answer_parts) + "▌")

            answer = run_finance_agent(
                query,
                all_data,
                db,
                history,
                on_token=show_token,
                answer_mode=answer_mode,
            )
            status_placeholder.empty()
            answer_placeholder.markdown(answer)

        st.session_state.messages.append({
            "role": "assistant",
            "content": answer
        })