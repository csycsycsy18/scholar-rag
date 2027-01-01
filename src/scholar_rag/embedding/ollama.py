from __future__ import annotations

import json
import math
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Protocol

from ..config import Settings, UserError


class Encoder(Protocol):
    def encode(self, texts: list[str]) -> list[list[float]]: ...


def normalized(vector, dimensions):
    if not isinstance(vector, (list, tuple)) or len(vector) != dimensions:
        raise UserError("Check the configured embedding dimension")
    if any(type(i) not in (int, float) or not math.isfinite(i) for i in vector):
        raise UserError("Invalid embedding")
    norm = math.hypot(*vector)
    if not 0 < norm < float("inf"):
        raise UserError("Invalid embedding norm")
    return [v / norm for v in vector]


class LocalOnly(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise UserError("Embedding endpoint returned a redirect")


@dataclass(frozen=True)
class Ollama:
    settings: Settings

    def encode(self, texts):
        if self.settings.embedder != "ollama":
            raise UserError("Enable local Ollama explicitly before embedding")
        # Bypass system HTTP proxies for the local endpoint. Never follow redirects.
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), LocalOnly())
        data = json.dumps(
            {"model": self.settings.model, "input": texts, "truncate": False}
        ).encode()
        url = self.settings.ollama_url.rstrip("/") + "/api/embed"
        req = urllib.request.Request(url, data, {"Content-Type": "application/json"})
        try:
            with opener.open(req, timeout=90) as resp:
                result = json.loads(resp.read(16000000))["embeddings"]
        except (OSError, KeyError, ValueError, TypeError) as e:
            raise UserError(
                "Local embedding request failed. Check model availability and input length."
            ) from e
        if not isinstance(result, list) or len(result) != len(texts):
            raise UserError("Incomplete embedding batch")
        return [normalized(v, self.settings.dimensions) for v in result]
