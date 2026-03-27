import asyncio
import logging
import math
from contextlib import asynccontextmanager
from typing import Optional

import httpx
from fastapi import FastAPI, Depends, HTTPException, Query
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from database import get_db, init_db
from models import Provider, Job
from agents import run_bidding

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("resourcex")

HEALTH_CHECK_INTERVAL = 15  # seconds
PING_TIMEOUT          = 5   # seconds per provider ping
FAILURE_DECAY         = 0.05
FAILURE_RECOVER       = 0.02
OFFLINE_THRESHOLD     = 3   # consecutive failures before going offline


# ---------------------------------------------------------------------------
# Background health-check + auto-migration loop
# ---------------------------------------------------------------------------

async def health_check_loop():
    """
    Periodically checks every provider. If a provider goes offline and a job
    is currently assigned to it, auto-migrate that job to a new provider via
    the multi-agent bidding graph.
    """
    from database import AsyncSessionLocal

    while True:
        await asyncio.sleep(HEALTH_CHECK_INTERVAL)
        async with AsyncSessionLocal() as db:
            try:
                providers_result = await db.execute(select(Provider))
                providers = providers_result.scalars().all()

                for provider in providers:
                    # Simulate a health ping: randomly degrade providers
                    # In production, replace with an actual HTTP ping.
                    import random
                    if provider.status == "online" and random.random() < 0.05:
                        provider.status = "offline"
                        await db.commit()
                        log.warning("Provider %s went OFFLINE", provider.name)

                # Find jobs running on offline providers → auto-migrate
                jobs_result = await db.execute(
                    select(Job).where(Job.status == "running")
                )
                running_jobs = jobs_result.scalars().all()

                for job in running_jobs:
                    if job.current_provider_id is None:
                        continue
                    provider_result = await db.execute(
                        select(Provider).where(Provider.id == job.current_provider_id)
                    )
                    current_provider = provider_result.scalar_one_or_none()
                    if current_provider and current_provider.status == "offline":
                        log.info(
                            "AUTO-MIGRATION triggered for Job %s (provider %s offline)",
                            job.id,
                            current_provider.name,
                        )
                        job.status = "migrating"
                        await db.commit()

                        # Re-run bidding with online providers only
                        online_result = await db.execute(
                            select(Provider).where(Provider.status == "online")
                        )
                        online_providers = online_result.scalars().all()

                        if not online_providers:
                            job.status = "failed"
                            await db.commit()
                            log.error("No online providers available for Job %s", job.id)
                            continue

                        provider_dicts = [
                            {
                                "id": p.id,
                                "name": p.name,
                                "gpu_spec": p.gpu_spec,
                                "price": p.price,
                                "reliability_score": p.reliability_score,
                            }
                            for p in online_providers
                        ]

                        winner = await run_bidding(provider_dicts)
                        job.current_provider_id = winner["provider_id"]
                        job.status = "running"
                        await db.commit()
                        log.info(
                            "Job %s migrated to Provider %s. Reason: %s",
                            job.id,
                            winner["provider_id"],
                            winner.get("reason", ""),
                        )

            except Exception as exc:
                log.exception("Health-check loop error: %s", exc)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def haversine_km(lat1, lon1, lat2, lon2) -> float:
    """Straight-line distance between two GPS coords in km."""
    R = 6371
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlam = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlam / 2) ** 2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def provider_to_dict(p: Provider, user_lat=None, user_lon=None) -> dict:
    d = {
        "id":                   p.id,
        "name":                 p.name,
        "gpu_spec":             p.gpu_spec,
        "price":                p.price,
        "reliability_score":    round(p.reliability_score, 3),
        "supported_tasks":      p.supported_tasks or "",
        "latitude":             p.latitude,
        "longitude":            p.longitude,
    }
    if user_lat and user_lon and p.latitude and p.longitude:
        d["distance_km"] = round(haversine_km(user_lat, user_lon, p.latitude, p.longitude), 1)
    return d

# ---------------------------------------------------------------------------
# Automation 1 — Real async HTTP ping
# ---------------------------------------------------------------------------

async def ping_provider(provider: Provider) -> bool:
    if not provider.ping_url:
        import random
        return random.random() > 0.05

    try:
        async with httpx.AsyncClient(timeout=PING_TIMEOUT) as client:
            resp = await client.get(provider.ping_url)
            return resp.status_code == 200
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Automation 2 — Dynamic reliability scoring
# ---------------------------------------------------------------------------

def update_reliability(provider: Provider, alive: bool) -> None:
    if alive:
        provider.consecutive_failures = 0
        provider.reliability_score = min(1.0, provider.reliability_score + FAILURE_RECOVER)
        if provider.status == "offline":
            log.info("Provider %s recovered → ONLINE", provider.name)
            provider.status = "online"
    else:
        provider.consecutive_failures += 1
        provider.reliability_score = max(0.0, provider.reliability_score - FAILURE_DECAY)
        if provider.consecutive_failures >= OFFLINE_THRESHOLD and provider.status == "online":
            log.warning("Provider %s → OFFLINE (threshold reached)", provider.name)
            provider.status = "offline"



# ---------------------------------------------------------------------------
# Health check + auto-migration loop
# ---------------------------------------------------------------------------

async def health_check_loop():
    from database import AsyncSessionLocal

    while True:
        await asyncio.sleep(HEALTH_CHECK_INTERVAL)
        async with AsyncSessionLocal() as db:
            try:
                result = await db.execute(select(Provider))
                providers = result.scalars().all()

                for provider in providers:
                    alive = await ping_provider(provider)
                    update_reliability(provider, alive)
                await db.commit()

                jobs_result = await db.execute(select(Job).where(Job.status == "running"))
                for job in jobs_result.scalars().all():
                    if not job.current_provider_id:
                        continue
                    pr = await db.execute(select(Provider).where(Provider.id == job.current_provider_id))
                    current = pr.scalar_one_or_none()
                    if current and current.status == "offline":
                        log.info("AUTO-MIGRATION: Job %s provider %s offline", job.id, current.name)
                        await _do_migrate(job, db)

            except Exception as exc:
                log.exception("Health-check loop error: %s", exc)


async def _do_migrate(job: Job, db: AsyncSession) -> None:
    job.status = "migrating"
    await db.commit()

    online = await db.execute(select(Provider).where(Provider.status == "online"))
    online_providers = online.scalars().all()

    if not online_providers:
        job.status = "failed"
        await db.commit()
        log.error("No online providers — Job %s failed", job.id)
        return

    candidates = _filter_by_task(online_providers, job.task_type)
    winner = await run_bidding([provider_to_dict(p) for p in candidates])
    job.current_provider_id = winner["provider_id"]
    job.status = "running"
    await db.commit()
    log.info("Job %s migrated → Provider %s. %s", job.id, winner["provider_id"], winner.get("reason", ""))


# ---------------------------------------------------------------------------
# Automation 3 — Job queue auto-drain (task-type aware)
# ---------------------------------------------------------------------------

def _filter_by_task(providers: list, task_type: Optional[str]) -> list:
    """Filter providers by task type. Falls back to all if none match."""
    if not task_type:
        return providers
    matched = [p for p in providers if task_type in (p.supported_tasks or "")]
    return matched if matched else providers  # graceful fallback


async def queue_drain_loop():
    from database import AsyncSessionLocal

    while True:
        await asyncio.sleep(5)
        async with AsyncSessionLocal() as db:
            try:
                result = await db.execute(select(Job).where(Job.status == "pending"))
                pending_jobs = result.scalars().all()
                if not pending_jobs:
                    continue

                online = await db.execute(select(Provider).where(Provider.status == "online"))
                online_providers = online.scalars().all()
                if not online_providers:
                    continue

                for job in pending_jobs:
                    candidates = _filter_by_task(online_providers, job.task_type)
                    provider_dicts = [provider_to_dict(p) for p in candidates]
                    log.info("Queue drain: bidding for Job %s (task: %s)", job.id, job.task_type)
                    winner = await run_bidding(provider_dicts)
                    job.current_provider_id = winner["provider_id"]
                    job.status = "running"
                    await db.commit()
                    log.info("Job %s auto-assigned → Provider %s. %s",
                             job.id, winner["provider_id"], winner.get("reason", ""))

            except Exception as exc:
                log.exception("Queue drain loop error: %s", exc)

# ---------------------------------------------------------------------------
# App lifecycle
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    await _seed_providers()
    t1 = asyncio.create_task(health_check_loop())
    t2 = asyncio.create_task(queue_drain_loop())
    yield
    t1.cancel()
    t2.cancel()


async def _seed_providers():
    from database import AsyncSessionLocal

    async with AsyncSessionLocal() as db:
        result = await db.execute(select(Provider))
        if result.scalars().first():
            return

        demo = [
            Provider(name="AlphaGPU",    gpu_spec="A100 80GB",  price=2.50,
                     reliability_score=0.97, ping_url=None,
                     supported_tasks="AI Training,Data Processing",
                     latitude=21.2514, longitude=81.6296),
            Provider(name="BetaCompute", gpu_spec="H100 80GB",  price=3.80,
                     reliability_score=0.99, ping_url=None,
                     supported_tasks="AI Training,3D Rendering",
                     latitude=17.3850, longitude=78.4867),
            Provider(name="GammaNode",   gpu_spec="RTX 4090",   price=1.20,
                     reliability_score=0.88, ping_url=None,
                     supported_tasks="3D Rendering",
                     latitude=12.9716, longitude=77.5946),
            Provider(name="DeltaFarm",   gpu_spec="A10G 24GB",  price=0.90,
                     reliability_score=0.82, ping_url=None,
                     supported_tasks="Data Processing",
                     latitude=28.7041, longitude=77.1025),
        ]
        db.add_all(demo)
        await db.commit()
        log.info("Seeded %d demo providers", len(demo))


app = FastAPI(title="ResourceX Orchestrator", lifespan=lifespan)

# ---------------------------------------------------------------------------
# Provider registration — the new endpoint
# ---------------------------------------------------------------------------

class ProviderRegisterSchema(BaseModel):
    name: str
    gpu_spec: str
    price: float
    reliability_score: float = 0.80
    ping_url: Optional[str] = None
    supported_tasks: Optional[str] = None   # comma-separated: "AI Training,3D Rendering"
    latitude: Optional[float] = None
    longitude: Optional[float] = None


@app.post("/providers/register", status_code=201)
async def register_provider(data: ProviderRegisterSchema, db: AsyncSession = Depends(get_db)):
    """
    Self-registration endpoint. Providers call this on startup.
    If name already exists → updates the record and marks online.
    If new → creates a fresh provider.
    """
    result = await db.execute(select(Provider).where(Provider.name == data.name))
    existing = result.scalar_one_or_none()

    if existing:
        existing.gpu_spec         = data.gpu_spec
        existing.price            = data.price
        existing.ping_url         = data.ping_url
        existing.supported_tasks  = data.supported_tasks
        existing.latitude         = data.latitude
        existing.longitude        = data.longitude
        existing.status           = "online"
        existing.consecutive_failures = 0
        await db.commit()
        await db.refresh(existing)
        log.info("Provider %s re-registered (updated)", data.name)
        return {"id": existing.id, "action": "updated"}

    provider = Provider(
        name=data.name,
        gpu_spec=data.gpu_spec,
        price=data.price,
        reliability_score=data.reliability_score,
        ping_url=data.ping_url,
        supported_tasks=data.supported_tasks,
        latitude=data.latitude,
        longitude=data.longitude,
        status="online",
        consecutive_failures=0,
    )
    db.add(provider)
    await db.commit()
    await db.refresh(provider)
    log.info("Provider %s registered (new)", data.name)
    return {"id": provider.id, "action": "registered"}

# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/providers")
async def list_providers(
    task_type: Optional[str] = Query(None),
    user_lat: Optional[float] = Query(None),
    user_lon: Optional[float] = Query(None),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Provider))
    providers = result.scalars().all()

    if task_type:
        providers = [p for p in providers if task_type in (p.supported_tasks or "")]

    return [
        {**provider_to_dict(p, user_lat, user_lon), "status": p.status,
         "consecutive_failures": p.consecutive_failures}
        for p in providers
    ]


@app.post("/jobs")
async def create_job(
    task_type: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
):
    job = Job(status="pending", task_type=task_type)
    db.add(job)
    await db.commit()
    await db.refresh(job)
    return {"id": job.id, "status": job.status,
            "task_type": job.task_type, "current_provider_id": job.current_provider_id}


@app.post("/jobs/{job_id}/bid")
async def trigger_bidding(job_id: int, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Job).where(Job.id == job_id))
    job = result.scalar_one_or_none()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    online = await db.execute(select(Provider).where(Provider.status == "online"))
    online_providers = online.scalars().all()
    if not online_providers:
        raise HTTPException(status_code=503, detail="No online providers")

    candidates = _filter_by_task(online_providers, job.task_type)
    winner = await run_bidding([provider_to_dict(p) for p in candidates])
    job.current_provider_id = winner["provider_id"]
    job.status = "running"
    await db.commit()
    await db.refresh(job)

    return {
        "job_id":               job.id,
        "status":               job.status,
        "task_type":            job.task_type,
        "assigned_provider_id": job.current_provider_id,
        "arbiter_reason":       winner.get("reason", ""),
    }


@app.get("/jobs")
async def list_jobs(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Job))
    return [
        {"id": j.id, "status": j.status,
         "task_type": j.task_type, "current_provider_id": j.current_provider_id}
        for j in result.scalars().all()
    ]


@app.get("/", response_class=HTMLResponse)
async def dashboard():
    with open("index.html") as f:
        return f.read()