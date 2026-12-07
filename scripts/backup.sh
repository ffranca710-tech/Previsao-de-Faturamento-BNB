#!/bin/sh
# Cópia de segurança: banco (pg_dump) + documentos emitidos. Rode na pasta do docker-compose.yml.
# Uso: ./scripts/backup.sh [pasta_destino]      (padrão: ./backups)
set -eu
DESTINO="${1:-./backups}"
DATA="$(date +%Y%m%d-%H%M%S)"
mkdir -p "$DESTINO"
docker compose exec -T banco pg_dump -U drp -d drp --format=custom > "$DESTINO/banco-$DATA.dump"
docker compose exec -T api tar -C /dados -czf - documentos > "$DESTINO/documentos-$DATA.tar.gz"
( cd "$DESTINO" && sha256sum "banco-$DATA.dump" "documentos-$DATA.tar.gz" > "backup-$DATA.sha256" )
echo "Backup salvo em $DESTINO (banco-$DATA.dump, documentos-$DATA.tar.gz, backup-$DATA.sha256)"
