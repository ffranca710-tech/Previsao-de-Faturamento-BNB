#!/bin/sh
# Restaura um backup feito por backup.sh. APAGA os dados atuais do banco e dos documentos.
# Uso: ./scripts/restaurar.sh backups/banco-AAAAMMDD-HHMMSS.dump backups/documentos-AAAAMMDD-HHMMSS.tar.gz
set -eu
BANCO="$1"; DOCS="$2"
printf "Isto substitui TODOS os dados atuais. Digite RESTAURAR para continuar: "
read -r OK
[ "$OK" = "RESTAURAR" ] || { echo "Cancelado."; exit 1; }
SOMA="$(dirname "$BANCO")/backup-$(basename "$BANCO" .dump | sed 's/^banco-//').sha256"
if [ -f "$SOMA" ]; then ( cd "$(dirname "$BANCO")" && sha256sum -c "$(basename "$SOMA")" ); fi
docker compose stop api
docker compose exec -T banco pg_restore -U drp -d drp --clean --if-exists --no-owner < "$BANCO"
docker compose run --rm -T --no-deps --entrypoint sh api -c "rm -rf /dados/documentos/* && tar -C /dados -xzf -" < "$DOCS"
docker compose start api
echo "Restauração concluída."
