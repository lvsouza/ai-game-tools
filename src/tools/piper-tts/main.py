import subprocess
import wave
import io

from fastapi import FastAPI, Query, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel
from voice_manager import ensure_voice

app = FastAPI()

VOICE_DIR = "/app/voices"


class TTSRequest(BaseModel):
    text: str


def build_voice_urls(country, language, voice_name, quality):
    base = "https://huggingface.co/rhasspy/piper-voices/resolve/main"
    
    model_file = f"{language}-{voice_name}-{quality}.onnx"
    config_file = f"{model_file}.json"

    model_url = f"{base}/{country}/{language}/{voice_name}/{quality}/{model_file}"
    config_url = f"{base}/{country}/{language}/{voice_name}/{quality}/{config_file}"

    return model_file, model_url, config_url


def pcm_to_wav_bytes(pcm_data: bytes, sample_rate: int = 22050) -> bytes:
    buffer = io.BytesIO()

    with wave.open(buffer, "wb") as wf:
        wf.setnchannels(1)       # mono
        wf.setsampwidth(2)       # 16-bit = 2 bytes
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_data)

    return buffer.getvalue()


@app.post("/tts")
def generate_tts(
    body: TTSRequest,

    # Modelo
    language: str = Query("en_US"),
    country: str = Query("en"),
    voice: str = Query("hfc_female"),
    quality: str = Query("medium"),

    # Síntese
    length_scale: float = Query(1.0, ge=0.5, le=2.0),
    noise_scale: float = Query(0.75, ge=0.0, le=1.0),
):
    if not body.text.strip():
        raise HTTPException(status_code=400, detail="Texto vazio")

    model_name, model_url, config_url = build_voice_urls(
        country, language, voice, quality
    )

    voice_path = ensure_voice(
        voice_dir=VOICE_DIR,
        model_name=model_name,
        model_url=model_url,
        config_url=config_url,
    )

    process = subprocess.Popen(
        [
            "piper",
            "--model", voice_path,
            "--output-raw",
            "--length_scale", str(length_scale),
            "--noise_scale", str(noise_scale),
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE
    )

    pcm_data, stderr = process.communicate(
        input=body.text.encode("utf-8")
    )

    if process.returncode != 0:
        raise HTTPException(
            status_code=500,
            detail=stderr.decode("utf-8", errors="replace")
        )

    # Converte PCM → WAV válido
    wav_data = pcm_to_wav_bytes(pcm_data)

    return Response(
        content=wav_data,
        media_type="audio/wav",
        headers={
            "Content-Disposition": "inline; filename=speech.wav"
        }
    )
