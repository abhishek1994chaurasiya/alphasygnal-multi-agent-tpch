from pathlib import Path
import duckdb
import yaml

from src.tpch_loader import init_schemas, load_tpch
from src.coordinator import WarehouseCoordinator


def _setup_test_db(tmp_path: Path):
    with open("config/squads.yaml", "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    db_path = str(tmp_path / "test_wh.duckdb")
    cfg["warehouse_db"] = db_path
    load_tpch(db_path, sf=0.05, raw_schema=cfg["schemas"]["raw"], force=True)
    conn = duckdb.connect(db_path)
    init_schemas(conn, cfg)
    conn.close()
    return db_path, cfg


def test_clean_parallel_run_promotes_all(tmp_path: Path):
    db_path, cfg = _setup_test_db(tmp_path)
    coord = WarehouseCoordinator(db_path, cfg)
    summary = coord.run_all()
    assert all(v["promoted"] for v in summary["shared"].values())
    for sq in summary["squads"].values():
        assert all(v["promoted"] for v in sq.values())


def test_bad_contract_blocks_promotion_and_preserves_prod(tmp_path: Path):
    db_path, cfg = _setup_test_db(tmp_path)

    clean = WarehouseCoordinator(db_path, cfg).run_all()
    assert clean["squads"]["squad_pricing"]["mart_regional_margin"]["promoted"] is True

    conn = duckdb.connect(db_path)
    good_rev = conn.execute("SELECT SUM(gross_revenue) FROM prod.mart_regional_margin").fetchone()[0]
    conn.close()

    bad = WarehouseCoordinator(db_path, cfg).run_all(simulate_bad_contract=True)
    assert bad["squads"]["squad_pricing"]["mart_regional_margin"]["promoted"] is False

    conn = duckdb.connect(db_path)
    after_rev = conn.execute("SELECT SUM(gross_revenue) FROM prod.mart_regional_margin").fetchone()[0]
    conn.close()
    assert good_rev == after_rev


def test_upstream_schema_drift_blocks_dependent_squads(tmp_path: Path):
    db_path, cfg = _setup_test_db(tmp_path)
    drift = WarehouseCoordinator(db_path, cfg).run_all(simulate_schema_drift=True)
    assert drift["squads"]["squad_pricing"]["mart_regional_margin"]["promoted"] is False
    assert drift["squads"]["squad_fulfillment"]["mart_customer_ltv"]["promoted"] is False
    assert drift["squads"]["squad_supplier"]["mart_supplier_scorecard"]["promoted"] is True
