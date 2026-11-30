FROM python:3.12-slim

ARG PIP_INDEX_URL=https://pypi.org/simple
ENV PIP_INDEX_URL=$PIP_INDEX_URL PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 CAMPUS_DB_PATH=/var/lib/campus/campus.sqlite3
WORKDIR /app
COPY server/requirements.txt server/requirements.txt
RUN pip install --no-cache-dir -r server/requirements.txt \
    && useradd --system --create-home campus \
    && install -d -o campus -g campus /var/lib/campus
COPY server/ server/

USER campus
EXPOSE 8000
HEALTHCHECK CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://localhost:8000/api/health', timeout=3).close()"]
CMD ["python", "-m", "uvicorn", "server.main:app", "--host", "0.0.0.0", "--port", "8000"]
