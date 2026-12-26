"""Project requirements are installed into a cached venv (logs stream live)."""
from pathlib import Path

Path("requirements.txt").write_text("Pillow>=10\n")
import PIL  # noqa: E402  available after requirements install
from aigametools import run  # noqa: E402

print("Pillow", PIL.__version__)
# Run: aigametools --py requirements_offline.py --project . --offline
# For local wheels, put them in the project and reference ./pkg.whl in requirements.txt.
