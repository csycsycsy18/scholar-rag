"""Optional CPU cross-encoder; no downloads are triggered by queries."""

from __future__ import annotations

from functools import lru_cache
from hashlib import sha256
from pathlib import Path

from ..config import UserError, require

SNAPSHOT = "6f5ff65298512715a1e669753bc754d2bc8f367b"
ARTIFACTS = {
    "onnx/model_int8.onnx": "912fc1215c2dbff6499700534bd8d31253af01573861abbfc43afd1fab6cce5d",
    "tokenizer.json": "8bf8afbfd11306bd872018c53bfdf2e160a56f8edbcf49933324404791c148d3",
}


def verify(directory):
    require(directory, "Set SCHOLAR_RERANK_DIR to the local verified model directory")
    for name, expected in ARTIFACTS.items():
        file = Path(directory) / Path(name).name
        require(file.is_file(), "Missing reranker weights or tokenizer")
        h = sha256()
        with file.open("rb") as stream:
            while data := stream.read(1024 * 1024):
                h.update(data)
        require(h.hexdigest() == expected, "Unexpected model file checksum")


class BGE:
    def __init__(self, folder):
        import onnxruntime as ort
        from tokenizers import Tokenizer

        verify(folder)
        self.tokenizer = Tokenizer.from_file(str(folder / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=512, strategy="longest_first")
        self.tokenizer.enable_padding(pad_id=1, pad_token="<pad>")
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 4
        opts.inter_op_num_threads = 1
        self.session = ort.InferenceSession(
            str(folder / "model_int8.onnx"), opts, providers=["CPUExecutionProvider"]
        )

    def score(self, query, texts):
        import numpy as np

        order = sorted(range(len(texts)), key=lambda i: len(texts[i]))
        result = [0.0] * len(texts)
        for start in range(0, len(order), 4):
            batch = order[start : start + 4]
            tokens = self.tokenizer.encode_batch([(query, texts[i]) for i in batch])
            inputs = {
                "input_ids": np.asarray([p.ids for p in tokens], dtype=np.int64),
                "attention_mask": np.asarray([p.attention_mask for p in tokens], dtype=np.int64),
            }
            values = self.session.run(None, inputs)[0].reshape(-1)
            for i, value in zip(batch, values, strict=True):
                result[i] = float(value)
        return result


@lru_cache(maxsize=1)
def load(folder):
    try:
        return BGE(folder)
    except (OSError, ImportError, RuntimeError) as e:
        raise UserError(
            "Cannot load local BGE model. Install neural dependencies and check the local path."
        ) from e
