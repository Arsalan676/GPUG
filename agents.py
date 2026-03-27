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
    providers:        List[dict]
    job_history:      List[dict]   # past outcomes fed to Arbiter
    speed_bid:        Optional[dict]
    cost_bid:         Optional[dict]
    reliability_bid:  Optional[dict]
    winner:           Optional[dict]


# ---------------------------------------------------------------------------
# LLM
# ---------------------------------------------------------------------------

llm = ChatGroq(
    model="llama-3.3-70b-versatile",
    api_key=os.environ.get("GROQ_API_KEY", ""),
    temperature=0,
)

def _call_llm(prompt: str) -> dict:
    response = llm.invoke([HumanMessage(content=prompt)])
    text = response.content.strip()
    if text.startswith("```"):
        text = text.split("```")[1]
        if text.startswith("json"):
            text = text[4:]
    return json.loads(text.strip())


# ---------------------------------------------------------------------------
# Phase 2 — Auto task-type detection
# ---------------------------------------------------------------------------

TASK_TYPES = ["AI Training", "Model Inference", "Data Processing", "General Compute"]

def detect_task_type(script: str) -> str:
    prompt = f"""You are analyzing a Python script submitted to a P2P GPU compute marketplace.
Determine what type of compute task this script performs.

Script (first 2000 chars):
{script[:2000]}

Choose exactly ONE from this list: {json.dumps(TASK_TYPES)}

Rules:
- If script imports torch/tensorflow/keras and has a training loop → "AI Training"
- If script imports torch/tensorflow and runs inference/predict → "Model Inference"
- If script uses pandas/numpy/spark/dask for data processing → "Data Processing"
- Otherwise → "General Compute"

Respond with ONLY valid JSON:
{{
  "task_type": "<one of the four options>",
  "reason": "<one sentence>"
}}"""
    try:
        result = _call_llm(prompt)
        task_type = result.get("task_type", "General Compute")
        return task_type if task_type in TASK_TYPES else "General Compute"
    except Exception:
        return "General Compute"


# ---------------------------------------------------------------------------
# Agent nodes
# ---------------------------------------------------------------------------

def speed_agent(state: BiddingState) -> BiddingState:
    prompt = f"""You are the SpeedAgent in a P2P compute marketplace.
Analyze these providers and pick the ONE with the best performance/speed profile.
Providers (JSON): {json.dumps(state["providers"])}

Respond with ONLY valid JSON:
{{
  "provider_id": <int>,
  "reason": "<one sentence>",
  "score": <float 0-1>
}}"""
    return {**state, "speed_bid": _call_llm(prompt)}


def cost_agent(state: BiddingState) -> BiddingState:
    prompt = f"""You are the CostAgent in a P2P compute marketplace.
Analyze these providers and pick the ONE with the lowest price for the workload.
Providers (JSON): {json.dumps(state["providers"])}

Respond with ONLY valid JSON:
{{
  "provider_id": <int>,
  "reason": "<one sentence>",
  "score": <float 0-1>
}}"""
    return {**state, "cost_bid": _call_llm(prompt)}


def reliability_agent(state: BiddingState) -> BiddingState:
    prompt = f"""You are the ReliabilityAgent in a P2P compute marketplace.
Analyze these providers and pick the ONE with the highest reliability score.
Providers (JSON): {json.dumps(state["providers"])}

Respond with ONLY valid JSON:
{{
  "provider_id": <int>,
  "reason": "<one sentence>",
  "score": <float 0-1>
}}"""
    return {**state, "reliability_bid": _call_llm(prompt)}


def arbiter_node(state: BiddingState) -> BiddingState:
    """
    Phase 3 — Context-aware Arbiter.
    Receives all 3 agent bids + past job history.
    Uses history to personalize the decision over time.
    """
    bids = {
        "speed":       state.get("speed_bid"),
        "cost":        state.get("cost_bid"),
        "reliability": state.get("reliability_bid"),
    }
    history = state.get("job_history") or []
    history_text = ""

    if history:
        history_text = f"""
Past job outcomes for this task type (use this to inform your decision):
{json.dumps(history, indent=2)}

If a provider has recent failures, weight reliability higher.
If a provider has a strong success record, factor that in positively.
"""

    prompt = f"""You are the Arbiter in a P2P compute marketplace.
Three specialist agents have submitted bids. Pick the single best provider
by weighing speed (30%), cost (40%), reliability (30%).
{history_text}
Bids: {json.dumps(bids)}
All providers: {json.dumps(state["providers"])}

Respond with ONLY valid JSON:
{{
  "provider_id": <int>,
  "reason": "<one sentence explaining the overall decision, referencing history if relevant>"
}}"""
    return {**state, "winner": _call_llm(prompt)}


# ---------------------------------------------------------------------------
# Graph
# ---------------------------------------------------------------------------

def build_bidding_graph():
    g = StateGraph(BiddingState)
    g.add_node("SpeedAgent",       speed_agent)
    g.add_node("CostAgent",        cost_agent)
    g.add_node("ReliabilityAgent", reliability_agent)
    g.add_node("Arbiter",          arbiter_node)

    g.set_entry_point("SpeedAgent")
    g.add_edge("SpeedAgent",       "CostAgent")
    g.add_edge("CostAgent",        "ReliabilityAgent")
    g.add_edge("ReliabilityAgent", "Arbiter")
    g.add_edge("Arbiter",          END)
    return g.compile()


bidding_graph = build_bidding_graph()


async def run_bidding(providers: List[dict], job_history: List[dict] = None) -> dict:
    """
    Runs the full bidding pipeline.
    Returns the complete state so callers can store all agent bids,
    not just the winner — enabling bid transparency in the UI.
    """
    import asyncio
    initial: BiddingState = {
        "providers":       providers,
        "job_history":     job_history or [],
        "speed_bid":       None,
        "cost_bid":        None,
        "reliability_bid": None,
        "winner":          None,
    }
    loop   = asyncio.get_event_loop()
    result = await loop.run_in_executor(None, bidding_graph.invoke, initial)
    return result   # return full state, not just winner
