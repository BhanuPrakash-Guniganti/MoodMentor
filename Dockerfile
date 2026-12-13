FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml requirements.txt README.md LICENSE ./
COPY src ./src

RUN pip install --no-cache-dir -e . && \
    python -c "import nltk; [nltk.download(p, quiet=True) for p in ('punkt_tab', 'punkt', 'stopwords', 'vader_lexicon')]" && \
    python -m spacy download en_core_web_sm

COPY alembic.ini ./
COPY sample_data ./sample_data
COPY scripts ./scripts

EXPOSE 8000 8501

CMD ["uvicorn", "moodmentor.api.main:app", "--host", "0.0.0.0", "--port", "8000"]

