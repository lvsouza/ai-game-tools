"""CLI de geracao do MOSS-SoundEffect v2.0 (interface principal do AppImage).

O modelo entende apenas ingles e chines (prompts em portugues viram ruido).

Exemplos:
  mosssfx generate "A chicken clucking and cackling loudly in a barnyard."
  mosssfx generate "A dog barking loudly in a park." -o dog.wav --seconds 10
  mosssfx generate "Heavy rain on a tin roof." --json
"""

import argparse
import json
import os
import sys


def build_parser():
    p = argparse.ArgumentParser(
        prog="mosssfx generate",
        description="Gera um sound effect a partir de texto (ingles/chines).",
    )
    p.add_argument("prompt", nargs="?", default=None, help="descricao do som (ingles/chines)")
    p.add_argument("--prompt", dest="prompt_opt", default=None, help="descricao do som")
    p.add_argument("-o", "--output", default=None,
                   help="arquivo .wav de saida (padrao: ./<slug>-<seed>.wav)")
    p.add_argument("--seconds", type=float, default=10.0, help="duracao do audio (default: 10)")
    p.add_argument("--steps", type=int, default=100, help="passos de difusao (default: 100)")
    p.add_argument("--cfg-scale", type=float, default=4.0, help="CFG (default: 4.0)")
    p.add_argument("--sigma-shift", type=float, default=5.0, help="shift do flow-match (default: 5.0)")
    p.add_argument("--seed", type=int, default=-1, help="seed (-1 = aleatoria)")
    p.add_argument("--negative-prompt", default="", help="o que evitar (ex.: music, speech, hiss)")
    p.add_argument("--max-inference-seconds", type=int,
                   default=int(os.environ.get("MAX_INFERENCE_SECONDS", "30")),
                   help="janela de latente denoised (default: 30)")
    p.add_argument("--device", default=None, help="cuda (ROCm) ou cpu")
    p.add_argument("--dtype", default=None, help="bfloat16, float16 ou float32")
    p.add_argument("--json", action="store_true", help="imprime um unico JSON no stdout")
    p.add_argument("--dry-run", action="store_true", help="mostra o plano sem gerar")
    p.add_argument("--quiet", "-q", action="store_true", help="nao imprime o resumo humano")
    return p


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    prompt = (args.prompt_opt or args.prompt or "").strip()
    if not prompt:
        parser.error("informe o prompt (ex.: mosssfx generate \"A dog barking loudly in a park.\")")

    # Overrides que o backend le na importacao.
    if args.device:
        os.environ["DEVICE"] = args.device
    if args.dtype:
        os.environ["DTYPE"] = args.dtype
    if args.max_inference_seconds:
        os.environ["MAX_INFERENCE_SECONDS"] = str(args.max_inference_seconds)

    # Sem -o: grava no diretorio onde o comando foi chamado.
    if args.output is None:
        os.environ["OUTPUT_DIR"] = os.getcwd()

    output_path = os.path.abspath(args.output) if args.output else None

    if args.dry_run:
        plan = {
            "prompt": prompt,
            "output": output_path or os.path.join(os.getcwd(), "<slug>-<seed>.wav"),
            "seconds": args.seconds,
            "steps": args.steps,
            "cfg_scale": args.cfg_scale,
            "sigma_shift": args.sigma_shift,
            "seed": args.seed,
            "negative_prompt": args.negative_prompt,
            "max_inference_seconds": args.max_inference_seconds,
            "device": os.environ.get("DEVICE", os.environ.get("MOSSSFX_DEVICE", "cuda")),
            "dtype": os.environ.get("DTYPE", "bfloat16"),
            "output_dir": os.environ.get("OUTPUT_DIR"),
        }
        print(json.dumps(plan, indent=2, ensure_ascii=False))
        return 0

    import backend

    try:
        result = backend.generate(
            prompt=prompt,
            seconds=args.seconds,
            steps=args.steps,
            cfg_scale=args.cfg_scale,
            sigma_shift=args.sigma_shift,
            seed=args.seed,
            negative_prompt=args.negative_prompt,
            max_inference_seconds=args.max_inference_seconds,
            output_path=output_path,
        )
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 4

    if args.json:
        print(json.dumps(result, ensure_ascii=False))
        return 0

    if not args.quiet:
        print(f"Prompt   : {prompt}")
        print(f"Arquivo  : {result['path']}")
        print(f"Duracao  : {result['seconds']:.1f}s (compute {result['compute_seconds']}s)")
        print(f"Tempo    : {result['elapsed']:.1f}s")
        print(f"Seed     : {result['seed']}")
        print(f"Device   : {result['device']} ({result['dtype']})")
        if result.get("vram_peak_gb") is not None:
            print(f"Pico VRAM: {result['vram_peak_gb']:.2f} GB")
        if result.get("norm_gain_db"):
            print(
                f"Normalize: ganho {result['norm_gain_db']:+.1f} dB "
                f"(pico original {result['peak_before_norm']:.4f})"
            )
    else:
        print(result["path"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
