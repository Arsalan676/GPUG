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
    providers:       List[dict]
    job_history:     List[dict]
    speed_bid:       Optional[dict]
    cost_bid:        Optional[dict]
    reliability_bid: Optional[dict]
    winner:          Optional[dict]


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
# Phase 4 — Failure diagnosis agent
# LLM reads the error output and reasons about what went wrong.
# Returns a diagnosis + recommended action so the orchestrator
# can update provider flags and decide whether to retry.
# ---------------------------------------------------------------------------

DIAGNOSIS_ACTIONS = ["retry_different_provider", "retry_same_provider", "abort"]

def diagnose_failure(error: str, provider_name: str, task_type: str) -> dict:
    """
    Analyzes an execution failure and returns:
    - cause: what went wrong
    - action: what the orchestrator should do next
    - provider_fault: whether the provider caused the failure
    """
    prompt = f"""You are the DiagnosisAgent in a P2P GPU compute marketplace.
A job has failed on a provider. Analyze the error and decide what to do next.

Provider: {provider_name}
Task type: {task_type}
Error output:
{error[:2000]}

Classify the failure and recommend an action.

Possible actions:
- "retry_different_provider" — error is provider-side (out of memory, hardware fault, crash)
- "retry_same_provider"      — error is likely transient (timeout, network blip)
- "abort"                    — error is in the user's script (syntax error, import error)

Respond with ONLY valid JSON:
{{
  "cause": "<one sentence describing what went wrong>",
  "action": "<one of the three actions>",
  "provider_fault": <true|false>,
  "recommendation": "<one sentence on what should happen next>"
}}"""
    try:
        return _call_llm(prompt)
    except Exception:
        return {
            "cause":           "Unknown error",
            "action":          "retry_different_provider",
            "provider_fault":  True,
            "recommendation":  "Retry on a different provider",
        }

# ---------------------------------------------------------------------------
# SellerAgent — runs on the provider side via /bid endpoint
# Evaluates an incoming job and decides accept / reject / counter-price
# ---------------------------------------------------------------------------

def evaluate_job_as_seller(
    task_type: str,
    script_preview: str,
    offered_price: float,
    provider_stats: dict,
    job_history: list,
) -> dict:
    """
    SellerAgent evaluates an incoming job from the provider's perspective.

    provider_stats keys: gpu_spec, cpu_usage, memory_usage, storage_usage,
                         supported_tasks, price, credits
    job_history:         last 5 outcomes for this task_type

    Returns:
        {
          "accept":        bool,
          "reason":        str,
          "counter_price": float | None   # None = accept at offered_price
        }
    """
    history_text = ""
    if job_history:
        history_text = f"""
Recent job history for task type '{task_type}':
{json.dumps(job_history, indent=2)}
Use this to judge whether this type of job tends to run well.
"""

    prompt = f"""You are the SellerAgent for a GPU provider in a P2P compute marketplace.
A buyer has submitted a job. Evaluate whether you should accept it.

Provider hardware & current state:
{json.dumps(provider_stats, indent=2)}

Incoming job:
- Task type: {task_type}
- Offered price: ${offered_price}/hr
- Script preview (first 500 chars):
{script_preview[:500]}
{history_text}

Decision rules:
- Reject if cpu_usage > 85 or memory_usage > 90 (overloaded)
- Reject if task_type is not in supported_tasks
- Reject if the script looks like it needs more VRAM than your GPU has
- Accept if price >= your listed price
- Counter-price (higher) if you are in high demand (cpu_usage > 60) but can still handle it
- Accept at offered_price if utilization is low and job fits your hardware

Respond with ONLY valid JSON:
{{
  "accept": <true|false>,
  "reason": "<one sentence>",
  "counter_price": <float or null>
}}"""
    try:
        result = _call_llm(prompt)
        # Validate
        if not isinstance(result.get("accept"), bool):
            result["accept"] = True
        if result.get("counter_price") is not None:
            result["counter_price"] = float(result["counter_price"])
        return result
    except Exception:
        return {"accept": True, "reason": "Fallback accept", "counter_price": None}

# ---------------------------------------------------------------------------
# NegotiationAgent — broker between buyer budget and provider price
# ---------------------------------------------------------------------------

def negotiate_price(
    job_budget: Optional[float],
    provider_name: str,
    provider_price: float,
    provider_stats: dict,
    task_type: str,
    rejection_reason: str,
) -> dict:
    """
    NegotiationAgent proposes a compromise price when a provider rejected a job.

    Returns:
        {
          "proposed_price": float,
          "justification":  str,
          "viable":         bool   # False = gap too large, don't bother asking
        }
    """
    budget_text = f"${job_budget:.2f}/hr" if job_budget else "not specified (use market rate)"

    prompt = f"""You are the NegotiationAgent in a P2P GPU compute marketplace.
A provider rejected a job. Your goal is to find a compromise price both sides can accept.

Provider: {provider_name}
Provider's listed price: ${provider_price:.2f}/hr
Provider's rejection reason: {rejection_reason}
Provider's current state:
{json.dumps(provider_stats, indent=2)}

Buyer's budget: {budget_text}
Task type: {task_type}

Your job:
- Propose a fair compromise price between the buyer's budget and provider's listed price
- If buyer has no budget, propose a small discount (5-10%) to incentivise the provider to accept
- Mark viable=false if the gap is more than 50% (not worth negotiating)
- Mark viable=false if the rejection was due to hardware mismatch (price won't fix that)
- Mark viable=true if the rejection was price-related and a middle ground exists

Respond with ONLY valid JSON:
{{
  "proposed_price": <float>,
  "justification": "<one sentence explaining the proposed price>",
  "viable": <true|false>
}}"""
    try:
        result = _call_llm(prompt)
        result["proposed_price"] = float(result.get("proposed_price", provider_price))
        if not isinstance(result.get("viable"), bool):
            result["viable"] = True
        return result
    except Exception:
        return {
            "proposed_price": provider_price,
            "justification":  "Fallback — offering listed price",
            "viable":         True,
        }
    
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
    bids = {
        "speed":       state.get("speed_bid"),
        "cost":        state.get("cost_bid"),
        "reliability": state.get("reliability_bid"),
    }
    history      = state.get("job_history") or []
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
    return result
