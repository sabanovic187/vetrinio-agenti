FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 TZ=Europe/Sarajevo PYTHONPATH=/app STUDIO_DATA=/data
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg libsndfile1 tzdata libgl1 libegl1 libexpat1 libfontconfig1 && rm -rf /var/lib/apt/lists/*
COPY studio/requirements.txt /tmp/req.txt
RUN pip install --no-cache-dir -r /tmp/req.txt && python -c "import skia, faster_whisper"
COPY studio ./studio
CMD ["uvicorn", "studio.web:app", "--host", "0.0.0.0", "--port", "8300", "--proxy-headers"]
