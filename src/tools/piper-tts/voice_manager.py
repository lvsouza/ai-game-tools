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
        print(f"Model already exists: {model_path}")
        return model_path

    print(f"Model not found. Downloading voice from:\n{model_url}")

    # Callback to show progress
    def show_progress(block_num, block_size, total_size):
        downloaded = block_num * block_size
        percent = min(100, downloaded * 100 / total_size) if total_size > 0 else 0
        end = '\r' if downloaded < total_size else '\n'
        print(f"Downloading: {percent:.1f}% ({downloaded // 1024} KB / {total_size // 1024} KB)", end=end)

    try:
        # Download the model with progress
        urllib.request.urlretrieve(model_url, model_path, reporthook=show_progress)

        # Download the config file (JSON) if it exists
        if config_url:
            print(f"Downloading config file from: {config_url}")
            urllib.request.urlretrieve(config_url, model_path + ".json", reporthook=show_progress)

        print("Download completed successfully.")
        return model_path

    except Exception as e:
        print(f"Error downloading the voice: {e}")
        sys.exit(1)
