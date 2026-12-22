FROM python:3.12-slim

RUN useradd --create-home app
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY --chown=app support_agent/ support_agent/
COPY --chown=app data/ data/
COPY --chown=app evals/ evals/

USER app
EXPOSE 8000
CMD ["uvicorn", "support_agent.api:app", "--host", "0.0.0.0", "--port", "8000"]