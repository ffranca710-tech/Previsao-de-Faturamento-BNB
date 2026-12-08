# 1) Telas
FROM node:22-slim AS telas
WORKDIR /frontend
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# 2) API + LibreOffice
FROM python:3.12-slim
# LibreOffice: recálculo de conferência e geração de PDF. A Trebuchet MS do modelo BNB não é
# livre: copie os arquivos .ttf para ./fontes antes do build para o PDF sair com a fonte original.
RUN apt-get update && apt-get install -y --no-install-recommends libreoffice-calc fonts-dejavu fontconfig \
    && rm -rf /var/lib/apt/lists/*
COPY fontes/ /usr/share/fonts/truetype/drp/
RUN fc-cache -f
WORKDIR /app/backend
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ ./
COPY --from=telas /frontend/dist /app/frontend/dist
ENV DRP_PASTA_FRONTEND=/app/frontend/dist DRP_PASTA_DOCUMENTOS=/dados/documentos DRP_PASTA_BACKUPS=/dados/backups
RUN useradd -m drp && mkdir -p /dados/documentos && chown -R drp /app /dados
USER drp
EXPOSE 8000
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
