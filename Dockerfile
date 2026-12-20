FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 BFD_HOST=0.0.0.0 BFD_PORT=8791
WORKDIR /app
COPY . /app
RUN useradd -r -u 10001 bfd && mkdir -p /app/data && chown -R bfd /app/data
USER bfd
VOLUME /app/data
EXPOSE 8791
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8791/healthz',timeout=4).status==200 else 1)"
# BFD_TOKEN is required because the container listens on 0.0.0.0 (see docker-compose.yml)
CMD ["python", "run.py"]
