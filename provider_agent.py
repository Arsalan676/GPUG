"""
provider_agent.py — runs on the provider's machine.

Usage:
    pip install fastapi uvicorn psutil httpx
    python provider_agent.py --orchestrator http://<orchestrator-ip>:8000 --port 8001
"""

import argparse
import asyncio
import os
import platform
import subprocess
import sys
from contextlib import asynccontextmanager

import httpx
import psutil
import uvicorn
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from pydantic import BaseModel

# ---------------------------------------------------------------------------
# CLI args
# ---------------------------------------------------------------------------

parser = argparse.ArgumentParser(description="ResourceX Provider Agent")
parser.add_argument("--orchestrator", default=None)
parser.add_argument("--port",  type=int,   default=None)
parser.add_argument("--name",  default=None)
parser.add_argument("--price", type=float, default=None)
parser.add_argument("--tasks", default=None)
parser.add_argument("--lat",   type=float, default=None)
parser.add_argument("--lon",   type=float, default=None)
args = parser.parse_args()

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

ORCHESTRATOR_URL    = args.orchestrator or os.environ.get("ORCHESTRATOR_URL", "http://127.0.0.1:8000")
PROVIDER_NAME       = args.name         or os.environ.get("PROVIDER_NAME", platform.node())
PROVIDER_PRICE      = args.price        or float(os.environ.get("PROVIDER_PRICE", "1.50"))
SUPPORTED_TASKS     = args.tasks        or os.environ.get("SUPPORTED_TASKS", "AI Training,Data Processing")
LATITUDE            = args.lat          or float(os.environ.get("LATITUDE", "0.0"))
LONGITUDE           = args.lon          or float(os.environ.get("LONGITUDE", "0.0"))
AGENT_PORT          = args.port         or int(os.environ.get("AGENT_PORT", "8001"))
HEARTBEAT_INTERVAL  = 10
PRICING_INTERVAL    = 30
BASE_PRICE          = PROVIDER_PRICE    # original price — dynamic pricing adjusts around this

# ---------------------------------------------------------------------------
# Shared state
# ---------------------------------------------------------------------------

provider_id_holder: list = []

# ---------------------------------------------------------------------------
# Hardware detection
# ---------------------------------------------------------------------------

def detect_gpu_spec() -> str:
    try:
        result = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheaders"],
            capture_output=True, text=True, timeout=5
        )
        if result.returncode == 0:
            line = result.stdout.strip().split("\n")[0]
            name, mem = line.split(",")
            return f"{name.strip()} {mem.strip()}"
    except Exception:
        pass
    return f"CPU-only ({psutil.cpu_count()} cores)"


def detect_specs() -> dict:
    mem  = psutil.virtual_memory()
    disk = psutil.disk_usage("/")
    cpu  = psutil.cpu_freq()
    return {
        "gpu_spec":   detect_gpu_spec(),
        "cpu_cores":  psutil.cpu_count(logical=True),
        "cpu_speed":  f"{cpu.max / 1000:.1f} GHz" if cpu else "unknown",
        "ram_gb":     round(mem.total / (1024 ** 3), 1),
        "storage_gb": round(disk.total / (1024 ** 3), 1),
    }


def _get_local_ip() -> str:
    import socket
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"


# ---------------------------------------------------------------------------
# Registration
# ---------------------------------------------------------------------------

async def register_with_orchestrator() -> None:
    specs    = detect_specs()
    ping_url = f"http://{_get_local_ip()}:{AGENT_PORT}"

    payload = {
        "name":            PROVIDER_NAME,
        "gpu_spec":        specs["gpu_spec"],
        "price":           PROVIDER_PRICE,
        "ping_url":        f"{ping_url}/health",
        "supported_tasks": SUPPORTED_TASKS,
        "latitude":        LATITUDE,
        "longitude":       LONGITUDE,
    }

    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.post(f"{ORCHESTRATOR_URL}/providers/register", json=payload)
        data = resp.json()
        provider_id_holder.append(data["id"])
        print(f"[agent] Registered as Provider ID {data['id']} ({data.get('action', 'ok')})")
        print(f"[agent] Specs: {specs}")
        print(f"[agent] Orchestrator: {ORCHESTRATOR_URL} | Port: {AGENT_PORT}")


# ---------------------------------------------------------------------------
# Heartbeat loop
# ---------------------------------------------------------------------------

async def heartbeat_loop() -> None:
    await asyncio.sleep(5)

    while True:
        if provider_id_holder:
            try:
                stats = {
                    "cpu_usage":     psutil.cpu_percent(interval=1),
                    "memory_usage":  psutil.virtual_memory().percent,
                    "storage_usage": psutil.disk_usage("/").percent,
                }
                async with httpx.AsyncClient(timeout=5) as client:
                    await client.post(
                        f"{ORCHESTRATOR_URL}/providers/{provider_id_holder[0]}/heartbeat",
                        json=stats,
                    )
                print(f"[agent] Heartbeat — CPU {stats['cpu_usage']}% | "
                      f"MEM {stats['memory_usage']}% | "
                      f"DISK {stats['storage_usage']}%")
            except Exception as e:
                print(f"[agent] Heartbeat failed: {e}")

        await asyncio.sleep(HEARTBEAT_INTERVAL)


# ---------------------------------------------------------------------------
# Dynamic pricing loop — adjusts price based on current utilization
# ---------------------------------------------------------------------------

async def dynamic_pricing_loop() -> None:
    """
    High demand  (CPU > 70%) → price × 1.2   (charge more when busy)
    Normal       (30-70%)    → BASE_PRICE     (standard rate)
    Low demand   (CPU < 30%) → price × 0.9   (discount to attract jobs)
    """
    await asyncio.sleep(15)  # wait for registration

    while True:
        if provider_id_holder:
            cpu = psutil.cpu_percent(interval=1)
            mem = psutil.virtual_memory().percent

            if cpu > 70 or mem > 70:
                new_price = round(BASE_PRICE * 1.2, 2)
                reason    = f"high demand (CPU {cpu:.0f}%)"
            elif cpu < 30 and mem < 40:
                new_price = round(BASE_PRICE * 0.9, 2)
                reason    = f"low demand (CPU {cpu:.0f}%)"
            else:
                new_price = BASE_PRICE
                reason    = f"normal load (CPU {cpu:.0f}%)"

            try:
                async with httpx.AsyncClient(timeout=5) as client:
                    await client.post(
                        f"{ORCHESTRATOR_URL}/providers/{provider_id_holder[0]}/price",
                        json={"price": new_price},
                    )
                print(f"[agent] Dynamic pricing: ${new_price}/hr — {reason}")
            except Exception as e:
                print(f"[agent] Dynamic pricing update failed: {e}")

        await asyncio.sleep(PRICING_INTERVAL)


# ---------------------------------------------------------------------------
# App lifecycle
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    await register_with_orchestrator()
    t1 = asyncio.create_task(heartbeat_loop())
    t2 = asyncio.create_task(dynamic_pricing_loop())
    yield
    t1.cancel()
    t2.cancel()


# IMPORTANT: app must be defined BEFORE route decorators
app = FastAPI(title="ResourceX Provider Agent", lifespan=lifespan)


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

class ExecuteRequest(BaseModel):
    job_id:  int
    script:  str
    timeout: int = 300


@app.post("/execute")
async def execute_script(req: ExecuteRequest):
    print(f"[agent] Executing Job {req.job_id}")
    loop = asyncio.get_event_loop()

    def _run():
        return subprocess.run(
            [sys.executable, "-c", req.script],
            capture_output=True, text=True, timeout=req.timeout,
        )

    try:
        result = await loop.run_in_executor(None, _run)
        payload = {
            "job_id":       req.job_id,
            "success":      result.returncode == 0,
            "stdout":       result.stdout,
            "stderr":       result.stderr,
            "returncode":   result.returncode,
            "cpu_usage":    psutil.cpu_percent(),
            "memory_usage": psutil.virtual_memory().percent,
        }
        print(f"[agent] Job {req.job_id} done — returncode={result.returncode}")

        async with httpx.AsyncClient(timeout=10) as client:
            await client.post(
                f"{ORCHESTRATOR_URL}/jobs/{req.job_id}/result",
                json=payload,
            )
        return payload

    except subprocess.TimeoutExpired:
        return JSONResponse(status_code=408, content={
            "job_id": req.job_id, "success": False,
            "stdout": "", "stderr": "Execution timed out",
        })
    except Exception as e:
        return JSONResponse(status_code=500, content={
            "job_id": req.job_id, "success": False,
            "stdout": "", "stderr": str(e),
        })


class BidRequest(BaseModel):
    job_id:        int
    task_type:     str
    script:        str
    offered_price: float


@app.post("/bid")
async def evaluate_bid(req: BidRequest):
    """
    SellerAgent evaluates incoming job.
    Also handles auto-scheduling when CPU is high but not overloaded.
    """
    from agents import evaluate_job_as_seller

    cpu_usage = psutil.cpu_percent(interval=0.5)
    mem_usage = psutil.virtual_memory().percent

    # Auto-scheduling: busy but not fully overloaded
    if 70 < cpu_usage <= 85:
        wait_minutes = max(5, int((cpu_usage - 70) * 1.5))
        print(f"[agent] SellerAgent Job {req.job_id} → SCHEDULE in {wait_minutes}m "
              f"(CPU {cpu_usage:.0f}%)")
        return {
            "accept":        False,
            "schedule":      True,
            "wait_minutes":  wait_minutes,
            "reason":        f"High load ({cpu_usage:.0f}% CPU) — available in ~{wait_minutes} min",
            "counter_price": None,
        }

    provider_stats = {
        "gpu_spec":        detect_gpu_spec(),
        "cpu_usage":       cpu_usage,
        "memory_usage":    mem_usage,
        "storage_usage":   psutil.disk_usage("/").percent,
        "supported_tasks": SUPPORTED_TASKS,
        "price":           PROVIDER_PRICE,
        "credits":         0,
    }

    decision = evaluate_job_as_seller(
        task_type=req.task_type or "General Compute",
        script_preview=req.script or "",
        offered_price=req.offered_price,
        provider_stats=provider_stats,
        job_history=[],
    )

    print(f"[agent] SellerAgent Job {req.job_id} → "
          f"{'ACCEPT' if decision['accept'] else 'REJECT'} — {decision['reason']}")
    return decision


@app.get("/health")
async def health():
    return {
        "status":        "ok",
        "cpu_usage":     psutil.cpu_percent(),
        "memory_usage":  psutil.virtual_memory().percent,
        "storage_usage": psutil.disk_usage("/").percent,
    }


# ---------------------------------------------------------------------------
# Entrypoint
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    uvicorn.run("provider_agent:app", host="0.0.0.0", port=AGENT_PORT, reload=False)
