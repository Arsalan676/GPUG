import json
import os
from typing import TypedDict, List, Optional

from langchain_groq import ChatGroq
from langchain_core.messages import HumanMessage

from langgraph.graph import StateGraph, END

# ---------------------------------------------------------------------------
# State
# ---------------------------------------------------------------------------

class BiddingState(TypedDict):
    providers: List[dict]
    speed_bid: Optional[dict]
    cost_bid: Optional[dict]
    reliability_bid: Optional[dict]
    winner: Optional[dict]


# ---------------------------------------------------------------------------
# LLM
# ---------------------------------------------------------------------------

llm = ChatGroq(
    model="llama-3.3-70b-versatile",  # or "mixtral-8x7b-32768", "gemma2-9b-it"
    api_key=os.environ.get("GROQ_API_KEY", ""),
    temperature=0,
)

def _call_llm(prompt: str) -> dict:
    """Call the LLM and parse the JSON response."""
    response = llm.invoke([HumanMessage(content=prompt)])
    text = response.content.strip()
    # Strip markdown fences if present
    if text.startswith("```"):
        text = text.split("```")[1]
        if text.startswith("json"):
            text = text[4:]
    return json.loads(text.strip())


# ---------------------------------------------------------------------------
# Agent nodes
# ---------------------------------------------------------------------------

def speed_agent(state: BiddingState) -> BiddingState:
    providers = state["providers"]
    prompt = f"""You are the SpeedAgent in a P2P compute marketplace.
Analyze these providers and pick the ONE with the best performance/speed profile.
Providers (JSON): {json.dumps(providers)}

Respond with ONLY valid JSON:
{{
  "provider_id": <int>,
  "reason": "<one sentence>",
  "score": <float 0-1>
}}"""
    bid = _call_llm(prompt)
    return {**state, "speed_bid": bid}


def cost_agent(state: BiddingState) -> BiddingState:
    providers = state["providers"]
    prompt = f"""You are the CostAgent in a P2P compute marketplace.
Analyze these providers and pick the ONE with the lowest price for the workload.
Providers (JSON): {json.dumps(providers)}

Respond with ONLY valid JSON:
{{
  "provider_id": <int>,
  "reason": "<one sentence>",
  "score": <float 0-1>
}}"""
    bid = _call_llm(prompt)
    return {**state, "cost_bid": bid}


def reliability_agent(state: BiddingState) -> BiddingState:
    providers = state["providers"]
    prompt = f"""You are the ReliabilityAgent in a P2P compute marketplace.
Analyze these providers and pick the ONE with the highest reliability score.
Providers (JSON): {json.dumps(providers)}

Respond with ONLY valid JSON:
{{
  "provider_id": <int>,
  "reason": "<one sentence>",
  "score": <float 0-1>
}}"""
    bid = _call_llm(prompt)
    return {**state, "reliability_bid": bid}


def arbiter_node(state: BiddingState) -> BiddingState:
    bids = {
        "speed": state.get("speed_bid"),
        "cost": state.get("cost_bid"),
        "reliability": state.get("reliability_bid"),
    }
    providers = state["providers"]
    prompt = f"""You are the Arbiter in a P2P compute marketplace.
Three specialist agents have submitted bids. Your job is to pick the single
best provider by weighing speed (30%), cost (40%), reliability (30%).

Bids: {json.dumps(bids)}
All providers: {json.dumps(providers)}

Respond with ONLY valid JSON:
{{
  "provider_id": <int>,
  "reason": "<one sentence explaining the overall decision>"
}}"""
    winner = _call_llm(prompt)
    return {**state, "winner": winner}


# ---------------------------------------------------------------------------
# Graph
# ---------------------------------------------------------------------------

def build_bidding_graph() -> StateGraph:
    g = StateGraph(BiddingState)

    g.add_node("SpeedAgent", speed_agent)
    g.add_node("CostAgent", cost_agent)
    g.add_node("ReliabilityAgent", reliability_agent)
    g.add_node("Arbiter", arbiter_node)

    # All three agents run first (fan-out via sequential edges is fine for now;
    # LangGraph supports true parallelism with Send() but sequential keeps the
    # graph readable for a sprint).
    g.set_entry_point("SpeedAgent")
    g.add_edge("SpeedAgent", "CostAgent")
    g.add_edge("CostAgent", "ReliabilityAgent")
    g.add_edge("ReliabilityAgent", "Arbiter")
    g.add_edge("Arbiter", END)

    return g.compile()


bidding_graph = build_bidding_graph()


async def run_bidding(providers: List[dict]) -> dict:
    """Run the multi-agent bidding pipeline and return the winner dict."""
    initial_state: BiddingState = {
        "providers": providers,
        "speed_bid": None,
        "cost_bid": None,
        "reliability_bid": None,
        "winner": None,
    }
    # LangGraph's compiled graph is synchronous; run in executor to stay async
    import asyncio
    loop = asyncio.get_event_loop()
    result = await loop.run_in_executor(None, bidding_graph.invoke, initial_state)
    return result["winner"]
