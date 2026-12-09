FROM python:3.12-slim

WORKDIR /code

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY ./app ./app
COPY alembic.ini .
COPY ./migrations ./migrations
COPY start.sh .
RUN mkdir -p logs

# Production: migrations, then the server (start.sh). docker-compose.yml (local development) runs it with
# --reload instead. --no-access-log: every request is written once, by our logger middleware.
CMD ["sh", "start.sh"]
