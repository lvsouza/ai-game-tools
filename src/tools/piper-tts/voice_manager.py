import os
import urllib.request
import sys

def ensure_voice(
    voice_dir: str,
    model_name: str,
    model_url: str,
    config_url: str | None = None,
):
    os.makedirs(voice_dir, exist_ok=True)

    model_path = os.path.join(voice_dir, model_name)

    if os.path.exists(model_path):
        print(f"Modelo já existe: {model_path}")
        return model_path

    print(f"Modelo não encontrado. Baixando voz de:\n{model_url}")

    # Callback para mostrar progresso
    def show_progress(block_num, block_size, total_size):
        downloaded = block_num * block_size
        percent = min(100, downloaded * 100 / total_size) if total_size > 0 else 0
        end = '\r' if downloaded < total_size else '\n'
        print(f"Baixando: {percent:.1f}% ({downloaded // 1024} KB / {total_size // 1024} KB)", end=end)

    try:
        # Baixa o modelo com progresso
        urllib.request.urlretrieve(model_url, model_path, reporthook=show_progress)

        # Baixa o arquivo de configuração (JSON) se existir
        if config_url:
            print(f"Baixando arquivo de configuração de: {config_url}")
            urllib.request.urlretrieve(config_url, model_path + ".json", reporthook=show_progress)

        print("Download concluído com sucesso.")
        return model_path

    except Exception as e:
        print(f"Erro ao baixar a voz: {e}")
        sys.exit(1)
