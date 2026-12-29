FROM python:3.14-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 OMP_THREAD_LIMIT=1
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng ca-certificates && rm -rf /var/lib/apt/lists/*
COPY requirements-release.txt .
RUN pip install --no-cache-dir --only-binary=:all: -r requirements-release.txt && pip check
COPY buyorwait/ buyorwait/
COPY db/ db/
COPY frontend/ frontend/
COPY release.py .
USER 10001:10001
EXPOSE 8000
CMD ["python","release.py"]
