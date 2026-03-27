from sqlalchemy import Column, Integer, String, Float, ForeignKey
from database import Base

class Provider(Base):
    __tablename__ = "providers"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    gpu_spec = Column(String, nullable=False)
    price = Column(Float, nullable=False)           # price per hour
    reliability_score = Column(Float, nullable=False)  # 0.0 - 1.0
    status = Column(String, default="online")       # "online" | "offline"


class Job(Base):
    __tablename__ = "jobs"

    id = Column(Integer, primary_key=True, index=True)
    status = Column(String, default="pending")      # "pending" | "running" | "migrating" | "failed"
    current_provider_id = Column(Integer, ForeignKey("providers.id"), nullable=True)
