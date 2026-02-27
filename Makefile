.PHONY: install start demo gen-data test test-proxy clean

install:
	uv pip install -e ".[dev]"

start:
	bash scripts/start_proxy.sh

demo:
	python scripts/run_proxy_zt_demo.py

gen-data:
	python scripts/gen_fake_procurement_data.py

test:
	python -m pytest tests/ -v

test-proxy:
	python -m pytest tests/test_proxy_gateway/ tests/test_kg_proxy/ tests/test_proxy_semantic/ -v

clean:
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete 2>/dev/null || true
