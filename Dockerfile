FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    TZ=UTC

WORKDIR /app

# Runtime deps (requests, websockets) + ccxt (public OHLCV for trader.py).
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt "ccxt>=4.4.0"

COPY . .

CMD ["python", "trader.py", "run", "--interval-seconds", "3600", "--strategy", "all"]
