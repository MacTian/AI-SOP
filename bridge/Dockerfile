FROM python:3.10-slim

WORKDIR /app

COPY bridge/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY bridge/ bridge/
RUN mkdir -p /app/bridge/state

CMD ["python", "-m", "bridge.main"]
