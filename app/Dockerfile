FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY app/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app/heartbeat_service.py .
RUN useradd --create-home appuser
USER appuser
EXPOSE 8000
CMD ["python", "heartbeat_service.py"]
