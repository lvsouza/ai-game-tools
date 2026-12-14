# aigametools - imagem enxuta (server + interface + instalador).
#
# Nada de terceiros é embutido: nem runtimes, nem pesos, nem animações. O
# usuário baixa, pela tela Configurações → Ferramentas, apenas o que for usar.
# O contexto de build é preparado por ./build-container.sh (cli/, ui/ e
# installers/); este Dockerfile não deve ser construído direto da raiz.
FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    AIGAMETOOLS_HOME=/opt/aigametools \
    AIGAMETOOLS_TOOLS_DIR=/opt/aigametools/tools \
    AIGAMETOOLS_RUNTIMES_DIR=/data/state/runtimes \
    AIGAMETOOLS_INSTALL_ASSETS=/opt/aigametools/cli/installers \
    AIGAMETOOLS_DATA_DIR=/data/state \
    AIGAMETOOLS_WORKSPACE=/data/workspace \
    AIGAMETOOLS_MODE=container \
    AIGAMETOOLS_UI_PYTHON=/usr/bin/python3 \
    AIGAMETOOLS_FETCH_ON_JOB=0

RUN apt-get update && apt-get install -y --no-install-recommends \
      python3 python3-venv python3-dev ca-certificates curl wget git \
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

COPY cli/ /opt/aigametools/cli/
COPY ui/ /opt/aigametools/ui/
COPY installers/ /opt/aigametools/cli/installers/

RUN chmod +x /opt/aigametools/cli/aigametools /opt/aigametools/cli/installer.py \
    && chmod +x /opt/aigametools/cli/recipes/*.sh \
    && mkdir -p /opt/aigametools/tools /data/state/runtimes /data/workspace

VOLUME ["/data"]
EXPOSE 7860

ENTRYPOINT ["/opt/aigametools/cli/aigametools"]
CMD ["ui", "--host", "0.0.0.0", "--port", "7860"]
