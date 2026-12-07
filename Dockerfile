FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
RUN useradd --create-home --uid 10001 invoice
COPY requirements-api.txt requirements-dashboard.txt ./
COPY app/ ./app/

FROM base AS api
RUN python -m pip install --no-cache-dir -r requirements-api.txt
USER invoice
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

FROM base AS dashboard
RUN python -m pip install --no-cache-dir -r requirements-dashboard.txt
COPY dashboard/ ./dashboard/
COPY .streamlit/ ./.streamlit/
USER invoice
EXPOSE 8501
CMD ["python", "-m", "streamlit", "run", "dashboard/main.py", "--server.address=0.0.0.0"]
