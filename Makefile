.PHONY: install run test break-contract break-drift clean

PYTHON ?= python3

install:
	$(PYTHON) -m pip install -r requirements.txt

run:
	$(PYTHON) -m src.run_pipeline --sf 1

run-fast:
	$(PYTHON) -m src.run_pipeline --sf 0.1

test:
	$(PYTHON) -m pytest -v

break-contract:
	$(PYTHON) -m src.run_pipeline --sf 0.1 --simulate-bad-contract

break-drift:
	$(PYTHON) -m src.run_pipeline --sf 0.1 --simulate-schema-drift

clean:
	rm -f warehouse.duckdb warehouse.duckdb.wal
