FROM node:22-bookworm-slim

ARG OPENCODE_VERSION=1.17.18

ENV DEBIAN_FRONTEND=noninteractive \
    VIRTUAL_ENV=/opt/venv \
    PATH=/opt/venv/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    POETRY_NO_INTERACTION=1 \
    POETRY_VIRTUALENVS_CREATE=false \
    OPENCODE_DISABLE_AUTOUPDATE=1 \
    HF_HOME=/home/app/.cache/huggingface

RUN apt-get update \
    && apt-get install --yes --no-install-recommends python3 python3-venv ca-certificates libgomp1 \
    && rm -rf /var/lib/apt/lists/* \
    && python3 -m venv /opt/venv \
    && pip install --no-cache-dir "poetry==2.4.1" \
    && npm install --global "opencode-ai@${OPENCODE_VERSION}" \
    && npm cache clean --force

WORKDIR /app

COPY pyproject.toml poetry.lock ./
RUN poetry config requests.max-retries 5 \
    && for attempt in 1 2 3; do \
        poetry install --only main --no-root && break; \
        if [ "$attempt" = 3 ]; then exit 1; fi; \
        sleep 5; \
    done \
    && python -m spacy download ru_core_news_sm \
    && python -c "import celery, fastapi, jwt, pydantic, pwdlib, torch, numpy; \
import torch as _torch, numpy as _numpy; \
_torch.from_numpy(_numpy.array([1.0], dtype=_numpy.float32))"

COPY . .

RUN useradd --create-home --uid 10001 app \
    && mkdir -p /app/.tmp /home/app/.cache/huggingface /home/app/.local/share/opencode \
    && chmod +x /app/scripts/start-api.sh \
    && chown -R app:app /app /home/app

USER app

EXPOSE 8000

CMD ["/app/scripts/start-api.sh"]