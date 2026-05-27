FROM python:3.11-slim

WORKDIR /app

COPY dynamic_ip_monitor.py /app/dynamic_ip_monitor.py
COPY config.example.json /app/config.example.json

CMD ["python", "/app/dynamic_ip_monitor.py", "--config", "/data/config.json"]
