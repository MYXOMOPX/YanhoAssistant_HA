FROM python:3.13-alpine
RUN apk add --no-cache openssl tzdata
COPY family.py server.py management.py panel.js /app/
CMD ["python", "-B", "/app/server.py"]
