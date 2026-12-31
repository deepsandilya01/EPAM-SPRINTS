"""Pydantic models for hourly and continuous inventory depletion simulation."""

from typing import List, Optional

from pydantic import BaseModel, Field


class HourlyStockPoint(BaseModel):
    """Inventory state at one simulation hour."""

    hour: int
    stock_units: float
    supply_blocked: bool


class InventoryDepletionTimeline(BaseModel):
    """Inventory depletion result for one part preserving hourly timeline and exact timing."""

    part_id: str
    initial_stock: Optional[float] = None
    hourly_consumption: Optional[float] = None
    delay_hours: float
    timeline: List[HourlyStockPoint] = Field(default_factory=list)
    stockout_hour: Optional[float] = None
    exact_stockout_hour: Optional[float] = None
    estimated_depletion_hour: Optional[float] = None
    recovery_lead_time_hours: Optional[float] = None
    resupply_hour: Optional[float] = None
    inventory_source: Optional[str] = None
    status: str = "OK"
    assumptions: List[str] = Field(default_factory=list)
