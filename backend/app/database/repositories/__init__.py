"""Central exports for RE:Flow SQLAlchemy repositories."""

from __future__ import annotations

from backend.app.database.repositories.base import BaseRepository
from backend.app.database.repositories.exceptions import (
    DuplicateEntityError,
    EntityNotFoundError,
    ForeignKeyConstraintError,
    InvalidRepositoryInputError,
    RepositoryError,
)
from backend.app.database.repositories.importing import (
    ImportAuditRepository,
    StagedImportRepository,
)
from backend.app.database.repositories.inventory import (
    InventoryRepository,
    WarehouseRepository,
)
from backend.app.database.repositories.manufacturing import (
    BOMRepository,
    ProductionUnitRepository,
    ProductRepository,
)
from backend.app.database.repositories.network import (
    MaterialRepository,
    SupplierMaterialRepository,
    SupplierRepository,
)
from backend.app.database.repositories.orders import (
    CustomerRepository,
    OrderLineRepository,
    OrderRepository,
)
from backend.app.database.repositories.recovery import (
    RecoveryOptionRepository,
    RecoveryPlanRepository,
)

__all__ = [
    "BOMRepository",
    "BaseRepository",
    "CustomerRepository",
    "DuplicateEntityError",
    "EntityNotFoundError",
    "ForeignKeyConstraintError",
    "ImportAuditRepository",
    "InvalidRepositoryInputError",
    "InventoryRepository",
    "MaterialRepository",
    "OrderLineRepository",
    "OrderRepository",
    "ProductRepository",
    "ProductionUnitRepository",
    "RecoveryOptionRepository",
    "RecoveryPlanRepository",
    "RepositoryError",
    "StagedImportRepository",
    "SupplierMaterialRepository",
    "SupplierRepository",
    "WarehouseRepository",
]
