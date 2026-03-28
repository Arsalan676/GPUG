import httpx
import json
import logging

log = logging.getLogger("resourcex.vastai")

VASTAI_API = "https://console.vast.ai/api/v0/bundles/"
VASTAI_QUERY = json.dumps({
    "verified":  {"eq": True},
    "rentable":  {"eq": True},
    "num_gpus":  {"gte": 1},
    "dph_total": {"lte": 10.0},
})

TASK_MAP = {
    "H100":   "AI Training,Model Inference,Data Processing,General Compute",
    "A100":   "AI Training,Model Inference,Data Processing,General Compute",
    "A10":    "AI Training,Model Inference,Data Processing",
    "RTX 40": "AI Training,Model Inference,General Compute",
    "RTX 30": "Model Inference,General Compute",
    "T4":     "Model Inference,Data Processing",
    "V100":   "AI Training,Model Inference",
    "3090":   "AI Training,Model Inference,General Compute",
    "4090":   "AI Training,Model Inference,General Compute",
}

GEO_COORDS = {
    "US": (37.09,  -95.71),
    "DE": (51.17,   10.45),
    "GB": (55.38,   -3.44),
    "FR": (46.23,    2.21),
    "CA": (56.13, -106.35),
    "SG": ( 1.35,  103.82),
    "JP": (36.20,  138.25),
    "AU": (-25.27, 133.78),
    "NL": (52.13,    5.29),
    "SE": (60.13,   18.64),
    "PL": (51.92,   19.14),
    "RO": (45.94,   24.97),
    "IN": (20.59,   78.96),
}


def _infer_tasks(gpu_name: str) -> str:
    gpu_upper = (gpu_name or "").upper()
    for key, tasks in TASK_MAP.items():
        if key.upper() in gpu_upper:
            return tasks
    return "General Compute"


def _infer_coords(geolocation: str) -> tuple:
    if not geolocation:
        return (0.0, 0.0)
    code = geolocation.strip().upper()[-2:]
    return GEO_COORDS.get(code, (0.0, 0.0))


async def fetch_vastai_providers(limit: int = 25) -> list[dict]:
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(VASTAI_API, params={"q": VASTAI_QUERY})
            resp.raise_for_status()
            data = resp.json()
    except Exception as e:
        log.error("Vast.ai API fetch failed: %s", e)
        return []

    offers = data.get("offers", [])
    if not offers:
        log.warning("Vast.ai returned 0 offers")
        return []

    offers = sorted(offers, key=lambda x: x.get("reliability2", 0), reverse=True)[:limit]

    providers = []
    for o in offers:
        gpu_name    = o.get("gpu_name", "Unknown GPU")
        num_gpus    = o.get("num_gpus", 1)
        dph         = o.get("dph_total") or 1.0
        reliability = o.get("reliability2") or 0.8
        cpu_util    = o.get("cpu_util")    or 0.0
        gpu_util    = o.get("gpu_util")    or 0.0
        mem_util    = o.get("mem_util")    or 0.0
        geolocation = o.get("geolocation", "")
        machine_id  = o.get("machine_id") or o.get("id", 0)

        lat, lon = _infer_coords(geolocation)

        providers.append({
            "name":              f"VastAI-{machine_id}",
            "gpu_spec":          f"{gpu_name} ×{num_gpus}",
            "price":             round(float(dph), 4),
            "reliability_score": round(min(float(reliability), 1.0), 3),
            "supported_tasks":   _infer_tasks(gpu_name),
            "latitude":          lat,
            "longitude":         lon,
            "cpu_usage":         round(float(cpu_util), 1),
            "memory_usage":      round(float(mem_util), 1),
            "storage_usage":     0.0,
            "ping_url":          None,
            "status":            "online",
        })

    log.info("Fetched %d Vast.ai providers from live market", len(providers))
    return providers
