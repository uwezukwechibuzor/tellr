FROM python:3.12-slim
WORKDIR /app

RUN pip install --no-cache-dir uv

COPY pyproject.toml ./
COPY services/workers/pyproject.toml services/workers/
COPY services/workers/src services/workers/src
COPY services/coach/pyproject.toml services/coach/
COPY services/coach/src services/coach/src
COPY packages/contracts/gen/python packages/contracts/gen/python

RUN uv pip install --system -e services/workers -e services/coach

CMD ["python", "-m", "workers"]
