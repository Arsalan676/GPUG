from sqlalchemy import Column, Integer, String, Float, ForeignKey, Text, DateTime
from sqlalchemy.sql import func
from database import Base


class Provider(Base):
    __tablename__ = "providers"

    id                   = Column(Integer, primary_key=True, index=True)
    name                 = Column(String, nullable=False)
    gpu_spec             = Column(String, nullable=False)
    price                = Column(Float, nullable=False)
    reliability_score    = Column(Float, nullable=False)
    status               = Column(String, default="online")
    ping_url             = Column(String, nullable=True)
    consecutive_failures = Column(Integer, default=0)
    supported_tasks      = Column(String, nullable=True)
    latitude             = Column(Float, nullable=True)
    longitude            = Column(Float, nullable=True)
    cpu_usage            = Column(Float, default=0.0)
    memory_usage         = Column(Float, default=0.0)
    storage_usage        = Column(Float, default=0.0)
    credits              = Column(Float, default=0.0)


class Job(Base):
    __tablename__ = "jobs"

    id                  = Column(Integer, primary_key=True, index=True)
    status              = Column(String, default="pending")
    current_provider_id = Column(Integer, ForeignKey("providers.id"), nullable=True)
    task_type           = Column(String, nullable=True)
    script              = Column(Text, nullable=True)
    result              = Column(Text, nullable=True)
    error               = Column(Text, nullable=True)
    created_at          = Column(DateTime, server_default=func.now())


class BiddingResult(Base):
    """
    Stores every agent's bid for a job so the reasoning is
    visible in the UI and queryable for history.
    """
    __tablename__ = "bidding_results"

    id               = Column(Integer, primary_key=True, index=True)
    job_id           = Column(Integer, ForeignKey("jobs.id"), nullable=False)
    speed_agent_pick = Column(Integer, nullable=True)    # provider_id
    speed_reason     = Column(String, nullable=True)
    cost_agent_pick  = Column(Integer, nullable=True)
    cost_reason      = Column(String, nullable=True)
    reliability_pick = Column(Integer, nullable=True)
    reliability_reason = Column(String, nullable=True)
    arbiter_pick     = Column(Integer, nullable=True)
    arbiter_reason   = Column(String, nullable=True)
    created_at       = Column(DateTime, server_default=func.now())


class JobHistory(Base):
    """
    Records outcomes of completed/failed jobs.
    Fed into the Arbiter prompt so decisions improve over time.
    """
    __tablename__ = "job_history"

    id          = Column(Integer, primary_key=True, index=True)
    job_id      = Column(Integer, ForeignKey("jobs.id"), nullable=False)
    provider_id = Column(Integer, ForeignKey("providers.id"), nullable=False)
    task_type   = Column(String, nullable=True)
    outcome     = Column(String, nullable=False)   # "success" | "failed" | "migrated"
    reason      = Column(String, nullable=True)    # why it failed or migrated
    created_at  = Column(DateTime, server_default=func.now())
