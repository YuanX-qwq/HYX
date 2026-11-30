FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends poppler-utils && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY . /app/submission
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
RUN mkdir -p /app/output /app/work
CMD ["python3", "/app/submission/tools/nanopub.py", "run", "--case", "/input/case.json", "--out", "/app/output"]
