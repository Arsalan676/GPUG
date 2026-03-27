from sqlalchemy import Column, Integer, String, Float, ForeignKey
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
    supported_tasks      = Column(String, nullable=True)   # comma-separated e.g. "AI Training,3D Rendering"
    latitude             = Column(Float, nullable=True)
    longitude            = Column(Float, nullable=True)


class Job(Base):
    __tablename__ = "jobs"

    id                  = Column(Integer, primary_key=True, index=True)
    status              = Column(String, default="pending")
    current_provider_id = Column(Integer, ForeignKey("providers.id"), nullable=True)
    task_type           = Column(String, nullable=True)    # e.g. "AI Training"

