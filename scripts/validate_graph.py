from __future__ import annotations

import argparse
import pathlib
import sys
from typing import Any

from sqlalchemy.engine import Engine

_REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from backend.app.benchmarks.data_source import (  # noqa: E402
    format_cli_error,
    resolve_data_source,
)
from backend.app.database.connection import reset_engine  # noqa: E402
from backend.app.domain.validation import (  # noqa: E402
    ValidationPolicy,
    format_console_report,
    validate_networkx_graph,
)
from backend.app.services.graph_service import GraphService  # noqa: E402


def run_validation(
    *,
    data_source: str | None = None,
    fixture_path: str | pathlib.Path | None = None,
    mode: str = "baseline",
    engine: Engine | None = None,
) -> tuple[Any, str]:
    """Initialize a GraphService from PostgreSQL (default) or fixture and validate it."""
    resolved = resolve_data_source(data_source, fixture_path)
    owns_engine = resolved == "db" and engine is None

    try:
        if resolved == "db":
            svc = GraphService(
                use_database=True,
                engine=engine,
                lazy_init=True,
            )
            svc.initialize_from_startup()
        else:
            svc = GraphService.from_fixture(data_path=fixture_path)

        policy = ValidationPolicy(check_baseline_counts=(mode == "baseline"))
        report = validate_networkx_graph(svc.get_graph(), policy=policy)
        return report, svc.data_source
    finally:
        if owns_engine:
            reset_engine()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="RE:Flow Supply Chain Graph Integrity Validation CLI"
    )
    parser.add_argument(
        "--data-source",
        choices=["db", "fixture"],
        default=None,
        help="Authoritative data source: 'db' (PostgreSQL, default) or 'fixture' (explicit JSON)",
    )
    parser.add_argument(
        "--fixture-path",
        type=str,
        default=None,
        help="Optional JSON fixture file path (implies --data-source fixture unless --data-source db)",
    )
    parser.add_argument(
        "--mode",
        choices=["baseline", "integrity"],
        default="baseline",
        help="Validation mode: 'baseline' checks canonical node/edge counts; 'integrity' checks structural validity",
    )
    args = parser.parse_args()

    try:
        report, source_label = run_validation(
            data_source=args.data_source,
            fixture_path=args.fixture_path,
            mode=args.mode,
        )
    except Exception as exc:
        print(format_cli_error(exc), file=sys.stderr)
        sys.exit(1)

    print(f"Data source: {source_label} (mode={args.mode})")
    print(format_console_report(report))
    sys.exit(0 if report.valid else 1)


if __name__ == "__main__":
    main()
