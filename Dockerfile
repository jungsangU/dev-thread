FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates openssh-client && rm -rf /var/lib/apt/lists/*
WORKDIR /opt/devthread
COPY pyproject.toml /opt/devthread/
COPY src /opt/devthread/src
RUN pip install --no-cache-dir . && useradd -m -u 10001 devthread && mkdir /data && chown devthread:devthread /data
USER devthread
VOLUME ["/data"]
ENTRYPOINT ["devthread", "team-admin", "--data", "/data"]
CMD ["serve", "--host", "0.0.0.0", "--port", "8765", "--cert", "/data/tls.crt", "--key", "/data/tls.key", "--origin", "https://localhost:8765"]
EXPOSE 8765
