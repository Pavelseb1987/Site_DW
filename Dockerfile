FROM python:3.12-slim
WORKDIR /app
ENV HOST=0.0.0.0 DATA_DIR=/data
COPY public public
COPY server.py .
CMD ["python","server.py"]
