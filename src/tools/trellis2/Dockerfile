# TRELLIS.2 (image -> textured 3D GLB) on AMD ROCm, containerized.
#
# The heavy environment (ROCm + PyTorch + HIP extensions) is built on the FIRST
# start, not at image build: the repo's setup.sh ends with check_install.py,
# which needs a real GPU (torch.cuda.get_device_properties). The resulting venv
# and third_party tree are persisted through ./data bind mounts.
FROM ubuntu:24.04

ARG GPU_ARCH=gfx1102
ARG TRELLIS_COMMIT=577fb7c8f57be2202d149188059ed5f76610f1a9
# Consistent pair available on the AMD index (torchvision 0.29.x requires torch 2.14).
ARG TORCH_PIN=2.14.0+rocm10.2.0
ARG TORCHVISION_PIN=0.29.0+rocm10.2.0
ARG ROCM_PIN=10.2.0

ENV DEBIAN_FRONTEND=noninteractive \
    BACKEND=rocm \
    GPU_ARCH=${GPU_ARCH} \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HF_HOME=/data/huggingface \
    HF_HUB_ENABLE_HF_TRANSFER=0 \
    GRADIO_ANALYTICS_ENABLED=False

RUN apt-get update && apt-get install -y --no-install-recommends \
      git curl ca-certificates build-essential pkg-config \
      python3 python3-venv python3-dev \
      libjpeg-dev zlib1g-dev \
      libgl1 libglib2.0-0 libnuma1 libdrm2 libelf1 libpciaccess0 libgomp1 \
    && rm -rf /var/lib/apt/lists/*

# uv (the setup.sh dependency manager)
RUN curl -LsSf https://astral.sh/uv/install.sh | sh \
    && ln -sf /root/.local/bin/uv /usr/local/bin/uv \
    && ln -sf /root/.local/bin/uvx /usr/local/bin/uvx

# Pinned fork: TRELLIS.2 for consumer GPUs (ROCm from pip, weight streaming, web UI)
RUN git clone https://github.com/4lbi3/trellis2-consumer.git /opt/trellis2 \
    && git -C /opt/trellis2 checkout -q "${TRELLIS_COMMIT}" \
    && echo "${TRELLIS_COMMIT}" > /opt/trellis2/.image-revision

# Point setup.sh at a torch/torchvision pair that actually exists on the AMD index
# (the upstream pins 2.15.0 / 0.29.2; 0.29.2 is not published for gfx1102).
RUN cd /opt/trellis2 \
    && sed -i "s|TORCH_PIN=\"2.15.0+rocm10.2.0\"|TORCH_PIN=\"${TORCH_PIN}\"|" setup.sh \
    && sed -i "s|TORCHVISION_PIN=\"0.29.2+rocm10.2.0\"|TORCHVISION_PIN=\"${TORCHVISION_PIN}\"|" setup.sh \
    && sed -i "s|ROCM_PIN=\"10.2.0\"|ROCM_PIN=\"${ROCM_PIN}\"|" setup.sh \
    && grep -nE 'TORCH_PIN=|TORCHVISION_PIN=|ROCM_PIN=' setup.sh

COPY entrypoint.sh /usr/local/bin/trellis2-entrypoint
RUN chmod +x /usr/local/bin/trellis2-entrypoint

WORKDIR /opt/trellis2
EXPOSE 7860
ENTRYPOINT ["/usr/local/bin/trellis2-entrypoint"]
