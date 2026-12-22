"""Sentence embeddings with all-MiniLM-L6-v2 (the default Sentence Transformers model, Apache-2.0) in plain numpy.

The same model and the same steps as Sentence Transformers (BERT encoder -> mean pooling -> L2 normalisation),
without PyTorch: this machine's application-control policy blocks PyTorch's compiled files, and onnxruntime has no
build for this Python yet. Weights are read from the model's own safetensors file and text is split by its own
tokenizer (Hugging Face `tokenizers`). Model files live in backend/models/all-MiniLM-L6-v2 (see README to download).
"""
from __future__ import annotations

import json
import struct
from pathlib import Path

MODEL_DIR = Path(__file__).resolve().parents[2] / "models" / "all-MiniLM-L6-v2"
_model = None


def _load_safetensors(path: Path) -> dict:
    import numpy as np
    raw = path.read_bytes()
    n = struct.unpack("<Q", raw[:8])[0]
    header = json.loads(raw[8:8 + n])
    base = 8 + n
    kinds = {"F32": np.float32, "F16": np.float16, "BF16": None, "I64": np.int64}
    out = {}
    for name, meta in header.items():
        if name == "__metadata__":
            continue
        a, b = meta["data_offsets"]
        dt = kinds.get(meta["dtype"])
        if dt is None:  # bf16 -> f32
            u = np.frombuffer(raw[base + a:base + b], dtype=np.uint16).astype(np.uint32) << 16
            arr = u.view(np.float32)
        else:
            arr = np.frombuffer(raw[base + a:base + b], dtype=dt).astype(np.float32)
        out[name.removeprefix("bert.")] = arr.reshape(meta["shape"])
    return out


class MiniLM:
    name = "all-MiniLM-L6-v2"

    def __init__(self, path: Path = MODEL_DIR):
        from tokenizers import Tokenizer
        cfg = json.loads((path / "config.json").read_text())
        self.heads = cfg["num_attention_heads"]
        self.layers = cfg["num_hidden_layers"]
        self.eps = cfg.get("layer_norm_eps", 1e-12)
        self.w = _load_safetensors(path / "model.safetensors")
        import numpy as np
        for k in [k for k in self.w if k.endswith(".weight") and self.w[k].ndim == 2 and "embeddings" not in k]:
            self.w[k + "_T"] = np.ascontiguousarray(self.w[k].T)  # (in, out), contiguous for fast BLAS
        self.tok = Tokenizer.from_file(str(path / "tokenizer.json"))
        self.tok.enable_truncation(max_length=128)
        self.tok.enable_padding(pad_id=0, pad_token="[PAD]")

    def _ln(self, x, p):
        import numpy as np
        m = x.mean(-1, keepdims=True)
        v = ((x - m) ** 2).mean(-1, keepdims=True)
        return (x - m) / np.sqrt(v + self.eps) * self.w[p + ".weight"] + self.w[p + ".bias"]

    def _dense(self, x, p):
        shape = x.shape
        y = x.reshape(-1, shape[-1]) @ self.w[p + ".weight_T"] + self.w[p + ".bias"]
        return y.reshape(*shape[:-1], y.shape[-1])

    @staticmethod
    def _gelu(x):
        import numpy as np
        # exact GELU: 0.5 x (1 + erf(x / sqrt 2)); erf by Abramowitz-Stegun 7.1.26 (error < 1.5e-7)
        z = x / np.sqrt(2.0)
        s = np.sign(z)
        a = np.abs(z)
        t = 1.0 / (1.0 + 0.3275911 * a)
        y = 1.0 - (((((1.061405429 * t - 1.453152027) * t) + 1.421413741) * t - 0.284496736) * t + 0.254829592) * t * np.exp(-a * a)
        return 0.5 * x * (1.0 + s * y)

    def encode(self, texts: list[str], batch_size: int = 64):
        import numpy as np
        out = []
        for i in range(0, len(texts), batch_size):
            enc = self.tok.encode_batch(texts[i:i + batch_size])
            ids = np.array([e.ids for e in enc])
            mask = np.array([e.attention_mask for e in enc], dtype=np.float32)
            types = np.array([e.type_ids for e in enc])
            B, T = ids.shape
            w = self.w
            x = (w["embeddings.word_embeddings.weight"][ids] + w["embeddings.position_embeddings.weight"][np.arange(T)][None]
                 + w["embeddings.token_type_embeddings.weight"][types])
            x = self._ln(x, "embeddings.LayerNorm")
            H = x.shape[-1]
            dh = H // self.heads
            bias = (1.0 - mask)[:, None, None, :] * -1e9
            for L in range(self.layers):
                p = f"encoder.layer.{L}."

                def split(t):
                    return t.reshape(B, T, self.heads, dh).transpose(0, 2, 1, 3)
                q = split(self._dense(x, p + "attention.self.query"))
                k = split(self._dense(x, p + "attention.self.key"))
                v = split(self._dense(x, p + "attention.self.value"))
                sc = q @ k.transpose(0, 1, 3, 2) / np.sqrt(dh) + bias
                sc = np.exp(sc - sc.max(-1, keepdims=True))
                sc /= sc.sum(-1, keepdims=True)
                ctx = (sc @ v).transpose(0, 2, 1, 3).reshape(B, T, H)
                x = self._ln(x + self._dense(ctx, p + "attention.output.dense"), p + "attention.output.LayerNorm")
                inter = self._gelu(self._dense(x, p + "intermediate.dense"))
                x = self._ln(x + self._dense(inter, p + "output.dense"), p + "output.LayerNorm")
            pooled = (x * mask[..., None]).sum(1) / np.clip(mask.sum(1, keepdims=True), 1e-9, None)
            pooled /= np.clip(np.linalg.norm(pooled, axis=1, keepdims=True), 1e-12, None)
            out.append(pooled)
        return np.vstack(out) if out else np.zeros((0, 384), dtype=np.float32)


def load() -> MiniLM | None:
    """The model when its files and numpy/tokenizers are present, else None."""
    global _model
    if _model is False:
        return None
    if _model is None:
        try:
            _model = MiniLM() if (MODEL_DIR / "model.safetensors").exists() else False
        except Exception:  # noqa: BLE001
            _model = False
    return _model or None
