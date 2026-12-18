
import pytest
from pydantic import ValidationError

from backend.app.domain.simulation.events import create_disruption_event
from backend.app.models.disruption import DisruptionType


def test_create_valid_disruption_event():
    event = create_disruption_event(
        supplier_id="SUP-01",
        delay_duration_hours=8.0,
    )

    assert event.supplier_id == "SUP-01"
    assert event.disruption_type == DisruptionType.SUPPLIER_DELAY
    assert event.delay_duration_hours == 8.0
    assert event.event_id
    assert event.created_at is not None


def test_invalid_supplier_raises_value_error():
    with pytest.raises(ValueError):
        create_disruption_event(supplier_id="SUP-99")


def test_zero_delay_raises_validation_error():
    with pytest.raises(ValidationError):
        create_disruption_event(
            supplier_id="SUP-01",
            delay_duration_hours=0,
        )


def test_negative_delay_raises_validation_error():
    with pytest.raises(ValidationError):
        create_disruption_event(
            supplier_id="SUP-01",
            delay_duration_hours=-5,
        )


def test_non_positive_delay_raises_value_error():
    for bad_delay in (0, -1.5):
        with pytest.raises(ValueError):
            create_disruption_event(
                supplier_id="SUP-01",
                delay_duration_hours=bad_delay,
            )


def test_suppliers_loaded_from_postgresql_or_fixture_without_json_fallback(tmp_path, monkeypatch):
    """_load_valid_supplier_ids reads active suppliers from DB session or fixture without disk JSON."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    from backend.app.data import loader
    from backend.app.database.base import Base
    from backend.app.database.models import Supplier
    from backend.app.domain.simulation.events import _load_valid_supplier_ids

    monkeypatch.setattr(
        loader,
        "load_scenario_dataset",
        lambda *_a, **_kw: (_ for _ in ()).throw(AssertionError("Must not read JSON")),
    )

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        session.add_all(
            [
                Supplier(supplier_code="SUP-DB-1", name="DB Sup 1", label="DB Sup 1", is_active=True),
                Supplier(supplier_code="SUP-DB-INACTIVE", name="Inactive", label="Inactive", is_active=False),
            ]
        )
        session.commit()
        assert _load_valid_supplier_ids(session=session) == frozenset({"SUP-DB-1"})
        ev = create_disruption_event("SUP-DB-1", session=session)
        assert ev.supplier_id == "SUP-DB-1"
        with pytest.raises(ValueError, match="Unknown supplier ID"):
            create_disruption_event("SUP-DB-INACTIVE", session=session)
    engine.dispose()

    # In conftest fixture mode, active graph suppliers load without disk JSON read
    assert _load_valid_supplier_ids() == frozenset({"SUP-01", "SUP-02"})
