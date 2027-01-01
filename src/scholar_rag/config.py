"""Explicit profiles. No discovery of .env, password files, skill folders or services."""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

PROFILES = {
    "demo": (None, 0),
    "dev": ("scholar_rag_dev", 55431),
    "test": ("scholar_rag_test", 55432),
}


class UserError(ValueError):
    """Safe-to-display validation error, without payload or credentials."""


def require(condition: object, message: str) -> None:
    if not condition:
        raise UserError(message)


@dataclass(frozen=True)
class Settings:
    home: Path
    profile: str = "demo"
    embedder: str = "off"
    reranker: str = "off"
    ollama_url: str = "http://127.0.0.1:11434"
    model: str = "qwen3-embedding:4b-q8_0"
    dimensions: int = 2560
    rerank_dir: Path | None = None
    strict: bool = False

    def __post_init__(self) -> None:
        require(self.profile in PROFILES, "Only demo, dev and test profiles are supported")
        require(self.embedder in ("off", "ollama"), "Unknown embedding provider")
        require(self.reranker in ("off", "onnx"), "Unknown reranker")
        require(
            isinstance(self.model, str) and self.model.strip() and len(self.model) <= 120,
            "Invalid embedding model",
        )
        require(
            type(self.dimensions) is int and 1 <= self.dimensions <= 16000,
            "Invalid vector dimension",
        )
        require(isinstance(self.ollama_url, str), "Invalid local endpoint")
        url = urlsplit(self.ollama_url)
        require(
            url.scheme == "http"
            and url.hostname in ("127.0.0.1", "localhost", "::1")
            and url.username is None
            and url.password is None
            and not url.query
            and not url.fragment
            and url.path in ("", "/")
            and (url.port is None or url.port > 0),
            "Use a loopback Ollama endpoint",
        )

    @property
    def db_path(self) -> Path:
        return self.home / "demo.sqlite3"

    @classmethod
    def load(cls, config: Path | None = None, **options) -> Settings:
        env = os.environ
        defaults = {}
        if config is None and env.get("SCHOLAR_CONFIG"):
            config = Path(env["SCHOLAR_CONFIG"])
        if config is not None:
            try:
                data = tomllib.loads(config.read_text(encoding="utf-8-sig"))
            except (OSError, tomllib.TOMLDecodeError) as e:
                raise UserError("Cannot read the selected TOML configuration") from e
            require(set(data) <= {"storage", "retrieval"}, "Unsupported configuration section")
            for key, allowed in (
                ("storage", {"profile"}),
                ("retrieval", {"embedder", "reranker", "model", "dimensions"}),
            ):
                block = data.get(key, {})
                require(
                    isinstance(block, dict) and set(block) <= allowed, "Unknown configuration key"
                )
                defaults.update(block)
        if env.get("SCHOLAR_EMBED_MODEL"):
            defaults["model"] = env["SCHOLAR_EMBED_MODEL"]
        defaults.update({k: v for k, v in options.items() if v is not None})
        directory = env.get("SCHOLAR_RERANK_DIR")
        return cls(
            home=Path(
                env.get("SCHOLAR_HOME") or Path.home() / ".local" / "share" / "scholar-rag"
            ).expanduser(),
            ollama_url=env.get("SCHOLAR_OLLAMA_URL") or "http://127.0.0.1:11434",
            rerank_dir=Path(directory).expanduser() if directory else None,
            **defaults,
        )
