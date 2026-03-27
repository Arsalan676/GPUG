"""
provider_agent.py — runs on the provider's machine.

Usage:
    pip install fastapi uvicorn psutil httpx
    ORCHESTRATOR_URL=http://<orchestrator-ip>:8000 python provider_agent.py
"""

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
# Config — set via environment variables
# ---------------------------------------------------------------------------

ORCHESTRATOR_URL  = os.environ.get("ORCHESTRATOR_URL", "http://127.0.0.1:8000")
PROVIDER_NAME     = os.environ.get("PROVIDER_NAME", platform.node())
PROVIDER_PRICE    = float(os.environ.get("PROVIDER_PRICE", "1.50"))
SUPPORTED_TASKS   = os.environ.get("SUPPORTED_TASKS", "AI Training,Data Processing")
LATITUDE          = float(os.environ.get("LATITUDE", "0.0"))
LONGITUDE         = float(os.environ.get("LONGITUDE", "0.0"))
AGENT_PORT        = int(os.environ.get("AGENT_PORT", "8001"))
HEARTBEAT_INTERVAL = 10  # seconds


# ---------------------------------------------------------------------------
# Hardware detection (runs once on startup)
# ---------------------------------------------------------------------------

def detect_gpu_spec() -> str:
    """Try nvidia-smi first, fall back to platform info."""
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
    mem   = psutil.virtual_memory()
    disk  = psutil.disk_usage("/")
    cpu   = psutil.cpu_freq()
    return {
        "gpu_spec":    detect_gpu_spec(),
        "cpu_cores":   psutil.cpu_count(logical=True),
        "cpu_speed":   f"{cpu.max / 1000:.1f} GHz" if cpu else "unknown",
        "ram_gb":      round(mem.total / (1024 ** 3), 1),
        "storage_gb":  round(disk.total / (1024 ** 3), 1),
    }


# ---------------------------------------------------------------------------
# Registration
# ---------------------------------------------------------------------------

async def register_with_orchestrator(provider_id_holder: list) -> None:
    specs    = detect_specs()
    ping_url = f"http://{_get_local_ip()}:{AGENT_PORT}"

    payload = {
        "name":             PROVIDER_NAME,
        "gpu_spec":         specs["gpu_spec"],
        "price":            PROVIDER_PRICE,
        "ping_url":         f"{ping_url}/health",
        "supported_tasks":  SUPPORTED_TASKS,
        "latitude":         LATITUDE,
        "longitude":        LONGITUDE,
    }

    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.post(f"{ORCHESTRATOR_URL}/providers/register", json=payload)
        data = resp.json()
        provider_id_holder.append(data["id"])
        print(f"[agent] Registered as Provider ID {data['id']} ({data['action']})")
        print(f"[agent] Specs: {specs}")


def _get_local_ip() -> str:
    import socket
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"


# ---------------------------------------------------------------------------
# Heartbeat loop — sends live utilization every 10 seconds
# ---------------------------------------------------------------------------

async def heartbeat_loop(provider_id_holder: list) -> None:
    await asyncio.sleep(5)  # wait for registration to complete

    while True:
        if provider_id_holder:
            provider_id = provider_id_holder[0]
            try:
                stats = {
                    "cpu_usage":     psutil.cpu_percent(interval=1),
                    "memory_usage":  psutil.virtual_memory().percent,
                    "storage_usage": psutil.disk_usage("/").percent,
                }
                async with httpx.AsyncClient(timeout=5) as client:
                    await client.post(
                        f"{ORCHESTRATOR_URL}/providers/{provider_id}/heartbeat",
                        json=stats,
                    )
                print(f"[agent] Heartbeat: CPU {stats['cpu_usage']}% | "
                      f"MEM {stats['memory_usage']}% | "
                      f"DISK {stats['storage_usage']}%")
            except Exception as e:
                print(f"[agent] Heartbeat failed: {e}")

        await asyncio.sleep(HEARTBEAT_INTERVAL)


# ---------------------------------------------------------------------------
# Execution endpoint — receives and runs scripts from the orchestrator
# ---------------------------------------------------------------------------

class ExecuteRequest(BaseModel):
    job_id:  int
    script:  str          # Python code as a string
    timeout: int = 300    # max seconds to run


@app.post("/execute")
async def execute_script(req: ExecuteRequest):
    """
    Receives a Python script from the orchestrator, runs it in a subprocess,
    and returns stdout/stderr + resource usage.
    """
    print(f"[agent] Executing Job {req.job_id}")
    loop = asyncio.get_event_loop()

    def _run():
        result = subprocess.run(
            [sys.executable, "-c", req.script],
            capture_output=True,
            text=True,
            timeout=req.timeout,
        )
        return result

    try:
        result = await loop.run_in_executor(None, _run)
        payload = {
            "job_id":      req.job_id,
            "success":     result.returncode == 0,
            "stdout":      result.stdout,
            "stderr":      result.stderr,
            "returncode":  result.returncode,
            "cpu_usage":   psutil.cpu_percent(),
            "memory_usage": psutil.virtual_memory().percent,
        }
        print(f"[agent] Job {req.job_id} done. returncode={result.returncode}")

        # Report result back to orchestrator
        async with httpx.AsyncClient(timeout=10) as client:
            await client.post(
                f"{ORCHESTRATOR_URL}/jobs/{req.job_id}/result",
                json=payload,
            )
        return payload

    except subprocess.TimeoutExpired:
        return JSONResponse(status_code=408, content={
            "job_id": req.job_id,
            "success": False,
            "error": "Execution timed out",
        })
    except Exception as e:
        return JSONResponse(status_code=500, content={
            "job_id": req.job_id,
            "success": False,
            "error": str(e),
        })


# ---------------------------------------------------------------------------
# Health endpoint — orchestrator pings this
# ---------------------------------------------------------------------------

@app.get("/health")
async def health():
    return {
        "status":         "ok",
        "cpu_usage":      psutil.cpu_percent(),
        "memory_usage":   psutil.virtual_memory().percent,
        "storage_usage":  psutil.disk_usage("/").percent,
    }


# ---------------------------------------------------------------------------
# App lifecycle
# ---------------------------------------------------------------------------

provider_id_holder = []   # mutable container so tasks can share the ID


@asynccontextmanager
async def lifespan(app: FastAPI):
    await register_with_orchestrator(provider_id_holder)
    task = asyncio.create_task(heartbeat_loop(provider_id_holder))
    yield
    task.cancel()


app = FastAPI(title="ResourceX Provider Agent", lifespan=lifespan)


# Re-attach routes after app is created
from fastapi import FastAPI as _FA  # noqa — routes already defined above


if __name__ == "__main__":
    uvicorn.run("provider_agent:app", host="0.0.0.0", port=AGENT_PORT, reload=False)
