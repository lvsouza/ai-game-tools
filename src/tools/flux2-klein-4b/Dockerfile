FROM rocm/pytorch:rocm7.2.4_ubuntu24.04_py3.12_pytorch_release_2.10.0

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    COMFYUI_DIR=/opt/ComfyUI

RUN apt-get update && apt-get install -y --no-install-recommends \
        git ffmpeg libgl1 libglib2.0-0 libsm6 libxext6 libxrender1 \
        curl ca-certificates \
    && rm -rf /var/lib/apt/lists/*

RUN git clone --depth 1 --branch v0.47.0 https://github.com/comfyanonymous/ComfyUI.git /opt/ComfyUI

WORKDIR /opt/ComfyUI

RUN pip install --no-cache-dir -r requirements.txt \
    && python -c "import torch; print('torch', torch.__version__, '| hip', torch.version.hip); assert torch.version.hip, 'PyTorch nao e build ROCm'"

RUN git clone https://github.com/city96/ComfyUI-GGUF.git /opt/ComfyUI/custom_nodes/ComfyUI-GGUF \
    && git -C /opt/ComfyUI/custom_nodes/ComfyUI-GGUF checkout 6ea2651e7df66d7585f6ffee804b20e92fb38b8a \
    && pip install --no-cache-dir gguf==0.19.0

RUN mkdir -p /opt/ComfyUI/models/diffusion_models \
             /opt/ComfyUI/models/text_encoders \
             /opt/ComfyUI/models/vae \
             /opt/ComfyUI/input \
             /opt/ComfyUI/output \
             /opt/ComfyUI/user

COPY docker/entrypoint.sh /usr/local/bin/entrypoint.sh
RUN chmod +x /usr/local/bin/entrypoint.sh

EXPOSE 8188

ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
CMD ["--listen", "0.0.0.0", "--lowvram"]
