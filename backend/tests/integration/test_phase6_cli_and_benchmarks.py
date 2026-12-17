"""Phase 6 integration & regression tests for CLI and benchmark script migration.

Covers:
1. PostgreSQL-backed script execution (isolated seeded DB & TEST_DATABASE_URL).
2. Explicit fixture-mode execution (--data-source fixture & explicit fixture paths).
3. Missing or invalid DATABASE_URL handling (DatabaseConfigError, credential redaction).
4. Database connection failure handling (DatabaseConnectionError, non-zero CLI exit).
5. Empty / incomplete database handling (DatabaseEmptyError, no silent JSON fallback).
6. Missing canonical benchmark prerequisites (no supplier substitution / no fallback).
7. Canonical 8-hour SUP-01 benchmark invariants & non-canonical distinction.
8. Zero silent JSON fallback & zero import-time database connections.
9. Session and SQLAlchemy engine cleanup via reset_engine().
10. Existing benchmark output & CLI exit code contracts across all migrated scripts.
"""

from __future__ import annotations

import json
import os
import pathlib
import subprocess
import sys

import pytest
from alembic.config import Config
from sqlalchemy import create_engine, event, text

from alembic import command
from backend.app.benchmarks.benchmark_graph import run_graph_construction_benchmark
from backend.app.benchmarks.benchmark_traversal import (
    load_canonical_graph,
    run_traversal_benchmark,
)
from backend.app.benchmarks.data_source import (
    BenchmarkPrerequisiteError,
    load_scenario_for_script,
    sanitize_error_text,
)
from backend.app.database.connection import (
    DatabaseConfigError,
    DatabaseConnectionError,
    DatabaseEmptyError,
    build_engine,
)
from backend.app.database.seeds import run_scenario_seed
from backend.benchmarks.benchmark_simulation import run_simulation_benchmark
from scripts.demo_simulation import run_demo
from scripts.validate_graph import run_validation

REPO_ROOT = pathlib.Path(__file__).resolve().parents[3]
ALEMBIC_INI = REPO_ROOT / "alembic.ini"
SAMPLE_FIXTURE = REPO_ROOT / "backend" / "tests" / "fixtures" / "sample_scenario.json"


def _make_sqlite_engine(db_path: pathlib.Path, *, seed: bool = True):
    db_url = f"sqlite:///{db_path.as_posix()}"
    cfg = Config(str(ALEMBIC_INI))
    cfg.set_main_option("sqlalchemy.url", db_url)
    command.upgrade(cfg, "head")

    engine = create_engine(db_url, connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def _fk_on(dbapi_conn, _conn_record):
        dbapi_conn.isolation_level = None
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    @event.listens_for(engine, "begin")
    def _do_begin(conn):
        conn.exec_driver_sql("BEGIN")

    if seed:
        run_scenario_seed(engine=engine)
    return engine


@pytest.fixture
def seeded_engine(tmp_path):
    engine = _make_sqlite_engine(tmp_path / "phase6_seeded.sqlite", seed=True)
    yield engine
    engine.dispose()


@pytest.fixture
def empty_engine(tmp_path):
    engine = _make_sqlite_engine(tmp_path / "phase6_empty.sqlite", seed=False)
    yield engine
    engine.dispose()


@pytest.mark.integration
def test_phase6_all_migrated_scripts_run_against_database_without_json(
    seeded_engine, monkeypatch
):
    """Every migrated script/benchmark runs against DB data without ever reading JSON."""

    def _forbid_json(*_args, **_kwargs):
        raise AssertionError("Silent or unexpected JSON loader call during db mode!")

    monkeypatch.setattr("backend.app.data.loader.load_scenario_dataset", _forbid_json)
    monkeypatch.setattr(
        "backend.app.benchmarks.data_source.load_scenario_dataset", _forbid_json
    )

    graph_stats = run_graph_construction_benchmark(
        iterations=5, data_source="db", engine=seeded_engine
    )
    assert graph_stats["data_source"] == "postgresql"
    assert graph_stats["node_count"] == 19
    assert graph_stats["edge_count"] == 21

    canonical_graph = load_canonical_graph(data_source="db", engine=seeded_engine)
    assert canonical_graph.number_of_nodes() == 19
    assert canonical_graph.number_of_edges() == 21

    trav_stats = run_traversal_benchmark(
        nodes=["SUP-01", "SUP-02"],
        threshold_ms=25.0,
        data_source="db",
        engine=seeded_engine,
    )
    assert trav_stats["data_source"] == "postgresql"
    assert trav_stats["overall_status"] == "PASS"

    sim_stats = run_simulation_benchmark(
        iterations=10,
        warmup_runs=2,
        sla_target_ms=25.0,
        data_source="db",
        engine=seeded_engine,
    )
    assert sim_stats["data_source"] == "postgresql"
    assert sim_stats["canonical_benchmark"] is True
    assert sim_stats["overall_status"] == "PASS"
    assert sim_stats["oracle_verification"]["verified"] is True
    assert sim_stats["oracle_verification"]["stockout_hour"] == 8.0
    assert set(sim_stats["oracle_verification"]["breached_order_ids"]) == {
        "ORD-01",
        "ORD-02",
    }
    assert sim_stats["oracle_verification"]["delta_t_hours"] == 3.0
    assert sim_stats["oracle_verification"]["intervention_status"] == "FEASIBLE"

    demo_res, demo_summary, demo_source = run_demo(
        data_source="db", engine=seeded_engine
    )
    assert demo_source == "postgresql"
    assert demo_summary["nodes"] == 19
    assert demo_res["stockout"]["part_id"] == "PART-05"
    assert demo_res["intervention"]["delta_t_hours"] == 3.0

    val_report, val_source = run_validation(
        data_source="db", mode="baseline", engine=seeded_engine
    )
    assert val_source == "postgresql"
    assert val_report.valid is True


@pytest.mark.integration
def test_phase6_explicit_fixture_mode_works_and_isolates_db(
    monkeypatch, tmp_path
):
    """Explicit --data-source fixture works without DB connectivity."""
    monkeypatch.setenv("DATABASE_URL", "")

    graph_stats = run_graph_construction_benchmark(
        iterations=3,
        dataset_path=SAMPLE_FIXTURE,
        data_source="fixture",
    )
    assert graph_stats["data_source"] == "json_fixture"
    assert graph_stats["node_count"] > 0

    trav_out = tmp_path / "trav_fixture.json"
    res_trav = subprocess.run(
        [
            sys.executable,
            "scripts/run_benchmarks.py",
            "--data-source",
            "fixture",
            "--iterations",
            "10",
            "--warmup",
            "2",
            "--output",
            str(trav_out),
        ],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert res_trav.returncode == 0, res_trav.stderr
    assert json.loads(trav_out.read_text(encoding="utf-8"))["data_source"] == "json_fixture"

    sim_out = tmp_path / "sim_fixture.json"
    res_sim = subprocess.run(
        [
            sys.executable,
            "backend/benchmarks/benchmark_simulation.py",
            "--data-source",
            "fixture",
            "--iterations",
            "10",
            "--warmup",
            "2",
            "--output",
            str(sim_out),
        ],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert res_sim.returncode == 0, res_sim.stderr
    sim_json = json.loads(sim_out.read_text(encoding="utf-8"))
    assert sim_json["data_source"] == "json_fixture"
    assert sim_json["oracle_verification"]["verified"] is True

    res_demo = subprocess.run(
        [
            sys.executable,
            "scripts/demo_simulation.py",
            "--data-source",
            "fixture",
        ],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert res_demo.returncode == 0, res_demo.stderr
    assert "source=json_fixture" in res_demo.stdout

    res_val = subprocess.run(
        [
            sys.executable,
            "scripts/validate_graph.py",
            "--data-source",
            "fixture",
            "--mode",
            "baseline",
        ],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert res_val.returncode == 0, res_val.stderr
    assert "Data source: json_file" in res_val.stdout


@pytest.mark.integration
def test_phase6_missing_or_invalid_database_url_fails_clearly_and_redacts_secrets(
    monkeypatch,
):
    """Missing/invalid DATABASE_URL raises DatabaseConfigError and redacts passwords in CLI output."""
    monkeypatch.setenv("DATABASE_URL", "")
    with pytest.raises(DatabaseConfigError):
        load_scenario_for_script(data_source="db")

    monkeypatch.setenv("DATABASE_URL", "mysql://user:secretpass@localhost:3306/reflow")
    with pytest.raises(DatabaseConfigError):
        run_validation(data_source="db")

    secret_uri = "postgresql+psycopg://admin:SuperSecretPass123!@127.0.0.1:59999/reflow"
    sanitized = sanitize_error_text(f"Connection to {secret_uri} failed")
    assert "SuperSecretPass123!" not in sanitized
    assert "***@127.0.0.1:59999/reflow" in sanitized

    # CLI subprocess default (--data-source db) with invalid scheme fails cleanly & never falls back to JSON
    env = os.environ.copy()
    env["DATABASE_URL"] = "invalid://user:SuperSecretPass123!@localhost:5432/reflow"
    for cmd in (
        [sys.executable, "scripts/validate_graph.py"],
        [sys.executable, "scripts/demo_simulation.py"],
        [sys.executable, "scripts/run_benchmarks.py"],
        [sys.executable, "backend/benchmarks/benchmark_simulation.py"],
    ):
        proc = subprocess.run(
            cmd,
            cwd=str(REPO_ROOT),
            env=env,
            capture_output=True,
            text=True,
            timeout=60,
        )
        assert proc.returncode != 0
        assert "DATABASE_CONFIG_ERROR" in proc.stderr
        assert "SuperSecretPass123!" not in proc.stderr
        assert "Traceback" not in proc.stderr


@pytest.mark.integration
def test_phase6_unreachable_database_fails_with_connection_error_no_json_fallback(
    monkeypatch,
):
    """Unreachable PostgreSQL raises DatabaseConnectionError cleanly with zero JSON fallback."""
    monkeypatch.setattr(
        "backend.app.benchmarks.data_source.load_scenario_dataset",
        lambda *_a, **_kw: (_ for _ in ()).throw(
            AssertionError("JSON fallback must never be called on DB failure!")
        ),
    )

    unreachable_url = "postgresql+psycopg://user:HiddenPass@127.0.0.1:1/nonexistent"
    monkeypatch.setenv("DATABASE_URL", unreachable_url)
    monkeypatch.setenv("DB_CONNECT_TIMEOUT", "1")

    with pytest.raises(DatabaseConnectionError):
        run_graph_construction_benchmark(iterations=1, data_source="db")

    with pytest.raises(DatabaseConnectionError):
        run_simulation_benchmark(iterations=1, warmup_runs=0, data_source="db")

    env = os.environ.copy()
    env["DATABASE_URL"] = unreachable_url
    env["DB_CONNECT_TIMEOUT"] = "1"
    proc = subprocess.run(
        [sys.executable, "scripts/validate_graph.py"],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode != 0
    assert "DATABASE_CONNECTION_ERROR" in proc.stderr
    assert "HiddenPass" not in proc.stderr


@pytest.mark.integration
def test_phase6_empty_database_fails_with_database_empty_error(
    empty_engine, monkeypatch
):
    """Accessible but empty database raises DatabaseEmptyError without JSON fallback."""
    monkeypatch.setattr(
        "backend.app.benchmarks.data_source.load_scenario_dataset",
        lambda *_a, **_kw: (_ for _ in ()).throw(
            AssertionError("JSON fallback must never be called on empty DB!")
        ),
    )

    with pytest.raises(DatabaseEmptyError):
        run_graph_construction_benchmark(
            iterations=1, data_source="db", engine=empty_engine
        )

    with pytest.raises(DatabaseEmptyError):
        run_traversal_benchmark(data_source="db", engine=empty_engine)

    with pytest.raises(DatabaseEmptyError):
        run_simulation_benchmark(iterations=1, warmup_runs=0, data_source="db", engine=empty_engine)

    with pytest.raises(DatabaseEmptyError):
        run_demo(data_source="db", engine=empty_engine)

    with pytest.raises(DatabaseEmptyError):
        run_validation(data_source="db", engine=empty_engine)


@pytest.mark.integration
def test_phase6_missing_canonical_prerequisites_never_substitutes_supplier(
    seeded_engine,
):
    """Canonical 8-hour benchmark fails explicitly when SUP-01/PART-05/ORD-01/ORD-02 are missing."""
    # Remove ORD-01 customer order from isolated DB while leaving SUP-02 intact
    with seeded_engine.begin() as conn:
        conn.execute(
            text(
                "DELETE FROM order_lines WHERE order_id IN (SELECT id FROM orders WHERE order_code = 'ORD-01')"
            )
        )
        conn.execute(text("DELETE FROM orders WHERE order_code = 'ORD-01'"))

    with pytest.raises(BenchmarkPrerequisiteError) as exc_info:
        run_simulation_benchmark(
            iterations=2,
            warmup_runs=0,
            supplier_id="SUP-01",
            delay_duration_hours=8.0,
            data_source="db",
            engine=seeded_engine,
        )
    assert "ORD-01" in str(exc_info.value)
    assert "No supplier substitution or JSON fallback" in str(exc_info.value)

    # Custom non-canonical run for SUP-02 remains allowed and is clearly flagged non-canonical
    custom_report = run_simulation_benchmark(
        iterations=2,
        warmup_runs=0,
        supplier_id="SUP-02",
        delay_duration_hours=6.0,
        data_source="db",
        engine=seeded_engine,
    )
    assert custom_report["canonical_benchmark"] is False
    assert custom_report["benchmark_mode"] == "custom_simulation"
    assert custom_report["oracle_verification"]["canonical_oracle"] is False
    assert custom_report["oracle_verification"]["verified"] is None


@pytest.mark.integration
def test_phase6_engine_cleanup_and_no_import_time_db_connection(monkeypatch, seeded_engine):
    """Script-owned runs dispose cached engine via reset_engine(); injected engines are untouched."""
    reset_calls: list[str] = []
    monkeypatch.setattr(
        "backend.app.benchmarks.data_source.reset_engine",
        lambda: reset_calls.append("reset_data_source"),
    )
    monkeypatch.setattr(
        "scripts.validate_graph.reset_engine",
        lambda: reset_calls.append("reset_validate"),
    )

    # Injected engine: MUST NOT call reset_engine()
    run_graph_construction_benchmark(iterations=1, data_source="db", engine=seeded_engine)
    run_validation(data_source="db", engine=seeded_engine)
    assert reset_calls == []

    # Script-owned path (engine=None) cleanly invokes reset_engine() even on failure
    monkeypatch.setenv("DATABASE_URL", "")
    with pytest.raises(DatabaseConfigError):
        load_scenario_for_script(data_source="db")
    with pytest.raises(DatabaseConfigError):
        run_validation(data_source="db")
    assert reset_calls == ["reset_data_source", "reset_validate"]

    # Importing CLI/benchmark modules in a clean Python process never connects to DB
    probe = subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "import os; os.environ['DATABASE_URL'] = 'invalid://should-not-connect'; "
                "import backend.app.benchmarks.data_source; "
                "import backend.app.benchmarks.benchmark_graph; "
                "import backend.app.benchmarks.benchmark_traversal; "
                "import backend.benchmarks.benchmark_simulation; "
                "import scripts.demo_simulation; "
                "import scripts.validate_graph; "
                "print('IMPORT_OK')"
            ),
        ],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert probe.returncode == 0, probe.stderr
    assert "IMPORT_OK" in probe.stdout


@pytest.mark.integration
def test_phase6_real_postgresql_cli_execution_and_benchmark_verification(tmp_path):
    """Run all CLI & benchmark scripts end-to-end against isolated TEST_DATABASE_URL (PostgreSQL 0003)."""
    from backend.app.core.config import get_test_database_url

    try:
        test_url = get_test_database_url()
        pg_engine = build_engine(test_url)
    except DatabaseConfigError:
        pytest.skip("TEST_DATABASE_URL is not configured.")

    try:
        with pg_engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception:
        pg_engine.dispose()
        pytest.skip("Local PostgreSQL TEST_DATABASE_URL server is not reachable.")

    try:
        cfg = Config(str(ALEMBIC_INI))
        cfg.set_main_option("sqlalchemy.url", test_url)
        cfg.set_main_option("target", "test")
        command.upgrade(cfg, "head")
        run_scenario_seed(engine=pg_engine)
    finally:
        pg_engine.dispose()

    env = os.environ.copy()
    env["DATABASE_URL"] = test_url

    trav_out = tmp_path / "pg_trav.json"
    res_trav = subprocess.run(
        [
            sys.executable,
            "scripts/run_benchmarks.py",
            "--data-source",
            "db",
            "--iterations",
            "20",
            "--warmup",
            "5",
            "--output",
            str(trav_out),
        ],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert res_trav.returncode == 0, res_trav.stderr
    trav_json = json.loads(trav_out.read_text(encoding="utf-8"))
    assert trav_json["data_source"] == "postgresql"
    assert trav_json["overall_status"] == "PASS"

    sim_out = tmp_path / "pg_sim.json"
    res_sim = subprocess.run(
        [
            sys.executable,
            "backend/benchmarks/benchmark_simulation.py",
            "--data-source",
            "db",
            "--iterations",
            "20",
            "--warmup",
            "5",
            "--output",
            str(sim_out),
        ],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert res_sim.returncode == 0, res_sim.stderr
    sim_json = json.loads(sim_out.read_text(encoding="utf-8"))
    assert sim_json["data_source"] == "postgresql"
    assert sim_json["canonical_benchmark"] is True
    assert sim_json["sla_met"] is True
    assert sim_json["oracle_verification"]["verified"] is True
    assert sim_json["overall_status"] == "PASS"

    res_demo = subprocess.run(
        [sys.executable, "scripts/demo_simulation.py", "--data-source", "db"],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert res_demo.returncode == 0, res_demo.stderr
    assert "source=postgresql" in res_demo.stdout

    res_val = subprocess.run(
        [
            sys.executable,
            "scripts/validate_graph.py",
            "--data-source",
            "db",
            "--mode",
            "baseline",
        ],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert res_val.returncode == 0, res_val.stderr
    assert "Data source: postgresql" in res_val.stdout
