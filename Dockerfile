FROM python:3.11-slim

WORKDIR /app

# libpq-dev supplies PostgreSQL client headers; build-essential supports any
# wheel fallback needed by the ML/database packages.
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    postgresql-client \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY v22.py gradio-ui.py ./
RUN mkdir -p /app/uploads

ENV PYTHONUNBUFFERED=1
EXPOSE 7860

CMD ["python", "gradio-ui.py"]
