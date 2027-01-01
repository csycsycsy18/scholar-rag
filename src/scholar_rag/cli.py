"""JSON CLI. The default profile works without any network service."""

import argparse
import json
from pathlib import Path

from .config import Settings


def main(argv=None):
    parser = argparse.ArgumentParser(prog="scholar-rag")
    parser.add_argument("--config", type=Path)
    parser.add_argument("command", choices=["doctor"])
    args = parser.parse_args(argv)
    settings = Settings.load(args.config)
    print(
        json.dumps(
            dict(profile=settings.profile, embedder=settings.embedder, reranker=settings.reranker)
        )
    )
    return 0
