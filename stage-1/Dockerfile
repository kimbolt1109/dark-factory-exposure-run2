FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PORT=8080 \
    DATA_DIR=/var/lib/exposure

WORKDIR /srv
COPY app ./app
RUN mkdir -p "$DATA_DIR"

EXPOSE 8080
CMD ["python", "-m", "app"]
