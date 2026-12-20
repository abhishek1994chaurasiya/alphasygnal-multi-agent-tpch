# alphasygnal-multi-agent-tpch

Deterministic, contract-driven multi-squad data warehouse orchestration on **DuckDB** using **TPC-H (sf=1)**.

Inspired by the **AWS multi-account / Lake Formation** pattern:
- **Separate AWS Account per team** -> Isolated DuckDB workspace schema per squad (`ws_pricing`, `ws_fulfillment`, `ws_supplier`)
- **Central S3 / Lake Formation Data Lake** -> Shared read-only `raw` schema and consumer-facing `prod` schema
- **EMR local table -> DQ gate -> Lake Formation copy** -> Squad worker builds in workspace -> deterministic contract verifier checks schema/PK/FK/reconciliation -> serialized atomic promoter swaps into `prod` inside a transaction

> **No LLM required in the critical path.** Verification and promotion are strictly deterministic so `prod` stays reliable under concurrent runs, schema drift, and bad data.

## Quickstart (One Command)

```bash
pip install -r requirements.txt
make run          # Generates TPC-H sf=1 (~250 MB) and runs all 3 squads in parallel
```

For a faster dev loop (~5 seconds):
```bash
make run-fast     # Uses sf=0.1
```

## Break-It Demos (for the 90-minute review)

```bash
make test             # Runs pytest suite (clean run, rollback, schema drift, read consistency)
make break-contract   # Injects a contract violation (bad aggregate parity) and proves prod stays untouched
make break-drift      # Injects an upstream schema change and proves dependent squad is blocked safely
```
