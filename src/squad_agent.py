from __future__ import annotations
from pathlib import Path
from typing import Dict, Any
import duckdb


class SquadAgent:
    def __init__(self, squad_id: str, workspace_schema: str):
        self.squad_id = squad_id
        self.workspace_schema = workspace_schema

    def build_model(
        self,
        conn: duckdb.DuckDBPyConnection,
        model_cfg: Dict[str, Any],
        simulate_bad_contract: bool = False,
    ) -> str:
        model_name = model_cfg["name"]
        sql_text = Path(model_cfg["sql"]).read_text(encoding="utf-8").strip().rstrip(";")

        if simulate_bad_contract and model_name == "mart_regional_margin":
            sql_text = sql_text.replace(
                "CAST(SUM(f.l_extendedprice) AS DECIMAL(18, 2)) AS gross_revenue",
                "CAST(SUM(f.l_extendedprice) * 0.85 AS DECIMAL(18, 2)) AS gross_revenue",
            )

        target_fqn = f"{self.workspace_schema}.{model_name}"
        conn.execute(f"CREATE OR REPLACE TABLE {target_fqn} AS {sql_text}")
        return target_fqn
