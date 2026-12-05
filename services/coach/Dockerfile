FROM python:3.12-slim
WORKDIR /app

# Install uv + wget (needed for Docker healthcheck)
RUN apt-get update -qq && apt-get install -y --no-install-recommends wget && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir uv

# Copy workspace files needed for install
COPY pyproject.toml ./
COPY services/coach/pyproject.toml services/coach/
COPY services/coach/src services/coach/src
COPY services/workers/pyproject.toml services/workers/
COPY services/workers/src services/workers/src
COPY packages/contracts/gen/python packages/contracts/gen/python

# Install deps (coach package only)
RUN uv pip install --system -e services/coach

EXPOSE 8000
CMD ["python", "-m", "coach"]
