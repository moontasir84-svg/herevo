"""HerEvo Sense: a small character-level transformer with five heads.

Characters, not words: it reads Bangla script, Bangla typed in Latin letters, Kiswahili, Spanish and English with one
fixed alphabet, copes with typos and needs no tokenizer download. About 1.5 million weights: small enough to run in
a phone's browser, offline.
"""
from __future__ import annotations

import json

import torch
from torch import nn

MOMENTS = ["paper", "office", "talk", "meeting", "money", "land", "legal", "safety", "mind", "maternity", "periods", "farm", "general"]
URGENCY = ["none", "soon", "now"]
KINDS = ["none", "saving", "repayment", "loan", "income", "expense", "office_fee", "bribe_ask", "promise", "threat", "paper", "health", "land", "event"]
PAPER = ["safe", "check", "danger"]
TAGS = ["O", "B-AMT", "I-AMT", "B-PER", "I-PER", "B-DATE", "I-DATE"]
MAXLEN = 192


def alphabet() -> list[str]:
    """A fixed alphabet, the same for every language and decided before any data: printable ASCII, Latin letters
    with accents, the whole Bangla block, the Bangla full stop and a few quotes and dashes."""
    chars = [chr(c) for c in range(32, 127)]
    chars += list("áéíóúñüÁÉÍÓÚÑÜ¿¡àèìòùâêîôûçãõ")
    chars += [chr(c) for c in range(0x0980, 0x0A00)]
    chars += list("।‘’“”–—…৳")
    return ["<pad>", "<unk>", "<cls>"] + list(dict.fromkeys(chars))


class Vocab:
    def __init__(self, chars: list[str] | None = None):
        self.chars = chars or alphabet()
        self.index = {c: i for i, c in enumerate(self.chars)}

    def encode(self, text: str) -> list[int]:
        return [2] + [self.index.get(c, 1) for c in text[: MAXLEN - 1]]

    def save(self, path: str):
        json.dump(self.chars, open(path, "w"), ensure_ascii=False)

    @classmethod
    def load(cls, path: str):
        return cls(json.load(open(path)))


class Sense(nn.Module):
    def __init__(self, vocab_size: int, d: int = 192, layers: int = 4, heads: int = 4, ff: int = 512, drop: float = 0.1):
        super().__init__()
        self.emb = nn.Embedding(vocab_size, d, padding_idx=0)
        self.pos = nn.Embedding(MAXLEN, d)
        layer = nn.TransformerEncoderLayer(d, heads, ff, drop, batch_first=True, norm_first=True, activation="gelu")
        self.enc = nn.TransformerEncoder(layer, layers, enable_nested_tensor=False)
        self.norm = nn.LayerNorm(d)
        self.moment = nn.Linear(d, len(MOMENTS))
        self.urgency = nn.Linear(d, len(URGENCY))
        self.kind = nn.Linear(d, len(KINDS))
        self.paper = nn.Linear(d, len(PAPER))
        self.tags = nn.Linear(d, len(TAGS))

    def forward(self, ids: torch.Tensor):
        mask = ids == 0
        pos = torch.arange(ids.shape[1], device=ids.device).unsqueeze(0)
        x = self.emb(ids) + self.pos(pos)
        x = self.norm(self.enc(x, src_key_padding_mask=mask))
        keep = (~mask).unsqueeze(-1).float()
        pooled = (x * keep).sum(1) / keep.sum(1).clamp(min=1)
        pooled = (pooled + x[:, 0]) / 2  # the summary token and the average of every character
        return self.moment(pooled), self.urgency(pooled), self.kind(pooled), self.paper(pooled), self.tags(x)
