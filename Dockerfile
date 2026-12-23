FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home fan && mkdir /data && chown fan /data
COPY *.py ./
COPY web ./web
ENV HOST=0.0.0.0 PORT=8080 DB_PATH=/data/live.db PYTHONUNBUFFERED=1
USER fan
EXPOSE 8080
CMD ["python","server.py"]
