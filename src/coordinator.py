from __future__ import annotations
from concurrent.futures import ThreadPoolExecutor, as_completed
import threading
import uuid
from typing import Dict, Any, List, Tuple
import duckdb

from src.squad_agent import SquadAgent
from src.verifier import verify_contract, CheckResult


class WarehouseCoordinator:
    def __init__(self, db_path: str, config: Dict[str, Any]):
        self.db_path = db_path
        self.config = config
        self.prod_schema = config["schemas"]["prod"]
        self.meta_schema = config["schemas"]["meta"]
        self._write_lock = threading.Lock()
        self.run_id = f"run_{uuid.uuid4().hex[:8]}"

    def _log_checks(
        self,
        conn: duckdb.DuckDBPyConnection,
        squad_id: str,
        model_name: str,
        checks: List[CheckResult],
    ) -> None:
        for c in checks:
            conn.execute(
                f"""
                INSERT INTO {self.meta_schema}.contract_results
                (run_id, squad_id, model_name, check_name, passed, detail)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                [self.run_id, squad_id, model_name, c.check_name, c.passed, c.detail],
            )

    def _log_promotion(
        self,
        conn: duckdb.DuckDBPyConnection,
        squad_id: str,
        model_name: str,
        src: str,
        tgt: str,
        status: str,
        row_count: int,
        message: str,
    ) -> None:
        conn.execute(
            f"""
            INSERT INTO {self.meta_schema}.promotion_log
            (run_id, squad_id, model_name, source_table, target_table, status, row_count, message)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [self.run_id, squad_id, model_name, src, tgt, status, row_count, message],
        )

    def _promote_atomically(
        self,
        conn: duckdb.DuckDBPyConnection,
        squad_id: str,
        model_cfg: Dict[str, Any],
        ws_table: str,
    ) -> Tuple[bool, str]:
        model_name = model_cfg["name"]
        prod_table = f"{self.prod_schema}.{model_name}"

        checks = verify_contract(conn, ws_table, model_cfg["contract"])
        self._log_checks(conn, squad_id, model_name, checks)

        failed = [c for c in checks if not c.passed]
        if failed:
            msg = "; ".join(f"{c.check_name}: {c.detail}" for c in failed)
            self._log_promotion(conn, squad_id, model_name, ws_table, prod_table, "BLOCKED", 0, msg)
            return False, msg

        row_count = conn.execute(f"SELECT COUNT(*) FROM {ws_table}").fetchone()[0]
        conn.execute("BEGIN TRANSACTION")
        try:
            conn.execute(f"CREATE OR REPLACE TABLE {prod_table} AS SELECT * FROM {ws_table}")
            conn.execute("COMMIT")
        except Exception as exc:
            conn.execute("ROLLBACK")
            self._log_promotion(conn, squad_id, model_name, ws_table, prod_table, "ROLLBACK", 0, str(exc))
            return False, str(exc)

        self._log_promotion(conn, squad_id, model_name, ws_table, prod_table, "PROMOTED", row_count, "All contracts passed")
        return True, f"PROMOTED ({row_count:,} rows)"

    def run_all(
        self,
        simulate_bad_contract: bool = False,
        simulate_schema_drift: bool = False,
    ) -> Dict[str, Any]:
        summary: Dict[str, Any] = {"run_id": self.run_id, "shared": {}, "squads": {}}
        conn = duckdb.connect(self.db_path)

        try:
            print(f"\n[{self.run_id}] Wave 1: Building & promoting shared core models...")
            shared_agent = SquadAgent("shared", "ws_shared")
            conn.execute("CREATE SCHEMA IF NOT EXISTS ws_shared")
            for m in self.config["shared_models"]:
                ws_fqn = shared_agent.build_model(conn, m)
                ok, msg = self._promote_atomically(conn, "shared", m, ws_fqn)
                summary["shared"][m["name"]] = {"promoted": ok, "message": msg}
                print(f"  - shared.{m['name']}: {'PASS' if ok else 'FAIL'} -> {msg}")
                if not ok:
                    raise RuntimeError(f"Shared model {m['name']} failed contract: {msg}")

            if simulate_schema_drift:
                print(f"\n[{self.run_id}] CHAOS: Simulating upstream schema drift on prod.dim_customer (dropping region_name)...")
                conn.execute("ALTER TABLE prod.dim_customer DROP COLUMN region_name")
        finally:
            conn.close()

        print(f"\n[{self.run_id}] Wave 2/3: Running {len(self.config['squads'])} squads in parallel with isolated workspaces...")

        def execute_squad(squad_cfg: Dict[str, Any]) -> Tuple[str, Dict[str, Any]]:
            squad_id = squad_cfg["id"]
            ws_schema = squad_cfg["workspace_schema"]
            agent = SquadAgent(squad_id, ws_schema)
            results: Dict[str, Any] = {}

            with self._write_lock:
                s_conn = duckdb.connect(self.db_path)
                try:
                    for m in squad_cfg["models"]:
                        try:
                            ws_fqn = agent.build_model(
                                s_conn,
                                m,
                                simulate_bad_contract=simulate_bad_contract,
                            )
                            ok, msg = self._promote_atomically(s_conn, squad_id, m, ws_fqn)
                            results[m["name"]] = {"promoted": ok, "message": msg}
                        except Exception as exc:
                            self._log_promotion(
                                s_conn,
                                squad_id,
                                m["name"],
                                f"{ws_schema}.{m['name']}",
                                f"{self.prod_schema}.{m['name']}",
                                "BLOCKED_ERROR",
                                0,
                                str(exc),
                            )
                            results[m["name"]] = {"promoted": False, "message": str(exc)}
                finally:
                    s_conn.close()
            return squad_id, results

        with ThreadPoolExecutor(max_workers=len(self.config["squads"])) as pool:
            futures = [pool.submit(execute_squad, sq) for sq in self.config["squads"]]
            for fut in as_completed(futures):
                squad_id, res = fut.result()
                summary["squads"][squad_id] = res
                for model_name, info in res.items():
                    status = "PASS" if info["promoted"] else "BLOCKED"
                    print(f"  - {squad_id}.{model_name}: {status} -> {info['message']}")

        return summary
