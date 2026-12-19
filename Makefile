BASE ?= http://127.0.0.1:8090
export BASE

.PHONY: help signoz up down reset demo test backend frontend

help:
	@echo "make signoz    - install SigNoz via Foundry (foundryctl cast)"
	@echo "make up         - start BlackBox app stack (backend + frontend)"
	@echo "make down       - stop the app stack"
	@echo "make reset      - reset demo database"
	@echo "make demo       - run the deterministic end-to-end demo scenario"
	@echo "make test       - run backend test suite"

signoz:
	foundryctl cast -f casting.yaml   # VERIFY AGAINST CURRENT OFFICIAL DOCUMENTATION

up:
	docker compose up -d --build

down:
	docker compose down

reset:
	curl -s -X POST $(BASE)/api/demo/reset | tee /dev/stderr

demo:
	bash demo/run_demo.sh

test:
	cd backend && DATABASE_URL="sqlite:////tmp/bb_test.db" LLM_OFFLINE_MODE=true \
		MCP_ENABLED=false python -m pytest -q -p no:cacheprovider

backend:
	cd backend && uvicorn app.main:app --reload --port 8090

frontend:
	cd frontend && NEXT_PUBLIC_API_URL=$(BASE) npm run dev
