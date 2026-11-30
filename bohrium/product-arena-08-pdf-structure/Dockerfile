FROM python:3.13-slim

WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
# reproduce.py rebuilds the probe and regenerates execution/results + trace
CMD ["python", "src/reproduce.py"]
