@echo off
docker compose exec mongodb mongosh -u root --authenticationDatabase admin -p