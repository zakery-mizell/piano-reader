from __future__ import annotations

import argparse
import sys

from backend.pipeline.transcribe import MUSCRIPTOR_VARIANTS, muscriptor_model_dir


def download_variant(variant: str) -> None:
    try:
        from huggingface_hub import hf_hub_download
        from huggingface_hub.errors import HfHubHTTPError
    except ImportError as exc:  # pragma: no cover - dependency setup error
        raise RuntimeError("muscriptor and huggingface-hub must be installed first") from exc

    destination = muscriptor_model_dir(variant)
    destination.mkdir(parents=True, exist_ok=True)
    repo_id = f"MuScriptor/muscriptor-{variant}"
    try:
        for filename in ("config.json", "model.safetensors"):
            path = hf_hub_download(
                repo_id=repo_id,
                filename=filename,
                local_dir=destination,
            )
            print(f"downloaded {filename}: {path}")
    except HfHubHTTPError as exc:
        raise RuntimeError(
            "Hugging Face access is required. Accept the model license at "
            f"https://huggingface.co/{repo_id}, then run "
            "'backend/.venv/bin/hf auth login' and retry."
        ) from exc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Download gated MuScriptor weights into Piano Reader's ignored local model cache."
    )
    parser.add_argument("variant", nargs="?", choices=MUSCRIPTOR_VARIANTS, default="large")
    args = parser.parse_args(argv)
    try:
        download_variant(args.variant)
    except RuntimeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
