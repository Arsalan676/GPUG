import asyncio
import logging
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Depends, HTTPException
from fastapi.responses import HTMLResponse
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
# AUTOMATION 1 — Real async HTTP ping
# ---------------------------------------------------------------------------

async def ping_provider(provider: Provider) -> bool:
    """Ping provider's ping_url. Falls back to simulated result if not set."""
    if not provider.ping_url:
        import random
        return random.random() > 0.05  # 5% simulated failure when no URL configured

    try:
        async with httpx.AsyncClient(timeout=PING_TIMEOUT) as client:
            resp = await client.get(provider.ping_url)
            return resp.status_code == 200
    except Exception:
        return False


# ---------------------------------------------------------------------------
# AUTOMATION 2 — Dynamic reliability scoring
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
            log.warning("Provider %s crossed failure threshold → OFFLINE", provider.name)
            provider.status = "offline"


# ---------------------------------------------------------------------------
# Health-check + auto-migration loop (replaces the old random-flip version)
# ---------------------------------------------------------------------------

async def health_check_loop():
    from database import AsyncSessionLocal

    while True:
        await asyncio.sleep(HEALTH_CHECK_INTERVAL)
        async with AsyncSessionLocal() as db:
            try:
                providers_result = await db.execute(select(Provider))
                providers = providers_result.scalars().all()

                # AUTOMATION 1 + 2: real ping → dynamic score update
                for provider in providers:
                    alive = await ping_provider(provider)
                    update_reliability(provider, alive)

                await db.commit()

                # Auto-migration: jobs on offline providers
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
                            job.id, current_provider.name,
                        )
                        job.status = "migrating"
                        await db.commit()

                        online_result = await db.execute(
                            select(Provider).where(Provider.status == "online")
                        )
                        online_providers = online_result.scalars().all()

                        if not online_providers:
                            job.status = "failed"
                            await db.commit()
                            log.error("No online providers for Job %s", job.id)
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
                            "Job %s migrated → Provider %s. %s",
                            job.id, winner["provider_id"], winner.get("reason", ""),
                        )

            except Exception as exc:
                log.exception("Health-check loop error: %s", exc)


# ---------------------------------------------------------------------------
# AUTOMATION 3 — Job queue auto-drain
# ---------------------------------------------------------------------------

async def queue_drain_loop():
    """Watches for pending jobs and triggers bidding automatically every 5s."""
    from database import AsyncSessionLocal

    while True:
        await asyncio.sleep(5)
        async with AsyncSessionLocal() as db:
            try:
                result = await db.execute(select(Job).where(Job.status == "pending"))
                pending_jobs = result.scalars().all()

                if not pending_jobs:
                    continue

                online_result = await db.execute(
                    select(Provider).where(Provider.status == "online")
                )
                online_providers = online_result.scalars().all()

                if not online_providers:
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

                for job in pending_jobs:
                    log.info("Queue drain: auto-bidding for Job %s", job.id)
                    winner = await run_bidding(provider_dicts)
                    job.current_provider_id = winner["provider_id"]
                    job.status = "running"
                    await db.commit()
                    log.info(
                        "Job %s auto-assigned → Provider %s. %s",
                        job.id, winner["provider_id"], winner.get("reason", ""),
                    )

            except Exception as exc:
                log.exception("Queue drain loop error: %s", exc)

# ---------------------------------------------------------------------------
# App lifecycle
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    await _seed_providers()
    task = asyncio.create_task(health_check_loop())
    yield
    task.cancel()


async def _seed_providers():
    """Insert demo providers on first run."""
    from database import AsyncSessionLocal

    async with AsyncSessionLocal() as db:
        result = await db.execute(select(Provider))
        if result.scalars().first():
            return  # already seeded

        demo = [
            Provider(name="AlphaGPU", gpu_spec="A100 80GB", price=2.50, reliability_score=0.97),
            Provider(name="BetaCompute", gpu_spec="H100 80GB", price=3.80, reliability_score=0.99),
            Provider(name="GammaNode", gpu_spec="RTX 4090", price=1.20, reliability_score=0.88),
            Provider(name="DeltaFarm", gpu_spec="A10G 24GB", price=0.90, reliability_score=0.82),
        ]
        db.add_all(demo)
        await db.commit()
        log.info("Seeded %d demo providers", len(demo))


app = FastAPI(title="ResourceX Orchestrator", lifespan=lifespan)


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/providers")
async def list_providers(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Provider))
    return [
        {
            "id":                   p.id,
            "name":                 p.name,
            "gpu_spec":             p.gpu_spec,
            "price":                p.price,
            "reliability_score":    round(p.reliability_score, 3),
            "status":               p.status,
            "consecutive_failures": p.consecutive_failures,
        }
        for p in result.scalars().all()
    ]


@app.post("/jobs")
async def create_job(db: AsyncSession = Depends(get_db)):
    job = Job(status="pending")
    db.add(job)
    await db.commit()
    await db.refresh(job)
    # queue_drain_loop will auto-assign within 5 seconds
    return {"id": job.id, "status": job.status, "current_provider_id": job.current_provider_id}


@app.post("/jobs/{job_id}/bid")
async def trigger_bidding(job_id: int, db: AsyncSession = Depends(get_db)):
    """Manual override: force a bidding round for a specific job."""
    result = await db.execute(select(Job).where(Job.id == job_id))
    job = result.scalar_one_or_none()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    online_result = await db.execute(
        select(Provider).where(Provider.status == "online")
    )
    online_providers = online_result.scalars().all()

    if not online_providers:
        raise HTTPException(status_code=503, detail="No online providers available")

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
    await db.refresh(job)

    return {
        "job_id":               job.id,
        "status":               job.status,
        "assigned_provider_id": job.current_provider_id,
        "arbiter_reason":       winner.get("reason", ""),
    }


@app.get("/jobs")
async def list_jobs(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Job))
    return [
        {
            "id":                  j.id,
            "status":              j.status,
            "current_provider_id": j.current_provider_id,
        }
        for j in result.scalars().all()
    ]


@app.get("/", response_class=HTMLResponse)
async def dashboard():
    with open("index.html") as f:
        return f.read()
