# =============================================================================
# ACE-Step 1.5 — CPU-only Dockerfile
# =============================================================================
#
# Self-contained CPU runtime (no GPU/ROCm/CUDA). Models are mounted from
# ./checkpoints (or downloaded on first use). This is the Docker alternative to
# the AppImage/CLI; the AppImage is the primary deliverable.
#
# Build:  docker compose build
# Run:    docker compose up -d      -> Gradio + API on :7860
# =============================================================================

FROM python:3.12-slim

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

RUN apt-get update && apt-get install -y --no-install-recommends \
        git \
        curl \
        ca-certificates \
        build-essential \
        ffmpeg \
        libsndfile1 \
    && rm -rf /var/lib/apt/lists/*

# ---- Project source (pinned commit) ----
ARG ACESTEP_REF=ca1e85fe9430179831e6bc6be790c332190a3866
RUN git init -q /app \
 && cd /app \
 && git remote add origin https://github.com/ACE-Music/ACE-Step-1.5.git \
 && git fetch -q --depth 1 origin "${ACESTEP_REF}" \
 && git checkout -q FETCH_HEAD \
 && rm -rf /app/.git

WORKDIR /app
COPY generate_direct.py /app/generate_direct.py
COPY appimage/patch_source.py /app/patch_source.py
COPY appimage/shims /app/shims

# ---- CPU-only PyTorch + dependencies ----
RUN python -m pip install --upgrade pip wheel \
 && python -m pip install \
        --index-url https://download.pytorch.org/whl/cpu \
        --extra-index-url https://pypi.org/simple \
        "torch==2.14.0+cpu" \
 && python -m pip install \
        "transformers>=4.51.0,<4.58.0" \
        "diffusers" \
        "gradio==6.2.0" \
        "matplotlib>=3.7.5" \
        "scipy>=1.10.1" \
        "soundfile>=0.13.1" \
        "loguru>=0.7.3" \
        "einops>=0.8.1" \
        "accelerate>=1.12.0" \
        "fastapi>=0.110.0" \
        "diskcache" \
        "uvicorn[standard]>=0.27.0" \
        "python-multipart>=0.0.18" \
        "python-dotenv" \
        "numba>=0.63.1" \
        "vector-quantize-pytorch>=1.27.15" \
        "toml" \
        "safetensors" \
        "modelscope" \
        "peft>=0.18.0" \
        "lycoris-lora" \
        "lightning>=2.0.0" \
        "tensorboard>=2.20.0" \
        "typer-slim>=0.21.1" \
        "pytorch-wavelets>=1.3.0" \
        "pywavelets>=1.9.0" \
        "xxhash" \
        "pyyaml" \
        "setuptools>=77,<81" \
        "imageio-ffmpeg" \
 && python /app/patch_source.py /app

# Workaround for upstream examples/output path lookups.
RUN mkdir -p /app/checkpoints /app/output /app/gradio_outputs /app/hf_cache \
 && ln -sfn /app/examples /app/acestep/ui/examples \
 && ln -sfn /app/gradio_outputs /app/acestep/ui/gradio_outputs

ENV PYTHONPATH=/app:/app/shims \
    HF_HOME=/app/hf_cache \
    HF_HUB_OFFLINE=0 \
    ACESTEP_DEVICE=cpu \
    ACESTEP_LM_DEVICE=cpu \
    ACESTEP_LM_BACKEND=pt \
    ACESTEP_CONSTRAINED_DECODING=false \
    ACESTEP_CONFIG_PATH=acestep-v15-turbo \
    ACESTEP_LM_MODEL_PATH=acestep-5Hz-lm-0.6B \
    ACESTEP_CHECKPOINTS_DIR=/app/checkpoints \
    ACESTEP_MODE=gradio \
    GRADIO_SERVER_NAME=0.0.0.0 \
    GRADIO_PORT=7860 \
    ACESTEP_API_PORT=8001 \
    MALLOC_ARENA_MAX=2 \
    MALLOC_TRIM_THRESHOLD_=131072 \
    TOKENIZERS_PARALLELISM=false

EXPOSE 7860 8001

HEALTHCHECK --interval=30s --timeout=10s --start-period=600s --retries=3 \
    CMD curl -fsS "http://localhost:${GRADIO_PORT:-7860}/health" >/dev/null 2>&1 \
     || curl -fsS "http://localhost:${ACESTEP_API_PORT:-8001}/health" >/dev/null 2>&1 \
     || curl -fsS "http://localhost:${GRADIO_PORT:-7860}/" >/dev/null 2>&1 \
     || exit 1

COPY <<'ENTRYPOINT_EOF' /app/docker-entrypoint.sh
#!/usr/bin/env bash
set -euo pipefail

echo "==========================================="
echo "  ACE-Step 1.5 — CPU-only container"
echo "==========================================="
echo "Mode      : ${ACESTEP_MODE:-gradio}"
echo "Python    : $(python --version 2>&1)"
echo "PyTorch   : $(python -c 'import torch; print(torch.__version__)' 2>/dev/null || echo 'N/A')"
echo "Device    : cpu"
echo "==========================================="

case "${ACESTEP_MODE:-gradio}" in
  generate)
    exec python /app/generate_direct.py "$@"
    ;;
  download)
    exec python -m acestep.model_downloader "$@"
    ;;
  api)
    exec python -m acestep.api_server \
        --host "${ACESTEP_API_HOST:-0.0.0.0}" \
        --port "${ACESTEP_API_PORT:-8001}" \
        ${ACESTEP_EXTRA_ARGS:-}
    ;;
  *)
    exec python -m acestep.acestep_v15_pipeline \
        --server-name "${GRADIO_SERVER_NAME:-0.0.0.0}" \
        --port "${GRADIO_PORT:-7860}" \
        --device cpu \
        --language "${LANGUAGE:-en}" \
        --backend pt \
        --init_service true \
        --config_path "${ACESTEP_CONFIG_PATH:-acestep-v15-turbo}" \
        --lm_model_path "${ACESTEP_LM_MODEL_PATH:-acestep-5Hz-lm-0.6B}" \
        --init_llm true \
        --offload_to_cpu false \
        --offload_dit_to_cpu false \
        --quantization none \
        --enable-api \
        ${ACESTEP_EXTRA_ARGS:-}
    ;;
esac
ENTRYPOINT_EOF

RUN chmod +x /app/docker-entrypoint.sh

ENTRYPOINT ["/app/docker-entrypoint.sh"]
