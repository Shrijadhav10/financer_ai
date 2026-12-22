import re
from typing import Any, Callable, Literal, TypedDict

from langgraph.graph import END, StateGraph


AnswerMode = Literal["auto", "ai", "calculations"]
AnswerHandler = Callable[[str, dict[str, Any]], str]

MODE_PREFIXES = (
    (re.compile(r"^\s*(?:use\s+ai|use\s+llm|ask\s+ai|ai\s+answer)\s*[:,-]?\s*", re.I), "ai"),
    (
        re.compile(
            r"^\s*(?:use\s+calculations?|calculations?\s+only|use\s+python)\s*[:,-]?\s*",
            re.I,
        ),
        "calculations",
    ),
)
VALID_MODES = {"auto", "ai", "calculations"}


class AnswerRouterState(TypedDict):
    query: str
    requested_mode: str
    request_context: dict[str, Any]
    normalized_query: str
    route: str
    answer: str


def _prepare_route(state: AnswerRouterState) -> dict[str, str]:
    selected_mode = state["requested_mode"].casefold()
    if selected_mode not in VALID_MODES:
        raise ValueError(
            "answer_mode must be one of: auto, ai, calculations"
        )

    query = state["query"].strip()
    prefix_route = None
    for pattern, route in MODE_PREFIXES:
        match = pattern.match(query)
        if match:
            prefix_route = route
            query = query[match.end():].strip()
            break

    route = (
        prefix_route or "auto"
        if selected_mode == "auto"
        else selected_mode
    )
    return {
        "normalized_query": query,
        "route": route,
    }


def build_answer_router(
    auto_handler: AnswerHandler,
    ai_handler: AnswerHandler,
    calculations_handler: AnswerHandler,
):
    def run_auto(state: AnswerRouterState) -> dict[str, str]:
        return {
            "answer": auto_handler(
                state["normalized_query"],
                state["request_context"],
            )
        }

    def run_ai(state: AnswerRouterState) -> dict[str, str]:
        return {
            "answer": ai_handler(
                state["normalized_query"],
                state["request_context"],
            )
        }

    def run_calculations(state: AnswerRouterState) -> dict[str, str]:
        return {
            "answer": calculations_handler(
                state["normalized_query"],
                state["request_context"],
            )
        }

    graph = StateGraph(AnswerRouterState)
    graph.add_node("prepare", _prepare_route)
    graph.add_node("auto", run_auto)
    graph.add_node("ai", run_ai)
    graph.add_node("calculations", run_calculations)
    graph.set_entry_point("prepare")
    graph.add_conditional_edges(
        "prepare",
        lambda state: state["route"],
        {
            "auto": "auto",
            "ai": "ai",
            "calculations": "calculations",
        },
    )
    graph.add_edge("auto", END)
    graph.add_edge("ai", END)
    graph.add_edge("calculations", END)
    return graph.compile()


def route_answer(
    graph,
    query: str,
    requested_mode: str,
    request_context: dict[str, Any],
) -> str:
    result = graph.invoke(
        {
            "query": query,
            "requested_mode": requested_mode,
            "request_context": request_context,
            "normalized_query": "",
            "route": "",
            "answer": "",
        }
    )
    return result["answer"]
