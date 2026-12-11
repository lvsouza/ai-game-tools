# aigametools container - PLACEHOLDER
#
# This image currently ships only the unified CLI/UI. The per-tool runtimes and
# weights are NOT included yet. The intended long-term layout is:
#
#   /opt/aigametools/cli       unified dispatcher + fetch helpers
#   /opt/aigametools/ui        web UI
#   /opt/aigametools/tools     per-tool runtimes (not included yet)
#   /data/state                downloaded weights, jobs, cache and logs
#   /data/workspace            .aigametools/{uploads,outputs} of the UI
#
# Next steps for the real container:
#   - decide how runtimes are delivered (embedded layer, bundle download, OCI);
#   - populate /opt/aigametools/tools/<tool>/usr;
#   - keep heavy weights out of the image and let `aigametools fetch` download
#     them from Hugging Face into /data/state on first use;
#   - set AIGAMETOOLS_FETCH_ON_JOB=1 once runtimes are present.
FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    AIGAMETOOLS_HOME=/opt/aigametools \
    AIGAMETOOLS_TOOLS_DIR=/opt/aigametools/tools \
    AIGAMETOOLS_DATA_DIR=/data/state \
    AIGAMETOOLS_WORKSPACE=/data/workspace \
    AIGAMETOOLS_MODE=container \
    AIGAMETOOLS_UI_PYTHON=/usr/bin/python3 \
    AIGAMETOOLS_FETCH_ON_JOB=0

RUN apt-get update && apt-get install -y --no-install-recommends \
      python3 ca-certificates curl wget tar zstd xz-utils \
      ffmpeg libsndfile1 libgomp1 libstdc++6 \
      libgl1 libglib2.0-0 libegl1 libgbm1 \
      libx11-6 libxext6 libxrender1 libxfixes3 libxi6 libxcursor1 \
      libxrandr2 libxinerama1 libxkbcommon0 libxxf86vm1 \
      libsm6 libice6 libtbb12 \
      libusb-1.0-0 libudev1 libdrm2 libelf1 libpciaccess0 libnuma1 \
      libvulkan1 mesa-vulkan-drivers \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /opt/aigametools

# src/ui contains the Python backend (server.py, tools.json) plus the compiled
# frontend in src/ui/dist (generate it with `cd frontend && npm ci && npm run build`).
COPY src/cli /opt/aigametools/cli
COPY src/ui /opt/aigametools/ui

RUN chmod +x /opt/aigametools/cli/aigametools /opt/aigametools/cli/fetch.py \
    && mkdir -p /opt/aigametools/tools /data/state /data/workspace

VOLUME ["/data"]
EXPOSE 7860

# UI only by default. Override with `docker run ... <command>` if needed.
ENTRYPOINT ["/opt/aigametools/cli/aigametools"]
CMD ["ui", "--host", "0.0.0.0", "--port", "7860"]
