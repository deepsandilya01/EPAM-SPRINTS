"""Central registry exporting all 18 SQLAlchemy ORM models."""

from __future__ import annotations

from backend.app.database.models.importing import ImportError, ImportJob, StagedImport
from backend.app.database.models.inventory import Inventory, Warehouse
from backend.app.database.models.manufacturing import (
    BOM,
    BOMItem,
    Product,
    ProductionUnit,
)
from backend.app.database.models.mixins import JSONVariant, TimestampMixin
from backend.app.database.models.network import Material, Supplier, SupplierMaterial
from backend.app.database.models.orders import Customer, Order, OrderLine
from backend.app.database.models.recovery import (
    RecoveryOption,
    RecoveryPlan,
    RecoveryPlanOption,
)

__all__ = [
    "BOM",
    "BOMItem",
    "Customer",
    "ImportError",
    "ImportJob",
    "Inventory",
    "JSONVariant",
    "Material",
    "Order",
    "OrderLine",
    "Product",
    "ProductionUnit",
    "RecoveryOption",
    "RecoveryPlan",
    "RecoveryPlanOption",
    "StagedImport",
    "Supplier",
    "SupplierMaterial",
    "TimestampMixin",
    "Warehouse",
]
