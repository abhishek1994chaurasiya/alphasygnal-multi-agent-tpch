from __future__ import annotations
import duckdb


def init_schemas(conn: duckdb.DuckDBPyConnection, config: dict) -> None:
    schemas = config["schemas"]
    for schema_name in (schemas["raw"], schemas["prod"], schemas["meta"]):
        conn.execute(f"CREATE SCHEMA IF NOT EXISTS {schema_name}")
    for squad in config["squads"]:
        conn.execute(f"CREATE SCHEMA IF NOT EXISTS {squad['workspace_schema']}")

    conn.execute(
        f"""
        CREATE TABLE IF NOT EXISTS {schemas['meta']}.promotion_log (
            run_id VARCHAR,
            squad_id VARCHAR,
            model_name VARCHAR,
            source_table VARCHAR,
            target_table VARCHAR,
            status VARCHAR,
            row_count BIGINT,
            message VARCHAR,
            promoted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    conn.execute(
        f"""
        CREATE TABLE IF NOT EXISTS {schemas['meta']}.contract_results (
            run_id VARCHAR,
            squad_id VARCHAR,
            model_name VARCHAR,
            check_name VARCHAR,
            passed BOOLEAN,
            detail VARCHAR,
            checked_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """
    )


def load_tpch(db_path: str, sf: float = 1.0, raw_schema: str = "raw", force: bool = False) -> None:
    conn = duckdb.connect(db_path)
    try:
        conn.execute(f"CREATE SCHEMA IF NOT EXISTS {raw_schema}")
        existing = conn.execute(
            """
            SELECT COUNT(*) FROM information_schema.tables
            WHERE table_schema = ? AND table_name = 'lineitem'
            """,
            [raw_schema],
        ).fetchone()[0]

        if existing > 0 and not force:
            cnt = conn.execute(f"SELECT COUNT(*) FROM {raw_schema}.lineitem").fetchone()[0]
            print(f"[loader] raw.lineitem already present ({cnt:,} rows). Skipping dbgen.")
            return

        print(f"[loader] Generating TPC-H dataset (sf={sf}) into schema '{raw_schema}'...")
        conn.execute("INSTALL tpch;")
        conn.execute("LOAD tpch;")
        conn.execute(f"CALL dbgen(sf={sf});")

        tpch_tables = [
            "customer", "lineitem", "nation", "orders",
            "part", "partsupp", "region", "supplier",
        ]
        for tbl in tpch_tables:
            conn.execute(f"DROP TABLE IF EXISTS {raw_schema}.{tbl};")
            conn.execute(f"CREATE TABLE {raw_schema}.{tbl} AS SELECT * FROM main.{tbl};")
            conn.execute(f"DROP TABLE main.{tbl};")

        cnt = conn.execute(f"SELECT COUNT(*) FROM {raw_schema}.lineitem").fetchone()[0]
        print(f"[loader] Done. {raw_schema}.lineitem rows = {cnt:,}")
    finally:
        conn.close()
