FROM python:3.12-slim
# LibreOffice: recálculo de conferência e geração de PDF. Fontes: a Trebuchet MS do modelo
# BNB não é livre; instale-a em /usr/share/fonts/truetype/msttcorefonts para PDF fiel.
RUN apt-get update && apt-get install -y --no-install-recommends libreoffice-calc fonts-dejavu fontconfig \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN useradd -m drp && chown -R drp /app
USER drp
EXPOSE 8000
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
