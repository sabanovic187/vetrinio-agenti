FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 TZ=Europe/Sarajevo PYTHONPATH=/app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY agencija ./agencija
COPY config ./config
COPY prompts ./prompts
COPY rules ./rules
COPY scripts ./scripts
