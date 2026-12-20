from __future__ import annotations
from dataclasses import dataclass
from typing import List
import duckdb
import yaml


@dataclass
class CheckResult:
    check_name: str
    passed: bool
    detail: str


def _type_matches(actual: str, expected: str) -> bool:
    a = actual.upper()
    e = expected.upper()
    if e == "DECIMAL":
        return "DECIMAL" in a or "DOUBLE" in a or "FLOAT" in a
    if e == "BIGINT":
        return a in ("BIGINT", "INTEGER", "HUGEINT", "INT8", "INT4", "INT")
    return a.startswith(e)


def verify_contract(
    conn: duckdb.DuckDBPyConnection,
    table_fqn: str,
    contract_path: str,
) -> List[CheckResult]:
    with open(contract_path, "r", encoding="utf-8") as f:
        contract = yaml.safe_load(f)

    results: List[CheckResult] = []
    schema, table = table_fqn.split(".")

    cols_rows = conn.execute(
        """
        SELECT column_name, data_type
        FROM information_schema.columns
        WHERE table_schema = ? AND table_name = ?
        """,
        [schema, table],
    ).fetchall()
    actual_cols = {c[0]: c[1] for c in cols_rows}

    missing = [c for c in contract.get("required_columns", {}) if c not in actual_cols]
    if missing:
        results.append(CheckResult("schema_required_columns", False, f"Missing columns: {missing}"))
        return results

    type_mismatches = []
    for col, exp_type in contract.get("required_columns", {}).items():
        if not _type_matches(actual_cols[col], exp_type):
            type_mismatches.append(f"{col}: got {actual_cols[col]}, expected {exp_type}")
    results.append(
        CheckResult(
            "schema_column_types",
            len(type_mismatches) == 0,
            "OK" if not type_mismatches else "; ".join(type_mismatches),
        )
    )

    row_count = conn.execute(f"SELECT COUNT(*) FROM {table_fqn}").fetchone()[0]
    min_rows = contract.get("min_rows", 1)
    results.append(CheckResult("min_rows", row_count >= min_rows, f"rows={row_count} (min={min_rows})"))

    for col in contract.get("not_null", []):
        nulls = conn.execute(f"SELECT COUNT(*) FROM {table_fqn} WHERE {col} IS NULL").fetchone()[0]
        results.append(CheckResult(f"not_null_{col}", nulls == 0, f"nulls={nulls}"))

    pk = contract.get("primary_key", [])
    if pk:
        pk_expr = ", ".join(pk)
        dup_groups = conn.execute(
            f"""
            SELECT COUNT(*) FROM (
                SELECT {pk_expr} FROM {table_fqn}
                GROUP BY {pk_expr} HAVING COUNT(*) > 1
            )
            """
        ).fetchone()[0]
        results.append(CheckResult("primary_key_unique", dup_groups == 0, f"duplicate_keys={dup_groups}"))

    for fk in contract.get("foreign_keys", []):
        col = fk["column"]
        ref_table = fk["ref_table"]
        ref_col = fk["ref_column"]
        orphans = conn.execute(
            f"""
            SELECT COUNT(*) FROM {table_fqn} t
            LEFT JOIN {ref_table} r ON t.{col} = r.{ref_col}
            WHERE t.{col} IS NOT NULL AND r.{ref_col} IS NULL
            """
        ).fetchone()[0]
        results.append(CheckResult(f"fk_{col}_to_{ref_table}", orphans == 0, f"orphans={orphans}"))

    for rec in contract.get("reconciliation", []):
        src_val = float(conn.execute(rec["source_sql"]).fetchone()[0])
        tgt_val = float(conn.execute(rec["target_sql"].format(table=table_fqn)).fetchone()[0])
        tol = float(rec.get("tolerance", 0.0))
        diff = abs(src_val - tgt_val)
        results.append(
            CheckResult(
                f"parity_{rec['name']}",
                diff <= tol,
                f"source={src_val:.2f}, target={tgt_val:.2f}, diff={diff:.4f}, tol={tol}",
            )
        )

    return results
