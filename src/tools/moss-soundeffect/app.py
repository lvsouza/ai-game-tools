"""Interface web (Gradio) para gerar sound effects com o MOSS-SoundEffect v2.0."""

import argparse
import os
import sys

import gradio as gr

import backend

OUTPUT_DIR = backend.OUTPUT_DIR
PRELOAD = os.environ.get("PRELOAD", "1") not in ("0", "false", "no")
HOST = os.environ.get("HOST", "0.0.0.0")
PORT = int(os.environ.get("PORT", "7861"))

DEFAULT_PROMPT = "A chicken clucking and cackling loudly in a barnyard."

# O modelo foi treinado apenas com legendas em ingles e chines. Prompts em
# portugues (ou outros idiomas) tendem a virar ruido/chiado.
PRESETS = {
    "Galinha cacarejando (EN)": DEFAULT_PROMPT,
    "Cachorro latindo (EN)": "A dog barking loudly in a park.",
    "Chuva forte na janela (EN)": "Heavy rain hitting a window with distant thunder.",
    "Teclado mecanico rapido (EN)": "The crisp, rhythmic click-clack of fast typing on a mechanical keyboard.",
    "Passos na neve (EN)": "Footsteps walking slowly on fresh snow, crunchy and quiet.",
    "Fogo de lenha crepitando (EN)": "A campfire crackling with occasional pops and soft wind.",
    "Transito urbano (EN)": "Busy city traffic, cars passing, horns in the distance.",
    "Vento na floresta (EN)": "Strong wind through tall trees, leaves rustling, birds far away.",
    "Onda quebrando na praia (EN)": "Ocean waves gently crashing on a sandy beach.",
    "Ferramenta eletrica (EN)": "An electric drill running and stopping, workshop ambience.",
}


def _status_md(result):
    vram = (
        f"{result['vram_peak_gb']:.2f} GB"
        if result.get("vram_peak_gb") is not None
        else "n/d"
    )
    gain = result.get("norm_gain_db", 0.0)
    return (
        f"**Pronto** — {result['seconds']:.1f}s gerados em {result['elapsed']:.1f}s  \n"
        f"seed={result['seed']} | device={result['device']} | dtype={result['dtype']} | "
        f"pico VRAM={vram} | ganho normalização={gain:+.1f} dB  \n"
        f"arquivo: `{result['path']}`"
    )


def run_generation(prompt, seconds, steps, cfg_scale, sigma_shift, seed, negative_prompt):
    try:
        result = backend.generate(
            prompt=prompt,
            seconds=seconds,
            steps=steps,
            cfg_scale=cfg_scale,
            sigma_shift=sigma_shift,
            seed=seed,
            negative_prompt=negative_prompt,
        )
    except Exception as exc:  # mostra o erro no proprio painel
        raise gr.Error(str(exc))
    return result["path"], result["path"], _status_md(result)


def make_ui():
    info = backend.runtime_info()
    info_line = (
        f"Modelo: `{info['model_id']}` · device: `{info['device']}` · "
        f"dtype: `{info['dtype']}`"
    )
    if info.get("gpu_name"):
        info_line += f" · GPU: `{info['gpu_name']}`"
    info_line += f" · duração máx: `{info['max_inference_seconds']}s`"

    with gr.Blocks(title="MOSS-SoundEffect v2.0") as demo:
        gr.Markdown(
            "# MOSS-SoundEffect v2.0\n"
            "Gere efeitos sonoros a partir de texto (DiT + Flow Matching).\n\n"
            "**Use prompts em inglês ou chinês.** O modelo não entende português: "
            "prompts em PT-BR tendem a gerar apenas ruído/chiado.\n\n" + info_line
        )

        with gr.Row():
            with gr.Column(scale=3):
                preset = gr.Dropdown(
                    choices=list(PRESETS.keys()),
                    value="Galinha cacarejando (EN)",
                    label="Presets (preenche o prompt)",
                )
                prompt = gr.Textbox(
                    label="Prompt (inglês ou chinês)",
                    lines=4,
                    value=DEFAULT_PROMPT,
                )
                with gr.Row():
                    seconds = gr.Slider(
                        1, backend.MAX_INFERENCE_SECONDS, value=min(10, backend.MAX_INFERENCE_SECONDS),
                        step=0.5, label="Duração (s)",
                    )
                    seed = gr.Number(value=-1, precision=0, label="Seed (-1 = aleatória)")
                with gr.Accordion("Parâmetros de amostragem", open=False):
                    steps = gr.Slider(10, 150, value=100, step=1, label="num_inference_steps")
                    cfg_scale = gr.Slider(1.0, 8.0, value=4.0, step=0.1, label="cfg_scale")
                    sigma_shift = gr.Slider(0.0, 10.0, value=5.0, step=0.1, label="sigma_shift")
                    negative_prompt = gr.Textbox(
                        label="Negative prompt",
                        lines=2,
                        value="",
                        info="Opcional. Se sobrar ruído, tente: music, speech, hiss",
                    )
                run_btn = gr.Button("Gerar sound effect", variant="primary")

            with gr.Column(scale=2):
                audio_out = gr.Audio(label="Áudio gerado", type="filepath")
                file_out = gr.File(label="Baixar WAV")
                status = gr.Markdown(value="Aguardando...")

        preset.change(lambda choice: PRESETS.get(choice, choice), inputs=preset, outputs=prompt)
        run_btn.click(
            fn=run_generation,
            inputs=[prompt, seconds, steps, cfg_scale, sigma_shift, seed, negative_prompt],
            outputs=[audio_out, file_out, status],
        )
    return demo


def main():
    parser = argparse.ArgumentParser(description="Interface web do MOSS-SoundEffect v2.0")
    parser.add_argument("--host", default=HOST)
    parser.add_argument("--port", type=int, default=PORT)
    parser.add_argument("--no-preload", action="store_true")
    args = parser.parse_args()

    if PRELOAD and not args.no_preload:
        backend.warmup()
    demo = make_ui()
    demo.queue(max_size=16, default_concurrency_limit=1).launch(
        server_name=args.host,
        server_port=args.port,
        allowed_paths=[OUTPUT_DIR],
        show_error=True,
    )


if __name__ == "__main__":
    main()
