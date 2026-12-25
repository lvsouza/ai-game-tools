# aigametools - slim image (server + UI + installer).
#
# No third-party content is embedded: no runtimes, no weights, no animations.
# The user downloads only what they will use from the Settings → Tools screen.
# The build context is prepared by ./build-container.sh (cli/, ui/ and
# installers/); this Dockerfile must not be built directly from the root.
FROM ubuntu:24.04

ARG AIGAMETOOLS_VERSION=dev
ARG AIGAMETOOLS_REVISION=unknown
ARG AIGAMETOOLS_SOURCE=https://github.com/lvsouza/ai-game-tools

LABEL org.opencontainers.image.title="AIGameTools" \
      org.opencontainers.image.description="Local AI generation suite: audio, image, 3D, rigging and animation" \
      org.opencontainers.image.url="https://github.com/lvsouza/ai-game-tools" \
      org.opencontainers.image.source="${AIGAMETOOLS_SOURCE}" \
      org.opencontainers.image.version="${AIGAMETOOLS_VERSION}" \
      org.opencontainers.image.revision="${AIGAMETOOLS_REVISION}" \
      org.opencontainers.image.licenses="Apache-2.0"

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    AIGAMETOOLS_HOME=/opt/aigametools \
    AIGAMETOOLS_LIB_DIR=/opt/aigametools/lib \
    AIGAMETOOLS_SDK_DIR=/opt/aigametools/sdk \
    AIGAMETOOLS_TOOLS_DIR=/opt/aigametools/tools \
    AIGAMETOOLS_RUNTIMES_DIR=/data/state/runtimes \
    AIGAMETOOLS_INSTALL_ASSETS=/opt/aigametools/installer/installers \
    AIGAMETOOLS_DATA_DIR=/data/state \
    AIGAMETOOLS_WORKSPACE=/data/workspace \
    AIGAMETOOLS_MODE=container \
    AIGAMETOOLS_VERSION=${AIGAMETOOLS_VERSION} \
    AIGAMETOOLS_COMMIT=${AIGAMETOOLS_REVISION} \
    AIGAMETOOLS_UI_PYTHON=/usr/bin/python3 \
    AIGAMETOOLS_FETCH_ON_JOB=0

RUN apt-get update && apt-get install -y --no-install-recommends \
      python3 python3-pip python3-venv python3-dev python3-numpy python3-pil \
      ca-certificates curl wget git \
      build-essential pkg-config cmake ninja-build \
      tar gzip zstd xz-utils \
      ffmpeg libsndfile1 libgomp1 libstdc++6 \
      libjpeg-dev zlib1g-dev \
      libgl1 libglib2.0-0 libegl1 libgbm1 \
      libx11-6 libxext6 libxrender1 libxfixes3 libxi6 libxcursor1 \
      libxrandr2 libxinerama1 libxkbcommon0 libxxf86vm1 \
      libsm6 libice6 libtbb12 \
      libusb-1.0-0 libudev1 libdrm2 libelf1 libpciaccess0 libnuma1 \
      libvulkan1 libvulkan-dev glslc spirv-headers mesa-vulkan-drivers \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /opt/aigametools

COPY VERSION /opt/aigametools/VERSION
COPY lib/ /opt/aigametools/lib/
COPY sdk/ /opt/aigametools/sdk/
COPY ui/ /opt/aigametools/ui/
COPY installer/ /opt/aigametools/installer/
COPY installers/ /opt/aigametools/installer/installers/

RUN chmod +x /opt/aigametools/installer/installer.py \
    && chmod +x /opt/aigametools/installer/recipes/*.sh \
    && mkdir -p /opt/aigametools/tools /data/state/runtimes /data/workspace

VOLUME ["/data"]
EXPOSE 7860

CMD ["python3", "/opt/aigametools/ui/server.py", "--host", "0.0.0.0", "--port", "7860"]
