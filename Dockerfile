# Image published to Docker Hub and run by Render (port 8501).
# The deploy workflow tags it with a hash of the files the build reads: keep that list
# in .github/workflows/deploy.yml in step with the COPY lines, with the sources of
# the bind mounts and with .dockerignore, which decides what a COPY line copies.
FROM ghcr.io/astral-sh/uv:0.14.0 AS uv

FROM python:3.13-slim AS builder

COPY --from=uv /uv /uvx /bin/

WORKDIR /app

ENV UV_NO_DEFAULT_GROUPS=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=0

RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    uv sync --locked --no-install-project

# Only this stage reads src/ to compile the catalogues: the venv of the builder holds
# the dependencies and nothing of the project, so it does not change with src/.
FROM builder AS locales

COPY src/ ./src/

# The page reads the compiled catalogues with Python gettext, so Babel stays out of the
# runtime groups. `pybabel compile` exits 1 on a folder with no .po file, hence the test.
RUN --mount=type=cache,target=/root/.cache/uv \
    if ls src/tracker/locales/*/LC_MESSAGES/*.po >/dev/null 2>&1; then \
        uvx --from babel==2.19.0 pybabel compile -d src/tracker/locales; \
    fi

FROM python:3.13-slim

RUN useradd --create-home --uid 1000 app

WORKDIR /app

COPY --from=builder --chown=app:app /app/.venv ./.venv
ENV PATH="/app/.venv/bin:$PATH"

# Memory that the allocators keep after the app frees it, on the 512 MB of the free
# plan: Arrow takes its memory from the malloc of the C library, not from mimalloc,
# and glibc makes at most 2 arenas, not one for each visible CPU. src/start.py logs
# the pool at start, and the Docker build check fails when it is not "system".
ENV ARROW_DEFAULT_MEMORY_POOL=system \
    MALLOC_ARENA_MAX=2

COPY --chown=app:app .streamlit/ ./.streamlit/
COPY --chown=app:app src/ ./src/
COPY --from=locales --chown=app:app /app/src/tracker/locales/ ./src/tracker/locales/

# The project goes into the venv in its own small layer, as `app`, so that no file of
# the dependency layer changes owner or mode (a changed file is copied into the new
# layer). The settings of the builder stage are given again: without them uv installs
# the dev and pipeline groups. uv stays out of the image (a bind mount from its stage).
# The uv mount writes `from` before `source`: tests/test_image.py reads the image
# inputs with the pattern `type=bind,source=...`.
USER app
RUN --mount=type=cache,target=/home/app/.cache/uv,uid=1000,gid=1000 \
    --mount=type=bind,from=uv,source=/uv,target=/bin/uv \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    --mount=type=bind,source=README.md,target=README.md \
    UV_NO_DEFAULT_GROUPS=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=0 \
    uv sync --locked --no-compile-bytecode

# The plotly.js file of the points map: a copy of the script of the installed plotly
# package, so the figure and the script have the same version. It is written here, as
# `app`, so that a start of the container writes nothing (a read-only root works) and
# two containers never write it together. PYTHONPATH makes the module the one of src/.
RUN PYTHONPATH=src python -m tracker.display.plotly_file
USER root

# Snapshot of the published events, read when the Hub cannot be reached. It is not
# a file of the repository: the pipeline gives its revision and date, and hashes
# the revision into the image tag. The default builds the head of `main`.
ARG SNAPSHOT_REVISION=main
ARG SNAPSHOT_DATE=
ADD --chown=app:app https://huggingface.co/datasets/sam-bot/europe-hybrid-incidents-nc/resolve/${SNAPSHOT_REVISION}/events.parquet ./data/snapshot/events.parquet
RUN printf '{"revision": "%s", "date": "%s"}\n' "$SNAPSHOT_REVISION" "$SNAPSHOT_DATE" > data/snapshot/snapshot.json \
    && chown -R app:app data/snapshot

# After the COPY lines: the tag is not a file of the repository, so it stays out of
# the tag hash. Streamlit serves it at /app/static/version.txt.
ARG IMAGE_TAG=dev
RUN mkdir -p src/static && echo "$IMAGE_TAG" > src/static/version.txt && chown -R app:app src/static

USER app

EXPOSE 8501

HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8501/_stcore/health', timeout=3)"]

ENTRYPOINT ["streamlit", "run", "src/start.py", "--server.port=8501", "--server.address=0.0.0.0", "--server.fileWatcherType=none"]
