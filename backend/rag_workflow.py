"""Bounded, account-scoped retrieval workflow shared by JSON and streaming APIs."""
from typing import TypedDict
from langgraph.graph import StateGraph, START, END


class RetrievalState(TypedDict):
    question: str
    owner: str
    history: list
    document: str | None
    context: str
    sources: list


def build_retrieval_workflow(retrieve):
    def search(state):
        context, sources = retrieve(state["question"], state["owner"],
                                    state["history"], state["document"])
        return {"context": context, "sources": sources}

    def route(state):
        if state["context"].strip() and state["sources"]:
            return "done"
        return "retry" if state["history"] else "done"

    def retry(state):
        # Retry without conversation expansion; never change account or document scope.
        context, sources = retrieve(state["question"], state["owner"], [],
                                    state["document"])
        return {"context": context, "sources": sources}

    graph = StateGraph(RetrievalState)
    graph.add_node("search", search)
    graph.add_node("retry", retry)
    graph.add_edge(START, "search")
    graph.add_conditional_edges("search", route, {"done": END, "retry": "retry"})
    graph.add_edge("retry", END)
    return graph.compile()


def run_retrieval(graph, question, owner, history, document):
    result = graph.invoke(dict(question=question, owner=owner, history=list(history),
                               document=document, context="", sources=[]))
    return result["context"], result["sources"]
