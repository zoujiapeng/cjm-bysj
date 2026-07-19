.PHONY: up down build logs ps test-backend build-frontend backup restore clean

up:
	docker compose up -d --build

down:
	docker compose down

build:
	docker compose build

logs:
	docker compose logs -f --tail=200

ps:
	docker compose ps

test-backend:
	cd backend && python -m pytest

build-frontend:
	cd frontend && npm install && npm run build

backup:
	./scripts/backup.sh

restore:
	@test -n "$(FILE)" || (echo "Usage: make restore FILE=backups/file.sql.gz" && exit 1)
	./scripts/restore.sh "$(FILE)"

clean:
	rm -rf frontend/dist frontend/node_modules backend/.pytest_cache backend/**/__pycache__
