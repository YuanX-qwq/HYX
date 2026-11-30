FROM python:3.11-slim
WORKDIR /app
COPY . /app/submission
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
RUN mkdir -p /app/output /skills
CMD ["python3", "/app/submission/scripts/refcite.py", "run", "--case", "/input/case.json", "--out", "/app/output"]
