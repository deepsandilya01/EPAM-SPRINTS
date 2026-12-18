"""Integration tests for Sprint 3 Import & Recovery FastAPI endpoints."""

from __future__ import annotations

import io

import openpyxl
import pytest

from backend.app.services.import_service import import_service


def _make_xlsx_bytes(sheets: dict[str, list[list[object]]]) -> bytes:
    wb = openpyxl.Workbook()
    first = True
    for name, rows in sheets.items():
        ws = wb.active if first else wb.create_sheet(title=name)
        assert ws is not None
        if first:
            ws.title = name
            first = False
        for row in rows:
            ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    wb.close()
    return buf.getvalue()


@pytest.fixture(autouse=True)
def _reset_import_state():
    import_service.reset_committed_store()
    yield
    import_service.reset_committed_store()


@pytest.mark.integration
def test_import_csv_upload_validate_preview_update_and_history(app_client):
    """Upload CSV -> validate -> preview -> Update execute -> verify graph refresh & history."""
    csv_content = (
        b"supplier_id,name,location,recovery_lead_time_hours\n"
        b"SUP-03,Delta Forge,Nashik,4.0\n"
    )

    upload_res = app_client.post(
        "/api/import/upload",
        files={"file": ("suppliers.csv", csv_content, "text/csv")},
    )
    assert upload_res.status_code == 201
    up = upload_res.get_json()
    import_id = up["import_id"]
    assert up["detected_sheets"] == ["suppliers"]
    assert up["row_counts_by_sheet"]["suppliers"] == 1

    val_res = app_client.post("/api/import/validate", json={"import_id": import_id})
    assert val_res.status_code == 200
    val = val_res.get_json()
    assert val["is_valid"] is True
    assert val["can_execute"] is True

    prev_res = app_client.get(f"/api/import/{import_id}/preview")
    assert prev_res.status_code == 200
    prev = prev_res.get_json()
    assert prev["total_incoming_rows"] == 1
    assert prev["entities"][0]["inserts"] == 1

    exec_res = app_client.post(
        f"/api/import/{import_id}/execute",
        json={"mode": "UPDATE"},
    )
    assert exec_res.status_code == 200
    exec_data = exec_res.get_json()
    assert exec_data["committed"] is True
    assert exec_data["rows_inserted"] == 1
    assert exec_data["graph_refreshed"] is True
    assert exec_data["graph_node_count"] == 20

    # Sprint 2 benchmark still works alongside imported supplier (IMP-12)
    sim_res = app_client.post("/api/v1/simulation/disrupt", json={"supplier_id": "SUP-01"})
    assert sim_res.status_code == 200

    hist_res = app_client.get("/api/import/history")
    assert hist_res.status_code == 200
    hist = hist_res.get_json()
    assert hist["total"] >= 1
    assert hist["items"][0]["import_id"] == import_id
    assert hist["items"][0]["status"] == "COMMITTED"


@pytest.mark.integration
def test_import_xlsx_and_replace_requires_confirmation_and_scope(app_client):
    """XLSX workbook import enforces explicit Replace confirmation and scope."""
    xlsx_bytes = _make_xlsx_bytes(
        {
            "Suppliers": [
                ["supplier_id", "name", "location", "recovery_lead_time_hours"],
                ["SUP-01", "Apex Updated", "Pune", 5.0],
            ],
            "Materials": [
                ["part_id", "name", "stock_on_hand", "hourly_consumption_units"],
                ["PART-06", "Sensor Array", 0, 0.5],
            ],
        }
    )

    up = app_client.post(
        "/api/import/upload",
        files={
            "file": (
                "supply.xlsx",
                xlsx_bytes,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    ).get_json()
    import_id = up["import_id"]
    assert set(up["detected_sheets"]) == {"suppliers", "parts"}

    val = app_client.post("/api/import/validate", json={"import_id": import_id}).get_json()
    assert val["is_valid"] is True
    assert val["warning_count"] == 1  # PART-06 zero stock warning

    # Reject REPLACE without confirm_replace=True
    bad_exec = app_client.post(
        f"/api/import/{import_id}/execute",
        json={"mode": "REPLACE", "replace_scope": ["suppliers"], "confirm_replace": False},
    )
    assert bad_exec.status_code == 422

    # Scoped REPLACE on suppliers only
    ok_exec = app_client.post(
        f"/api/import/{import_id}/execute",
        json={"mode": "REPLACE", "replace_scope": ["suppliers"], "confirm_replace": True},
    )
    assert ok_exec.status_code == 200
    data = ok_exec.get_json()
    assert data["committed"] is True
    assert data["rows_deleted"] == 2  # SUP-01 & SUP-02 replaced by SUP-01
    assert data["graph_refreshed"] is True


@pytest.mark.integration
def test_import_rejects_bad_file_and_blocks_graph_mutation_on_errors(app_client):
    """Unsupported files fail with 400 and blocking FK errors prevent graph refresh."""
    bad_ext = app_client.post(
        "/api/import/upload",
        files={"file": ("data.txt", b"hello", "text/plain")},
    )
    assert bad_ext.status_code == 400

    bad_csv = (
        b"order_id,product_id,quantity\n"
        b"ORD-99,PROD-DOES-NOT-EXIST,10\n"
    )
    up = app_client.post(
        "/api/import/upload",
        files={"file": ("orders.csv", bad_csv, "text/csv")},
    ).get_json()
    import_id = up["import_id"]

    err_res = app_client.get(f"/api/import/{import_id}/errors")
    assert err_res.status_code == 200
    err_data = err_res.get_json()
    assert err_data["blocking_error_count"] >= 1
    assert err_data["errors"][0]["code"] == "FOREIGN_KEY_VIOLATION"

    exec_fail = app_client.post(
        f"/api/import/{import_id}/execute",
        json={"mode": "UPDATE"},
    )
    assert exec_fail.status_code == 422
    assert len(app_client.get("/api/graph").get_json()["nodes"]) == 19


@pytest.mark.integration
def test_recovery_recommend_compare_and_fetch_endpoints(app_client):
    """POST /api/recovery/recommend returns >=3 ranked feasible options, /generate aliases work, and GET /{plan_id} succeeds."""
    payload = {
        "disruption_id": "EVENT-S3-01",
        "part_id": "PART-05",
        "current_supplier_id": "SUP-01",
        "current_hour": 0.0,
        "stockout_hour": 30.0,
        "affected_orders": [
            {"order_id": "ORD-01", "required_quantity": 10, "deadline_hours": 20.0, "priority": 5},
            {"order_id": "ORD-02", "required_quantity": 5, "deadline_hours": 24.0, "priority": 3},
        ],
        "supplier_options": [
            {
                "supplier_id": "SUP-02",
                "available_quantity": 30,
                "capacity_units": 30,
                "lead_time_hours": 8.0,
                "unit_cost": 12.0,
                "express_available": True,
                "express_lead_time_hours": 3.0,
                "express_unit_cost": 16.0,
            },
            {
                "supplier_id": "SUP-03",
                "available_quantity": 30,
                "capacity_units": 30,
                "lead_time_hours": 6.0,
                "unit_cost": 14.0,
            },
        ],
    }

    res = app_client.post("/api/recovery/recommend", json=payload)
    assert res.status_code == 200
    plan = res.get_json()
    assert plan["status"] == "SUCCESS"
    assert plan["total_feasible_options"] >= 3
    assert plan["options"][0]["rank"] == 1
    assert plan["options"][0]["recommended"] is True
    assert plan["options"][0]["final_score"] is not None
    assert plan["options"][0]["cost_score"] is not None
    assert plan["options"][0]["delay_score"] is not None
    assert [opt["rank"] for opt in plan["options"]] == sorted(opt["rank"] for opt in plan["options"])
    assert plan["recommended_option_id"] == plan["options"][0]["option_id"]
    assert all(opt["supplier_id"] != "SUP-01" for opt in plan["options"])

    plan_id = plan["plan_id"]
    fetched = app_client.get(f"/api/recovery/{plan_id}")
    assert fetched.status_code == 200
    assert fetched.get_json()["plan_id"] == plan_id

    compare = app_client.get(f"/api/recovery/{plan_id}/compare")
    assert compare.status_code == 200
    comp_data = compare.get_json()
    assert comp_data["cost_range"]["min"] <= comp_data["cost_range"]["max"]
    assert len(comp_data["options"]) >= 3

    # Alias /generate endpoint & insufficient data handling
    empty_res = app_client.post(
        "/api/recovery/generate",
        json={"disruption_id": "EVENT-EMPTY", "part_id": "PART-05"},
    )
    assert empty_res.status_code == 200
    assert empty_res.get_json()["status"] == "INSUFFICIENT_DATA"


@pytest.mark.integration
def test_recovery_simulation_shortcut_and_static_routes(app_client, tmp_path, monkeypatch):
    """Recovery accepts supplier_id shortcut and main.py serves /import & /recovery exports."""
    from backend.app import main as main_module

    rec_res = app_client.post(
        "/api/recovery/recommend",
        json={"supplier_id": "SUP-01", "delay_duration_hours": 8.0},
    )
    assert rec_res.status_code == 200
    rec_data = rec_res.get_json()
    assert rec_data["status"] == "SUCCESS"
    assert rec_data["total_feasible_options"] >= 3
    assert rec_data["part_id"] == "PART-05"
    assert rec_data["stockout_hour"] == 8.0
    assert rec_data["simulation_summary"]["critical_part_id"] == "PART-05"
    assert rec_data["options"][0]["rank"] == 1
    assert rec_data["options"][0]["final_score"] is not None

    out_dir = tmp_path / "out"
    out_dir.mkdir()
    for name in ("index", "import", "recovery"):
        (out_dir / f"{name}.html").write_text(f"<html>{name}</html>", encoding="utf-8")
        (out_dir / f"{name}.txt").write_text(f"rsc:{name}", encoding="utf-8")

    monkeypatch.setattr(main_module, "FRONTEND_OUT_DIR", out_dir)
    monkeypatch.setattr(main_module, "FRONTEND_INDEX", out_dir / "index.html")

    for route in ("import", "recovery"):
        assert app_client.get(f"/{route}").status_code == 200
        assert app_client.get(f"/{route}.txt").status_code == 200


@pytest.mark.integration
def test_recovery_service_to_ranking_weights_contract(app_client):
    """POST /api/recovery/recommend delegates to rank_recovery_options with normalized weights dict."""
    base_payload = {
        "disruption_id": "EVENT-WEIGHTS-01",
        "part_id": "PART-05",
        "current_supplier_id": "SUP-01",
        "current_hour": 0.0,
        "stockout_hour": 30.0,
        "affected_orders": [
            {"order_id": "ORD-01", "required_quantity": 10, "deadline_hours": 20.0, "priority": 5},
        ],
        "supplier_options": [
            {
                "supplier_id": "SUP-02",
                "available_quantity": 20,
                "capacity_units": 20,
                "lead_time_hours": 8.0,
                "unit_cost": 10.0,
                "express_available": True,
                "express_lead_time_hours": 2.0,
                "express_unit_cost": 25.0,
            },
            {
                "supplier_id": "SUP-03",
                "available_quantity": 20,
                "capacity_units": 20,
                "lead_time_hours": 5.0,
                "unit_cost": 16.0,
            },
        ],
    }

    # Cost-dominant normalized weights (0.6 / 0.2 -> 0.75 / 0.25) prefer lowest total_cost
    cost_res = app_client.post(
        "/api/recovery/recommend",
        json={**base_payload, "cost_weight": 0.6, "delay_weight": 0.2},
    )
    assert cost_res.status_code == 200
    cost_data = cost_res.get_json()
    assert [opt["rank"] for opt in cost_data["options"]] == list(
        range(1, len(cost_data["options"]) + 1)
    )
    assert cost_data["options"][0]["supplier_id"] == "SUP-02"
    assert cost_data["options"][0]["transport_mode"] == "STANDARD"
    assert "Feasible option." in (cost_data["options"][0]["ranking_rationale"] or "")

    # Delay-dominant weights prefer fastest arrival (EXPRESS 2h)
    delay_res = app_client.post(
        "/api/recovery/recommend",
        json={**base_payload, "cost_weight": 0.1, "delay_weight": 0.9},
    )
    assert delay_res.status_code == 200
    delay_data = delay_res.get_json()
    assert delay_data["options"][0]["supplier_id"] == "SUP-02"
    assert delay_data["options"][0]["transport_mode"] == "EXPRESS"

    # Zero-zero weights normalize cleanly to 0.5 / 0.5 default without ValueError
    zero_res = app_client.post(
        "/api/recovery/recommend",
        json={**base_payload, "cost_weight": 0.0, "delay_weight": 0.0},
    )
    assert zero_res.status_code == 200
    assert zero_res.get_json()["options"][0]["rank"] == 1
def test_committed_update_import_propagates_lead_time_to_simulation(app_client):
    """DEF-S3-002: UPDATE import changing SUP-01 recovery_lead_time_hours=3.0 updates delta_t_hours to 5.0."""
    # Baseline check before import
    baseline_sim = app_client.post(
        "/api/v1/simulation/disrupt",
        json={"supplier_id": "SUP-01", "delay_duration_hours": 8.0},
    ).get_json()
    assert baseline_sim["intervention"]["delta_t_hours"] == 3.0

    csv_update = (
        b"supplier_id,name,location,recovery_lead_time_hours\n"
        b"SUP-01,Apex Components,Pune,3.0\n"
    )
    up = app_client.post(
        "/api/import/upload",
        files={"file": ("suppliers.csv", csv_update, "text/csv")},
    ).get_json()
    import_id = up["import_id"]

    val = app_client.post("/api/import/validate", json={"import_id": import_id}).get_json()
    assert val["is_valid"] is True

    exec_res = app_client.post(
        f"/api/import/{import_id}/execute",
        json={"mode": "UPDATE"},
    )
    assert exec_res.status_code == 200
    assert exec_res.get_json()["committed"] is True

    # Simulation must now use updated SUP-01 recovery_lead_time_hours = 3.0 -> delta_t = 8.0 - 3.0 = 5.0
    updated_sim = app_client.post(
        "/api/v1/simulation/disrupt",
        json={"supplier_id": "SUP-01", "delay_duration_hours": 8.0},
    ).get_json()
    assert updated_sim["intervention"]["recovery_lead_time_hours"] == 3.0
    assert updated_sim["intervention"]["delta_t_hours"] == 5.0

    # Canonical reset restores baseline delta_t_hours = 3.0
    app_client.post("/api/reset")
    restored_sim = app_client.post(
        "/api/v1/simulation/disrupt",
        json={"supplier_id": "SUP-01", "delay_duration_hours": 8.0},
    ).get_json()
    assert restored_sim["intervention"]["recovery_lead_time_hours"] == 5.0
    assert restored_sim["intervention"]["delta_t_hours"] == 3.0


@pytest.mark.integration
def test_imported_alternate_supplier_flows_into_simulation_and_recovery(app_client):
    """End-to-end Sprint 3 -> Sprint 1 -> Sprint 2 -> Sprint 3 recovery integration."""
    xlsx = _make_xlsx_bytes(
        {
            "Suppliers": [
                ["supplier_id", "name", "location", "recovery_lead_time_hours"],
                ["SUP-04", "Rapid Logistics", "Mumbai", 3.0],
            ],
            "Supplies": [
                ["supplier_id", "part_id", "lead_time_hours", "unit_cost", "capacity_units"],
                ["SUP-04", "PART-05", 3.5, 11.0, 120],
            ],
        }
    )
    up = app_client.post(
        "/api/v1/import/upload",
        files={
            "file": (
                "recovery_supplier.xlsx",
                xlsx,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert up.status_code == 201
    import_id = up.get_json()["import_id"]

    val = app_client.post("/api/v1/import/validate", json={"import_id": import_id})
    assert val.status_code == 200 and val.get_json()["can_execute"] is True

    exe = app_client.post(f"/api/v1/import/{import_id}/execute", json={"mode": "UPDATE"})
    assert exe.status_code == 200 and exe.get_json()["committed"] is True

    # Graph now includes SUP-04
    graph_data = app_client.get("/api/v1/graph").get_json()
    assert any(n["id"] == "SUP-04" for n in graph_data["nodes"])

    # Simulation accepts SUP-04
    sim = app_client.post(
        "/api/v1/simulation/disrupt",
        json={"supplier_id": "SUP-04", "delay_duration_hours": 8.0},
    )
    assert sim.status_code == 200
    assert sim.get_json()["stockout"]["part_id"] == "PART-05"

    # Recovery for SUP-01 disruption automatically considers newly imported SUP-04
    rec = app_client.post(
        "/api/v1/recovery/recommend",
        json={"supplier_id": "SUP-01", "delay_duration_hours": 8.0, "cost_weight": 0.9, "delay_weight": 0.1},
    )
    assert rec.status_code == 200
    rec_data = rec.get_json()
    assert rec_data["status"] == "SUCCESS"
    assert any(opt["supplier_id"] == "SUP-04" for opt in rec_data["options"])

    app_client.post("/api/v1/reset")
