from __future__ import annotations
import argparse
import sys
import yaml
import duckdb

from src.tpch_loader import init_schemas, load_tpch
from src.coordinator import WarehouseCoordinator


def main() -> int:
    parser = argparse.ArgumentParser(description="AlphaSygnal Multi-Squad TPC-H Pipeline")
    parser.add_argument("--config", default="config/squads.yaml")
    parser.add_argument("--sf", type=float, default=1.0, help="TPC-H scale factor (default: 1.0)")
    parser.add_argument("--force-reload", action="store_true")
    parser.add_argument("--simulate-bad-contract", action="store_true")
    parser.add_argument("--simulate-schema-drift", action="store_true")
    args = parser.parse_args()

    with open(args.config, "r", encoding="utf-8") as f:
        config = yaml.safe_load(f)

    db_path = config["warehouse_db"]
    load_tpch(db_path, sf=args.sf, raw_schema=config["schemas"]["raw"], force=args.force_reload)

    conn = duckdb.connect(db_path)
    init_schemas(conn, config)
    conn.close()

    coord = WarehouseCoordinator(db_path, config)
    summary = coord.run_all(
        simulate_bad_contract=args.simulate_bad_contract,
        simulate_schema_drift=args.simulate_schema_drift,
    )

    any_blocked = any(
        not info["promoted"]
        for sq in summary["squads"].values()
        for info in sq.values()
    )
    print(f"\n[{summary['run_id']}] Finished. All squads promoted = {not any_blocked}")
    return 1 if (any_blocked and not (args.simulate_bad_contract or args.simulate_schema_drift)) else 0


if __name__ == "__main__":
    sys.exit(main())
