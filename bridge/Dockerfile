FROM python:3.10-slim

WORKDIR /app

COPY bridge/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt \
    && groupadd --gid 10001 app \
    && useradd --uid 10001 --gid app --no-create-home \
        --shell /usr/sbin/nologin app

COPY bridge/ bridge/
RUN mkdir -p /app/bridge/state && chown -R app:app /app
USER app

CMD ["python", "-m", "bridge.main"]
