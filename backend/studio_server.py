"""Zincir icin komut satiri giris noktasi."""
import os
from pathlib import Path

from studio_config import llm_environment
from studio_paths import comfy_root

os.environ.update(llm_environment())
os.environ["STUDIO_COMFY_ROOT"] = str(comfy_root(Path(__file__).resolve().parents[1]))

from server.app import main


if __name__ == "__main__":
    main()
