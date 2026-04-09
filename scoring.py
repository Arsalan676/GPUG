import math

GPU_TIERS = {
    "H100":          1.00,
    "A100":          0.85,
    "RTX PRO 6000":  0.80,
    "RTX 4090":      0.75,
    "4090":          0.75,
    "RTX 4080":      0.65,
    "A10":           0.60,
    "RTX 3090":      0.55,
    "3090":          0.55,
    "V100":          0.50,
    "T4":            0.35,
    "RTX 3080":      0.45,
    "RTX 3070":      0.40,
    "A6000":         0.78,
    "A5000":         0.65,
    "A4000":         0.55,
}

WEIGHTS = {
    "cost":        0.40,
    "speed":       0.25,
    "reliability": 0.20,
    "load":        0.10,
    "distance":    0.05,
}


def _gpu_tier(gpu_spec: str) -> float:
    spec_upper = (gpu_spec or "").upper()
    for key, score in GPU_TIERS.items():
        if key.upper() in spec_upper:
            return score
    return 0.30


def _load_factor(cpu_usage: float, memory_usage: float) -> float:
    return (float(cpu_usage) + float(memory_usage)) / 200.0


def _demand_factor(pending_jobs: int, online_providers: int) -> float:
    if online_providers == 0:
        return 0.0
    ratio = pending_jobs / max(online_providers, 1)
    return min(0.5, ratio * 0.1)


def _normalize(values: list) -> list:
    mn, mx = min(values), max(values)
    if mx == mn:
        return [1.0] * len(values)
    return [(v - mn) / (mx - mn) for v in values]


def score_providers(
    providers: list[dict],
    pending_jobs: int = 0,
    online_providers: int = 1,
) -> list[dict]:
    if not providers:
        return providers

    demand = _demand_factor(pending_jobs, online_providers)

    for p in providers:
        base_price         = float(p.get("price", 1.0))
        p["effective_price"] = round(base_price * (1 + demand), 4)
        p["demand_factor"]   = round(demand, 4)

    prices        = [p["effective_price"] for p in providers]
    gpu_tiers     = [_gpu_tier(p.get("gpu_spec", "")) for p in providers]
    reliabilities = [float(p.get("reliability_score", 0.8)) for p in providers]
    loads         = [_load_factor(p.get("cpu_usage", 0), p.get("memory_usage", 0)) for p in providers]

    inv_prices    = [1.0 / max(pr, 0.01) for pr in prices]
    n_cost        = _normalize(inv_prices)
    n_speed       = _normalize(gpu_tiers)
    n_reliability = _normalize(reliabilities)
    n_load_raw    = _normalize(loads)
    n_load        = [1.0 - l for l in n_load_raw]

    for i, p in enumerate(providers):
        p["composite_score"] = round(
            WEIGHTS["cost"]        * n_cost[i] +
            WEIGHTS["speed"]       * n_speed[i] +
            WEIGHTS["reliability"] * n_reliability[i] +
            WEIGHTS["load"]        * n_load[i],
            4,
        )

    providers.sort(key=lambda p: p["composite_score"], reverse=True)
    return providers
