# Linux sandbox for icon-creator evaluations: no Edge, Blender or PowerShell, so the engine
# renders SVG with resvg-py. Drawn styles build; Blender styles do not.
FROM python:3.12-slim

RUN apt-get -o Acquire::Retries=3 update && \
    apt-get -o Acquire::Retries=3 install -y --no-install-recommends \
    bash curl git jq procps ripgrep \
    && rm -rf /var/lib/apt/lists/*

RUN python -m pip install --no-cache-dir pillow resvg-py

ENV ICON_CREATOR_RENDERER=resvg

RUN mkdir -p /workspace/skills /workspace/input /workspace/output /logs/verifier /logs/agent

WORKDIR /workspace
