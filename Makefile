# Financial Data MCP Server + Compliance Agent - developer tasks.
.PHONY: help install server stdio agent token test lint eval bench docker clean

help:  ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | \
		awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-10s\033[0m %s\n", $$1, $$2}'

install:  ## Install the package and dev dependencies
	pip install -r requirements-dev.txt
	pip install -e .

server:  ## Run the MCP server over HTTP (OAuth + MCP transport, :8080)
	uvicorn finmcp.server.app:app --reload --host 0.0.0.0 --port 8080

stdio:  ## Run the MCP server over stdio (for Claude Desktop / MCP clients)
	python -m scripts.run_server --transport stdio

token:  ## Mint an OAuth 2.0 access token (CLIENT=... e.g. analyst-client)
	python -m scripts.get_token $(CLIENT)

agent:  ## Run the compliance agent on a query (Q="...")
	python -m scripts.run_agent "$(Q)"

test:  ## Run the test suite
	pytest -q

lint:  ## Lint with ruff
	ruff check .

eval:  ## Run the tool-selection accuracy eval (naive vs precise descriptions)
	python -m eval.tool_selection_eval

bench:  ## Run the relevance-filter token-usage benchmark
	python -m eval.relevance_filter_benchmark

docker:  ## Build and run the server with docker compose
	docker compose up --build

clean:  ## Remove caches and build artifacts
	rm -rf eval_results build dist *.egg-info src/*.egg-info
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
