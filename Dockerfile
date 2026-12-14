FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 TZ=Europe/Sarajevo PYTHONPATH=/app
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY agencija ./agencija
COPY config ./config
COPY prompts ./prompts
COPY knowledge ./knowledge
COPY assets ./assets
COPY rules ./rules
COPY scripts ./scripts
COPY n8n ./n8n
