# NWC cloud image: one slim image for every Cloud Run service and job,
# so Artifact Registry stays inside its 0.5 GB free allowance.
# Build context is the repository root (see infra/gcp/README.md).
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app
COPY infra/gcp/docker/requirements.txt /tmp/requirements.txt
RUN pip install -r /tmp/requirements.txt && rm /tmp/requirements.txt

# Only what the services need; secrets never enter the image
# (.gcloudignore / .dockerignore also keep .env and *.pem out of the upload).
COPY src/ src/
COPY visualisation/ visualisation/
COPY data/ data/
COPY infra/gcp/docker/run.py run.py

RUN useradd --create-home --uid 10001 nwc && chown -R nwc /app
USER nwc

# Which program runs is picked by NWC_ROLE (see run.py).
ENTRYPOINT ["python", "run.py"]
