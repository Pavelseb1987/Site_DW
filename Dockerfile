FROM python:3.12-slim
WORKDIR /app
ENV HOST=0.0.0.0 DATA_DIR=/data
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY public public
COPY server.py reminders.py backups.py .
CMD ["python","server.py"]
