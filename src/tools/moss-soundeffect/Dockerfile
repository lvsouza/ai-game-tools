# MOSS-SoundEffect v2.0 (text -> sound effects) on AMD ROCm, containerized.
#
# GPU alvo desta maquina: AMD Radeon RX 7600 (Navi 33 / gfx1102), 8 GB.
# Usamos as wheels PyTorch da AMD com kernels especificos para gfx1102
# (mesmo padrao ja usado no projeto irmao hunyuan3d-2 nesta maquina).
FROM python:3.12-slim-bookworm

ARG MOSS_COMMIT=6d24d68d3cb785c9ce8b627e18e1ae83c162c7f0
ARG TORCH_VER=2.13.0+rocm10.2.0
ARG TORCHVISION_VER=0.28.0+rocm10.2.0
ARG TORCHAUDIO_VER=2.11.0.2+rocm10.2.0

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    HF_HOME=/data/huggingface \
    HF_HUB_ENABLE_HF_TRANSFER=0 \
    HF_HUB_DISABLE_TELEMETRY=1 \
    OUTPUT_DIR=/data/outputs \
    MODEL_ID=OpenMOSS-Team/MOSS-SoundEffect-v2.0 \
    DEVICE=cuda \
    DTYPE=bfloat16 \
    MAX_INFERENCE_SECONDS=30 \
    PORT=7861 \
    GRADIO_ANALYTICS_ENABLED=False \
    TORCHDYNAMO_DISABLE=1 \
    TORCH_ROCM_AOTRITON_ENABLE_EXPERIMENTAL=1 \
    PYTORCH_ROCM_ARCH=gfx1102 \
    PYTORCH_HIP_ALLOC_CONF=expandable_segments:True \
    CPU_VAE=1 \
    NORMALIZE=1

# Bibliotecas de sistema: audio (ffmpeg/libsndfile), ROCm/PyTorch e build tools.
RUN apt-get update && apt-get install -y --no-install-recommends \
        git \
        curl \
        ca-certificates \
        ffmpeg \
        libsndfile1 \
        build-essential \
        pkg-config \
        ninja-build \
        libgomp1 \
        libnuma1 \
        libelf1 \
        libatomic1 \
        libpciaccess0 \
        libdrm2 \
        libdrm-amdgpu1 \
        libgl1 \
        libglib2.0-0 \
        libsm6 \
        libxext6 \
        libxrender1 \
    && rm -rf /var/lib/apt/lists/*

# PyTorch ROCm com kernels oficiais para gfx1102 (RX 7600).
RUN pip install \
        --index-url https://stable.repo.amd.com/rocm/whl-next/ \
        --extra-index-url https://pypi.org/simple \
        "torch[device-gfx1102]==${TORCH_VER}" \
        "torchvision[device-gfx1102]==${TORCHVISION_VER}" \
        "torchaudio==${TORCHAUDIO_VER}" \
    && python -c "import torch; print('torch', torch.__version__, '| hip', torch.version.hip); assert torch.version.hip, 'PyTorch nao e build ROCm'"

# Codigo upstream pinado + dependencias do pacote (constraints impedem que
# descript-audiotools troque o torch ROCm por um torch CPU).
COPY constraints.txt /tmp/constraints.txt
RUN git clone https://github.com/OpenMOSS/MOSS-TTS.git /opt/MOSS-TTS \
    && git -C /opt/MOSS-TTS checkout -q "${MOSS_COMMIT}" \
    && git -C /opt/MOSS-TTS rev-parse HEAD > /opt/MOSS-TTS/.image-revision \
    && pip install --no-cache-dir -c /tmp/constraints.txt /opt/MOSS-TTS/moss_soundeffect_v2 \
    && python -c "import torch, moss_soundeffect_v2; print('import ok:', torch.__version__)"

# Aplicacao: backend compartilhado, UI Gradio, CLI e entrypoint.
COPY backend.py app.py generate.py entrypoint.sh /opt/app/
RUN chmod +x /opt/app/entrypoint.sh \
    && mkdir -p /data/huggingface /data/outputs

WORKDIR /opt/app
EXPOSE 7861

ENTRYPOINT ["/opt/app/entrypoint.sh"]
CMD ["web"]
