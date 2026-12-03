"""Export HerEvo Sense to ONNX (the server and the phone browser run the same file), then shrink it to 8-bit.

Run: python3 sense/export.py   -> sense/out/sense.onnx, sense/out/sense.int8.onnx, copied to the app and the web.
"""
from __future__ import annotations

import json
import os
import shutil
import sys

import torch

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from model import BUCKETS, KINDS, MOMENTS, PAPER, TAGS, URGENCY, Sense, Vocab, grams  # noqa: E402


def main():
    out = os.path.join(HERE, "out")
    vocab = Vocab.load(os.path.join(out, "vocab.json"))
    cfg = os.path.join(out, "config.json")
    m = Sense(len(vocab.chars), **(json.load(open(cfg)) if os.path.exists(cfg) else {}))
    m.load_state_dict(torch.load(os.path.join(out, "sense.pt"), map_location="cpu"))
    m.eval()
    text = "আজ সমিতিতে ৫০ টাকা জমা দিলাম"
    ids = torch.tensor([vocab.encode(text)])
    gids = torch.tensor([grams(text, vocab.index)])
    path = os.path.join(out, "sense.onnx")
    from torch.export import Dim
    # The newer exporter keeps every length symbolic (the older one fixed the attention shapes to the sample's length).
    b, n, g = Dim("b", max=512), Dim("n", min=2, max=192), Dim("g", min=2, max=768)
    torch.onnx.export(m, (ids, gids), path, input_names=["ids", "gids"], output_names=["moment", "urgency", "kind", "paper", "tags"],
                      dynamic_shapes={"ids": {0: b, 1: n}, "gids": {0: b, 1: g}}, opset_version=18, dynamo=True, external_data=False)
    import onnx
    mp = onnx.load(path)
    mp.graph.ClearField("value_info")  # the exporter's shape notes confuse the quantizer's own shape pass
    onnx.save(mp, path)
    from onnxruntime.quantization import QuantType, quantize_dynamic
    q = os.path.join(out, "sense.int8.onnx")
    quantize_dynamic(path, q, weight_type=QuantType.QInt8)
    labels = {"moments": MOMENTS, "urgency": URGENCY, "kinds": KINDS, "paper": PAPER, "tags": TAGS, "buckets": BUCKETS}
    json.dump(labels, open(os.path.join(out, "labels.json"), "w"))
    results = os.path.join(HERE, "results.json")
    for dest in (os.path.join(HERE, "..", "backend", "app", "sense_model"), os.path.join(HERE, "..", "web", "sense")):
        os.makedirs(dest, exist_ok=True)
        for f in ("sense.int8.onnx", "vocab.json", "labels.json"):
            shutil.copy(os.path.join(out, f), dest)
        if os.path.exists(results):
            r = json.load(open(results))
            r["weights"] = sum(p.numel() for p in m.parameters())
            r["size_mb"] = round(os.path.getsize(q) / 1e6, 1)
            json.dump({k: v for k, v in r.items() if k != "mistakes"}, open(os.path.join(dest, "results.json"), "w"), ensure_ascii=False, indent=1)
    for f in (path, q):
        print(f, round(os.path.getsize(f) / 1e6, 2), "MB")


if __name__ == "__main__":
    main()
