FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

RUN useradd --create-home opspilot
COPY data/ data/
COPY src/ src/
COPY eval/ eval/
USER opspilot

# Download the embedding model at build time so that containers start quickly.
RUN python -m src.rag "warm-up"

ENTRYPOINT ["python", "-m"]
CMD ["src.agent", "--help"]
