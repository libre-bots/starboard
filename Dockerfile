FROM ghcr.io/astral-sh/uv:0.13.10 AS uv

FROM python:3.15-slim AS build
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app
COPY pyproject.toml uv.lock README.md LICENSE ./
RUN uv sync --locked --no-dev --no-install-project
COPY src ./src
ARG BRAND_COMMIT=3f81d0383c6c33009de788479c6b8f93792ac532
ADD --chmod=644 https://raw.githubusercontent.com/libre-bots/.github/${BRAND_COMMIT}/brand/starboard/logo.png src/starboard/assets/avatar.png
ADD --chmod=644 https://raw.githubusercontent.com/libre-bots/.github/${BRAND_COMMIT}/brand/starboard/banner.gif src/starboard/assets/banner.gif
ARG VERSION=0.0.0
# The new version makes uv.lock stale for the project itself; the step above already checked the dependencies with --locked.
RUN uv version "$VERSION" --frozen && uv sync --frozen --no-dev --no-editable

FROM python:3.15-slim
RUN useradd --system --uid 10001 --no-create-home bot
COPY --from=build /app/.venv /app/.venv
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1
USER bot
ENTRYPOINT ["python", "-m", "starboard"]
