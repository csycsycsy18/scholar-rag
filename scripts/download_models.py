"""Opt-in download of two published files from a pinned Hugging Face snapshot."""

import argparse
import os
import shutil
import urllib.request
from pathlib import Path
from tempfile import TemporaryDirectory

from scholar_rag.retrieval.reranker import ARTIFACTS, SNAPSHOT, verify


def main():
    p = argparse.ArgumentParser()
    p.add_argument("folder", type=Path)
    p.add_argument(
        "--download",
        action="store_true",
        help="Download the public weights. Default: local verification only.",
    )
    args = p.parse_args()
    dest = args.folder.expanduser()
    if args.download and not dest.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        root = "https://huggingface.co/onnx-community/bge-reranker-v2-m3-ONNX/resolve/"
        with TemporaryDirectory(dir=dest.parent) as tmp:
            stage = Path(tmp) / "model"
            stage.mkdir()
            for name in ARTIFACTS:
                with (
                    urllib.request.urlopen(root + SNAPSHOT + "/" + name, timeout=120) as response,
                    (stage / Path(name).name).open("xb") as f,
                ):
                    shutil.copyfileobj(response, f)
            verify(stage)
            if dest.exists():
                raise FileExistsError("Target changed during download")
            os.rename(stage, dest)
    verify(dest)
    print("BGE model and tokenizer verified.")


if __name__ == "__main__":
    main()
