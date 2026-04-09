import asyncio
import datetime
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
from models import Provider, Job, BiddingResult, JobHistory
from agents import run_bidding, detect_task_type, diagnose_failure, evaluate_job_as_seller, negotiate_price
import vastai_sync
import scoring

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("resourcex")

HEALTH_CHECK_INTERVAL   = 15
PING_TIMEOUT            = 5
FAILURE_DECAY           = 0.05
FAILURE_RECOVER         = 0.02
OFFLINE_THRESHOLD       = 3
CPU_OVERLOAD            = 85.0
MEMORY_OVERLOAD         = 90.0
MAX_RETRIES             = 3
SCHEDULE_CHECK_INTERVAL = 60
VASTAI_SYNC_INTERVAL    = 300


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def haversine_km(lat1, lon1, lat2, lon2) -> float:
    R = 6371
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlam = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlam / 2) ** 2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def provider_to_dict(p: Provider, user_lat=None, user_lon=None) -> dict:
    d = {
        "id":                p.id,
        "name":              p.name,
        "gpu_spec":          p.gpu_spec,
        "price":             p.price,
        "reliability_score": round(p.reliability_score, 3),
        "supported_tasks":   p.supported_tasks or "",
        "latitude":          p.latitude,
        "longitude":         p.longitude,
        "cpu_usage":         p.cpu_usage or 0,
        "memory_usage":      p.memory_usage or 0,
        "storage_usage":     p.storage_usage or 0,
    }
    if user_lat and user_lon and p.latitude and p.longitude:
        d["distance_km"] = round(haversine_km(user_lat, user_lon, p.latitude, p.longitude), 1)
    return d


def _filter_by_task(providers: list, task_type: Optional[str]) -> list:
    if not task_type:
        return providers
    matched = [p for p in providers if task_type in (p.supported_tasks or "")]
    return matched if matched else providers


def _filter_overloaded(providers: list) -> list:
    available = [
        p for p in providers
        if (p.cpu_usage or 0) < CPU_OVERLOAD
        and (p.memory_usage or 0) < MEMORY_OVERLOAD
    ]
    return available if available else providers


def _filter_excluded(providers: list, excluded: str) -> list:
    if not excluded:
        return providers
    excluded_ids = {int(x) for x in excluded.split(",") if x.strip().isdigit()}
    filtered = [p for p in providers if p.id not in excluded_ids]
    return filtered if filtered else providers


# ---------------------------------------------------------------------------
# Phase 3 helpers
# ---------------------------------------------------------------------------

async def _get_job_history(task_type: Optional[str], db: AsyncSession) -> list:
    query = select(JobHistory).order_by(JobHistory.id.desc()).limit(5)
    if task_type:
        query = (
            select(JobHistory)
            .where(JobHistory.task_type == task_type)
            .order_by(JobHistory.id.desc())
            .limit(5)
        )
    result = await db.execute(query)
    return [
        {
            "provider_id": r.provider_id,
            "task_type":   r.task_type,
            "outcome":     r.outcome,
            "reason":      r.reason,
        }
        for r in result.scalars().all()
    ]


async def _save_bidding_result(job_id: int, bid_state: dict, db: AsyncSession) -> None:
    speed = bid_state.get("speed_bid") or {}
    cost  = bid_state.get("cost_bid") or {}
    rel   = bid_state.get("reliability_bid") or {}
    win   = bid_state.get("winner") or {}
    db.add(BiddingResult(
        job_id             = job_id,
        speed_agent_pick   = speed.get("provider_id"),
        speed_reason       = speed.get("reason"),
        cost_agent_pick    = cost.get("provider_id"),
        cost_reason        = cost.get("reason"),
        reliability_pick   = rel.get("provider_id"),
        reliability_reason = rel.get("reason"),
        arbiter_pick       = win.get("provider_id"),
        arbiter_reason     = win.get("reason"),
    ))
    await db.commit()


async def _save_job_history(job: Job, outcome: str, reason: str, db: AsyncSession) -> None:
    if not job.current_provider_id:
        return
    db.add(JobHistory(
        job_id      = job.id,
        provider_id = job.current_provider_id,
        task_type   = job.task_type,
        outcome     = outcome,
        reason      = reason,
    ))
    await db.commit()


# ---------------------------------------------------------------------------
# Automation 1 — Real async HTTP ping
# ---------------------------------------------------------------------------

async def ping_provider(provider: Provider) -> bool:
    if not provider.ping_url:
        return True   # Vast.ai + demo providers assumed alive, synced separately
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
            log.warning("Provider %s → OFFLINE", provider.name)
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
                for provider in result.scalars().all():
                    alive = await ping_provider(provider)
                    update_reliability(provider, alive)
                await db.commit()

                jobs_result = await db.execute(select(Job).where(Job.status == "running"))
                for job in jobs_result.scalars().all():
                    if not job.current_provider_id:
                        continue
                    pr = await db.execute(
                        select(Provider).where(Provider.id == job.current_provider_id)
                    )
                    current = pr.scalar_one_or_none()
                    if current and current.status == "offline":
                        log.info("AUTO-MIGRATION: Job %s provider %s offline", job.id, current.name)
                        await _save_job_history(job, "migrated",
                            f"Provider {current.name} went offline", db)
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
        await _save_job_history(job, "failed", "No online providers available", db)
        return

    candidates = _filter_excluded(
        _filter_overloaded(_filter_by_task(online_providers, job.task_type)),
        job.excluded_providers or ""
    )

    accepted, rejected, scheduled = await broadcast_for_seller_bids(candidates, job)

    if not accepted and rejected:
        log.info("Migration Job %s: all rejected — NegotiationAgent starting", job.id)
        accepted = await _negotiate_with_providers(rejected, job)

    if not accepted:
        job.status = "failed"
        await db.commit()
        await _save_job_history(job, "failed", "No providers accepted after negotiation", db)
        return

    accepted_dicts = []
    for p, eff_price in accepted:
        d = provider_to_dict(p)
        d["price"] = eff_price
        accepted_dicts.append(d)

    accepted_dicts = scoring.score_providers(
        accepted_dicts,
        pending_jobs=1,
        online_providers=len(accepted_dicts),
    )

    history   = await _get_job_history(job.task_type, db)
    bid_state = await run_bidding(accepted_dicts, history)
    winner    = bid_state["winner"]

    job.current_provider_id = winner["provider_id"]
    job.status = "running"
    await db.commit()
    await _save_bidding_result(job.id, bid_state, db)

    if job.script:
        await _send_to_provider(job, winner["provider_id"], db)


# ---------------------------------------------------------------------------
# Automation 3 — Job queue auto-drain
# ---------------------------------------------------------------------------

async def queue_drain_loop():
    from database import AsyncSessionLocal

    while True:
        await asyncio.sleep(30)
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
                    candidates = _filter_excluded(
                        _filter_overloaded(_filter_by_task(online_providers, job.task_type)),
                        job.excluded_providers or ""
                    )

                    accepted, rejected, scheduled = await broadcast_for_seller_bids(candidates, job)

                    if not accepted:
                        if scheduled:
                            max_wait = max(w for _, w in scheduled)
                            job.scheduled_for = (
                                datetime.datetime.utcnow()
                                + datetime.timedelta(minutes=max_wait)
                            )
                            job.status = "scheduled"
                            await db.commit()
                            log.info(
                                "Job %s scheduled — providers busy, retrying in %d min",
                                job.id, max_wait
                            )
                            continue

                        if rejected:
                            log.info("Job %s: all providers rejected — NegotiationAgent starting", job.id)
                            accepted = await _negotiate_with_providers(rejected, job)

                        if not accepted:
                            log.warning("Job %s: negotiation failed — staying pending", job.id)
                            continue

                    accepted_dicts = []
                    for p, eff_price in accepted:
                        d = provider_to_dict(p)
                        d["price"] = eff_price
                        accepted_dicts.append(d)

                    accepted_dicts = scoring.score_providers(
                        accepted_dicts,
                        pending_jobs=len(pending_jobs),
                        online_providers=len(online_providers),
                    )

                    history   = await _get_job_history(job.task_type, db)
                    bid_state = await run_bidding(accepted_dicts, history)
                    winner    = bid_state["winner"]

                    job.current_provider_id = winner["provider_id"]
                    job.status = "running"
                    await db.commit()
                    await _save_bidding_result(job.id, bid_state, db)
                    log.info("Job %s assigned → Provider %s (score: %s)",
                             job.id, winner["provider_id"],
                             next((p.get("composite_score") for p in accepted_dicts if p["id"] == winner["provider_id"]), "n/a"))

                    if job.script:
                        await _send_to_provider(job, winner["provider_id"], db)

            except Exception as exc:
                log.exception("Queue drain loop error: %s", exc)


# ---------------------------------------------------------------------------
# Automation 4 — Schedule drain loop
# ---------------------------------------------------------------------------

async def schedule_drain_loop():
    from database import AsyncSessionLocal

    while True:
        await asyncio.sleep(SCHEDULE_CHECK_INTERVAL)
        async with AsyncSessionLocal() as db:
            try:
                now = datetime.datetime.utcnow()
                result = await db.execute(
                    select(Job).where(
                        Job.status == "scheduled",
                        Job.scheduled_for <= now,
                    )
                )
                jobs = result.scalars().all()
                for job in jobs:
                    job.status        = "pending"
                    job.scheduled_for = None
                    log.info("Job %s re-queued from scheduled state", job.id)
                if jobs:
                    await db.commit()
            except Exception as exc:
                log.exception("Schedule drain loop error: %s", exc)


# ---------------------------------------------------------------------------
# Automation 5 — Vast.ai live market sync
# ---------------------------------------------------------------------------

async def vastai_sync_loop():
    from database import AsyncSessionLocal

    while True:
        async with AsyncSessionLocal() as db:
            try:
                market_providers = await vastai_sync.fetch_vastai_providers(limit=25)
                added = 0
                updated = 0
                for pdata in market_providers:
                    result = await db.execute(
                        select(Provider).where(Provider.name == pdata["name"])
                    )
                    existing = result.scalar_one_or_none()
                    if existing:
                        existing.price             = pdata["price"]
                        existing.reliability_score = pdata["reliability_score"]
                        existing.cpu_usage         = pdata["cpu_usage"]
                        existing.memory_usage      = pdata["memory_usage"]
                        existing.status            = pdata["status"]
                        updated += 1
                    else:
                        db.add(Provider(
                            name                 = pdata["name"],
                            gpu_spec             = pdata["gpu_spec"],
                            price                = pdata["price"],
                            reliability_score    = pdata["reliability_score"],
                            supported_tasks      = pdata["supported_tasks"],
                            latitude             = pdata["latitude"],
                            longitude            = pdata["longitude"],
                            cpu_usage            = pdata["cpu_usage"],
                            memory_usage         = pdata["memory_usage"],
                            storage_usage        = pdata["storage_usage"],
                            ping_url             = None,
                            status               = "online",
                            consecutive_failures = 0,
                        ))
                        added += 1
                await db.commit()
                log.info("Vast.ai sync: +%d new, %d updated", added, updated)
            except Exception as exc:
                log.exception("Vast.ai sync loop error: %s", exc)
        await asyncio.sleep(VASTAI_SYNC_INTERVAL)


# ---------------------------------------------------------------------------
# Send script to provider agent
# ---------------------------------------------------------------------------

async def _send_to_provider(job: Job, provider_id: int, db: AsyncSession) -> None:
    from database import AsyncSessionLocal

    async with AsyncSessionLocal() as fresh_db:
        pr = await fresh_db.execute(select(Provider).where(Provider.id == provider_id))
        provider = pr.scalar_one_or_none()

        if not provider or not provider.ping_url:
            log.warning("Job %s: provider %s has no agent — simulating completion",
                        job.id, provider.name if provider else "unknown")
            async with AsyncSessionLocal() as sim_db:
                sim_job = await sim_db.execute(select(Job).where(Job.id == job.id))
                j = sim_job.scalar_one_or_none()
                if j:
                    j.status = "completed"
                    j.result = f"[Simulated] Job executed on {provider.name if provider else 'unknown'}."
                    await sim_db.commit()
            return

        execute_url = provider.ping_url.replace("/health", "/execute")
        try:
            async with httpx.AsyncClient(timeout=30) as client:
                await client.post(execute_url, json={
                    "job_id":  job.id,
                    "script":  job.script,
                    "timeout": 300,
                })
            log.info("Job %s script sent to Provider %s", job.id, provider.name)
        except Exception as e:
            log.error("Job %s failed to send to Provider %s: %s", job.id, provider.name, e)


# ---------------------------------------------------------------------------
# SellerAgent broadcast
# ---------------------------------------------------------------------------

async def broadcast_for_seller_bids(
    providers: list, job: Job
) -> tuple[list, list, list]:
    accepted  = []
    rejected  = []
    scheduled = []

    async def _ask_one(provider):
        if not provider.ping_url:
            accepted.append((provider, provider.price))
            return

        bid_url = provider.ping_url.replace("/health", "/bid")
        try:
            async with httpx.AsyncClient(timeout=5) as client:
                resp = await client.post(bid_url, json={
                    "job_id":        job.id,
                    "task_type":     job.task_type or "General Compute",
                    "script":        job.script or "",
                    "offered_price": provider.price,
                })
            data = resp.json()

            if data.get("accept"):
                effective_price = data.get("counter_price") or provider.price
                log.info("SellerAgent %s ACCEPTED Job %s at $%.2f — %s",
                         provider.name, job.id, effective_price, data.get("reason", ""))
                accepted.append((provider, effective_price))

            elif data.get("schedule"):
                wait = data.get("wait_minutes") or 10
                log.info("SellerAgent %s SCHEDULED Job %s in %d min — %s",
                         provider.name, job.id, wait, data.get("reason", ""))
                scheduled.append((provider, wait))

            else:
                reason = data.get("reason", "No reason given")
                log.info("SellerAgent %s REJECTED Job %s — %s", provider.name, job.id, reason)
                rejected.append((provider, reason))

        except Exception:
            accepted.append((provider, provider.price))

    await asyncio.gather(*[_ask_one(p) for p in providers])

    if not accepted and not rejected and not scheduled:
        log.warning("No providers responded for Job %s — using all candidates", job.id)
        return [(p, p.price) for p in providers], [], []

    return accepted, rejected, scheduled


# ---------------------------------------------------------------------------
# NegotiationAgent
# ---------------------------------------------------------------------------

async def _negotiate_with_providers(rejected: list, job: Job) -> list:
    negotiated = []

    async def _try_negotiate(provider, rejection_reason):
        provider_stats = {
            "gpu_spec":        provider.gpu_spec,
            "cpu_usage":       provider.cpu_usage or 0,
            "memory_usage":    provider.memory_usage or 0,
            "storage_usage":   provider.storage_usage or 0,
            "supported_tasks": provider.supported_tasks or "",
            "price":           provider.price,
        }

        loop     = asyncio.get_event_loop()
        proposal = await loop.run_in_executor(
            None, negotiate_price,
            job.budget, provider.name, provider.price,
            provider_stats, job.task_type or "General Compute", rejection_reason,
        )

        if not proposal.get("viable"):
            log.info("NegotiationAgent: gap too large for Provider %s — skipping", provider.name)
            return

        proposed_price = proposal["proposed_price"]
        log.info("NegotiationAgent proposing $%.2f to Provider %s — %s",
                 proposed_price, provider.name, proposal["justification"])

        if not provider.ping_url:
            negotiated.append((provider, proposed_price))
            return

        bid_url = provider.ping_url.replace("/health", "/bid")
        try:
            async with httpx.AsyncClient(timeout=5) as client:
                resp = await client.post(bid_url, json={
                    "job_id":        job.id,
                    "task_type":     job.task_type or "General Compute",
                    "script":        job.script or "",
                    "offered_price": proposed_price,
                })
            data = resp.json()
            if data.get("accept"):
                final_price = data.get("counter_price") or proposed_price
                log.info("NegotiationAgent: Provider %s ACCEPTED at $%.2f", provider.name, final_price)
                negotiated.append((provider, final_price))
            else:
                log.info("NegotiationAgent: Provider %s still rejected at $%.2f",
                         provider.name, proposed_price)
        except Exception as e:
            log.warning("NegotiationAgent: could not reach Provider %s — %s", provider.name, e)

    await asyncio.gather(*[_try_negotiate(p, r) for p, r in rejected])
    return negotiated


# ---------------------------------------------------------------------------
# App lifecycle
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    await _seed_providers()
    t1 = asyncio.create_task(health_check_loop())
    t2 = asyncio.create_task(queue_drain_loop())
    t3 = asyncio.create_task(schedule_drain_loop())
    t4 = asyncio.create_task(vastai_sync_loop())
    yield
    t1.cancel()
    t2.cancel()
    t3.cancel()
    t4.cancel()


async def _seed_providers():
    from database import AsyncSessionLocal

    async with AsyncSessionLocal() as db:
        result = await db.execute(select(Provider))
        if result.scalars().first():
            local_check = await db.execute(
                select(Provider).where(Provider.name == "LocalNode")
            )
            if not local_check.scalar_one_or_none():
                db.add(Provider(
                    name="LocalNode", gpu_spec="Local Machine", price=1.00,
                    reliability_score=0.90,
                    ping_url="http://localhost:9001/health",
                    supported_tasks="AI Training,Data Processing,Model Inference,General Compute",
                    latitude=0.0, longitude=0.0,
                    status="online", consecutive_failures=0,
                ))
                await db.commit()
                log.info("Added LocalNode → localhost:9001")
            return

        demo = [
            Provider(name="AlphaGPU",    gpu_spec="A100 80GB",  price=2.50,
                     reliability_score=0.97, ping_url=None,
                     supported_tasks="AI Training,Data Processing",
                     latitude=21.2514, longitude=81.6296),
            Provider(name="BetaCompute", gpu_spec="H100 80GB",  price=3.80,
                     reliability_score=0.99, ping_url=None,
                     supported_tasks="AI Training,Data Processing",
                     latitude=17.3850, longitude=78.4867),
            Provider(name="GammaNode",   gpu_spec="RTX 4090",   price=1.20,
                     reliability_score=0.88, ping_url=None,
                     supported_tasks="AI Training,Data Processing",
                     latitude=12.9716, longitude=77.5946),
            Provider(name="DeltaFarm",   gpu_spec="A10G 24GB",  price=0.90,
                     reliability_score=0.82, ping_url=None,
                     supported_tasks="Data Processing",
                     latitude=28.7041, longitude=77.1025),
            Provider(name="LocalNode",   gpu_spec="Local Machine", price=1.00,
                     reliability_score=0.90,
                     ping_url="http://localhost:9001/health",
                     supported_tasks="AI Training,Data Processing,Model Inference,General Compute",
                     latitude=0.0, longitude=0.0,
                     status="online", consecutive_failures=0),
        ]
        db.add_all(demo)
        await db.commit()
        log.info("Seeded %d demo providers (including LocalNode)", len(demo))


app = FastAPI(title="ResourceX Orchestrator", lifespan=lifespan)


# ---------------------------------------------------------------------------
# Provider registration
# ---------------------------------------------------------------------------

class ProviderRegisterSchema(BaseModel):
    name:              str
    gpu_spec:          str
    price:             float
    reliability_score: float = 0.80
    ping_url:          Optional[str]   = None
    supported_tasks:   Optional[str]   = None
    latitude:          Optional[float] = None
    longitude:         Optional[float] = None


@app.post("/providers/register", status_code=201)
async def register_provider(data: ProviderRegisterSchema, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Provider).where(Provider.name == data.name))
    existing = result.scalar_one_or_none()

    if existing:
        existing.gpu_spec             = data.gpu_spec
        existing.price                = data.price
        existing.ping_url             = data.ping_url
        existing.supported_tasks      = data.supported_tasks
        existing.latitude             = data.latitude
        existing.longitude            = data.longitude
        existing.status               = "online"
        existing.consecutive_failures = 0
        await db.commit()
        await db.refresh(existing)
        return {"id": existing.id, "action": "updated"}

    provider = Provider(
        name=data.name, gpu_spec=data.gpu_spec, price=data.price,
        reliability_score=data.reliability_score, ping_url=data.ping_url,
        supported_tasks=data.supported_tasks, latitude=data.latitude,
        longitude=data.longitude, status="online", consecutive_failures=0,
    )
    db.add(provider)
    await db.commit()
    await db.refresh(provider)
    return {"id": provider.id, "action": "registered"}


# ---------------------------------------------------------------------------
# Heartbeat
# ---------------------------------------------------------------------------

class HeartbeatSchema(BaseModel):
    cpu_usage:     float
    memory_usage:  float
    storage_usage: float


@app.post("/providers/{provider_id}/heartbeat")
async def provider_heartbeat(
    provider_id: int,
    data: HeartbeatSchema,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Provider).where(Provider.id == provider_id))
    provider = result.scalar_one_or_none()
    if not provider:
        raise HTTPException(status_code=404, detail="Provider not found")

    provider.cpu_usage     = data.cpu_usage
    provider.memory_usage  = data.memory_usage
    provider.storage_usage = data.storage_usage

    if data.cpu_usage > CPU_OVERLOAD or data.memory_usage > MEMORY_OVERLOAD:
        provider.reliability_score = max(0.0, provider.reliability_score - 0.02)
        log.warning("Provider %s overloaded — reliability decayed", provider.name)

    await db.commit()
    return {"status": "ok"}


# ---------------------------------------------------------------------------
# Dynamic pricing
# ---------------------------------------------------------------------------

class PriceUpdateSchema(BaseModel):
    price: float


@app.post("/providers/{provider_id}/price")
async def update_provider_price(
    provider_id: int,
    data: PriceUpdateSchema,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Provider).where(Provider.id == provider_id))
    provider = result.scalar_one_or_none()
    if not provider:
        raise HTTPException(status_code=404, detail="Provider not found")

    old_price      = provider.price
    provider.price = data.price
    await db.commit()
    log.info("Provider %s price updated: $%.2f → $%.2f", provider.name, old_price, data.price)
    return {"status": "ok", "old_price": old_price, "new_price": data.price}


# ---------------------------------------------------------------------------
# Vast.ai endpoints
# ---------------------------------------------------------------------------

@app.post("/vastai/sync")
async def manual_vastai_sync(db: AsyncSession = Depends(get_db)):
    market_providers = await vastai_sync.fetch_vastai_providers(limit=25)
    added = 0
    updated = 0
    for pdata in market_providers:
        result   = await db.execute(select(Provider).where(Provider.name == pdata["name"]))
        existing = result.scalar_one_or_none()
        if existing:
            existing.price             = pdata["price"]
            existing.reliability_score = pdata["reliability_score"]
            existing.cpu_usage         = pdata["cpu_usage"]
            existing.memory_usage      = pdata["memory_usage"]
            existing.status            = pdata["status"]
            updated += 1
        else:
            db.add(Provider(
                name                 = pdata["name"],
                gpu_spec             = pdata["gpu_spec"],
                price                = pdata["price"],
                reliability_score    = pdata["reliability_score"],
                supported_tasks      = pdata["supported_tasks"],
                latitude             = pdata["latitude"],
                longitude            = pdata["longitude"],
                cpu_usage            = pdata["cpu_usage"],
                memory_usage         = pdata["memory_usage"],
                storage_usage        = pdata["storage_usage"],
                ping_url             = None,
                status               = "online",
                consecutive_failures = 0,
            ))
            added += 1
    await db.commit()
    return {"added": added, "updated": updated, "total_fetched": len(market_providers)}


@app.get("/vastai/status")
async def vastai_status(db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(Provider).where(Provider.name.like("VastAI-%"))
    )
    providers = result.scalars().all()
    return {
        "count":     len(providers),
        "providers": [provider_to_dict(p) for p in providers],
    }


# ---------------------------------------------------------------------------
# Scoring inspection endpoint
# ---------------------------------------------------------------------------

@app.get("/scoring/preview")
async def scoring_preview(db: AsyncSession = Depends(get_db)):
    online = await db.execute(select(Provider).where(Provider.status == "online"))
    providers = online.scalars().all()

    pending = await db.execute(select(Job).where(Job.status == "pending"))
    pending_count = len(pending.scalars().all())

    dicts = [provider_to_dict(p) for p in providers]
    scored = scoring.score_providers(dicts, pending_jobs=pending_count, online_providers=len(dicts))

    return [
        {
            "name":            p["name"],
            "gpu_spec":        p["gpu_spec"],
            "price":           p["price"],
            "effective_price": p.get("effective_price"),
            "demand_factor":   p.get("demand_factor"),
            "composite_score": p.get("composite_score"),
            "reliability_score": p["reliability_score"],
        }
        for p in scored
    ]


# ---------------------------------------------------------------------------
# Phase 4 — Job result with auto-retry + diagnosis
# ---------------------------------------------------------------------------

class JobResultSchema(BaseModel):
    job_id:       int
    success:      bool
    stdout:       Optional[str]   = None
    stderr:       Optional[str]   = None
    returncode:   Optional[int]   = None
    cpu_usage:    Optional[float] = None
    memory_usage: Optional[float] = None


@app.post("/jobs/{job_id}/result")
async def receive_job_result(
    job_id: int,
    data: JobResultSchema,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Job).where(Job.id == job_id))
    job = result.scalar_one_or_none()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    job.result = data.stdout
    job.error  = data.stderr

    if data.success:
        job.status = "completed"
        if job.current_provider_id:
            pr = await db.execute(
                select(Provider).where(Provider.id == job.current_provider_id)
            )
            provider = pr.scalar_one_or_none()
            if provider:
                provider.credits = (provider.credits or 0) + provider.price
                provider.reliability_score = min(1.0, provider.reliability_score + FAILURE_RECOVER)
                log.info("Provider %s credited $%.2f", provider.name, provider.price)
        await _save_job_history(job, "success", "Execution completed successfully", db)
        await db.commit()

    else:
        failed_provider_id   = job.current_provider_id
        failed_provider_name = "unknown"

        if failed_provider_id:
            pr = await db.execute(
                select(Provider).where(Provider.id == failed_provider_id)
            )
            provider = pr.scalar_one_or_none()
            if provider:
                failed_provider_name = provider.name
                provider.reliability_score = max(0.0, provider.reliability_score - FAILURE_DECAY)

        loop      = asyncio.get_event_loop()
        diagnosis = await loop.run_in_executor(
            None, diagnose_failure,
            data.stderr or "No error output",
            failed_provider_name,
            job.task_type or "General Compute",
        )

        job.diagnosis = (
            f"{diagnosis.get('cause', '')} | "
            f"Action: {diagnosis.get('action', '')} | "
            f"{diagnosis.get('recommendation', '')}"
        )

        action = diagnosis.get("action", "retry_different_provider")

        if action == "abort" or (job.retry_count or 0) >= MAX_RETRIES:
            job.status = "failed"
            await _save_job_history(job, "failed", diagnosis.get("cause", "Execution failed"), db)

        elif action == "retry_same_provider":
            job.status      = "pending"
            job.retry_count = (job.retry_count or 0) + 1
            await _save_job_history(job, "retrying",
                f"Transient error, retrying same provider: {diagnosis.get('cause')}", db)

        else:
            excluded = set()
            if job.excluded_providers:
                excluded = {x for x in job.excluded_providers.split(",") if x}
            excluded.add(str(failed_provider_id))
            job.excluded_providers = ",".join(excluded)
            job.status             = "pending"
            job.retry_count        = (job.retry_count or 0) + 1
            await _save_job_history(job, "retrying",
                f"Provider fault, retrying different provider: {diagnosis.get('cause')}", db)

        await db.commit()

    return {"status": "ok", "job_status": job.status}


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/providers")
async def list_providers(
    task_type: Optional[str]   = Query(None),
    user_lat:  Optional[float] = Query(None),
    user_lon:  Optional[float] = Query(None),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Provider))
    providers = result.scalars().all()
    if task_type:
        providers = [p for p in providers if task_type in (p.supported_tasks or "")]
    return [
        {
            **provider_to_dict(p, user_lat, user_lon),
            "status":               p.status,
            "consecutive_failures": p.consecutive_failures,
            "credits":              round(p.credits or 0, 2),
        }
        for p in providers
    ]


class JobCreateSchema(BaseModel):
    script:    Optional[str]   = None
    task_type: Optional[str]   = None
    budget:    Optional[float] = None


@app.post("/jobs")
async def create_job(data: JobCreateSchema = None, db: AsyncSession = Depends(get_db)):
    if data is None:
        data = JobCreateSchema()

    task_type = data.task_type
    if not task_type and data.script:
        loop = asyncio.get_event_loop()
        task_type = await loop.run_in_executor(None, detect_task_type, data.script)
        log.info("Auto-detected task type: %s", task_type)

    job = Job(status="pending", task_type=task_type, script=data.script, budget=data.budget)
    db.add(job)
    await db.commit()
    await db.refresh(job)
    return {
        "id":                  job.id,
        "status":              job.status,
        "task_type":           job.task_type,
        "current_provider_id": job.current_provider_id,
    }


@app.get("/jobs")
async def list_jobs(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Job))
    return [
        {
            "id":                  j.id,
            "status":              j.status,
            "task_type":           j.task_type,
            "current_provider_id": j.current_provider_id,
            "result":              j.result,
            "error":               j.error,
            "retry_count":         j.retry_count or 0,
            "diagnosis":           j.diagnosis,
            "scheduled_for":       j.scheduled_for.isoformat() if j.scheduled_for else None,
            "created_at":          j.created_at.isoformat() if j.created_at else None,
        }
        for j in result.scalars().all()
    ]


@app.get("/jobs/{job_id}/bids")
async def get_job_bids(job_id: int, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(BiddingResult)
        .where(BiddingResult.job_id == job_id)
        .order_by(BiddingResult.id.desc())
        .limit(1)
    )
    bid = result.scalar_one_or_none()
    if not bid:
        raise HTTPException(status_code=404, detail="No bids found for this job")
    return {
        "job_id":      job_id,
        "speed":       {"provider_id": bid.speed_agent_pick, "reason": bid.speed_reason},
        "cost":        {"provider_id": bid.cost_agent_pick,  "reason": bid.cost_reason},
        "reliability": {"provider_id": bid.reliability_pick, "reason": bid.reliability_reason},
        "arbiter":     {"provider_id": bid.arbiter_pick,     "reason": bid.arbiter_reason},
    }


@app.get("/", response_class=HTMLResponse)
async def dashboard():
    with open("index.html") as f:
        return f.read()
