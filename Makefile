.PHONY: backend frontend test seed migrate

backend:
	cd backend && uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

frontend:
	cd frontend && npm run dev

migrate:
	cd backend && alembic upgrade head

seed:
	cd backend && python scripts/seed.py --csv ../data/cleaned_JHR_asterisk_columns_only.csv

test:
	cd backend && pytest
	cd frontend && npm test
