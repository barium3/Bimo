"""Convert trusted, local research artifacts into separate versioned inference packs."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import torch
from safetensors.torch import load_file, save_file

from bimo.resources import FAMILY, FILES, REQUIRES, Resources, digest, read_json


def write_json(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, allow_nan=False, sort_keys=True,
                               separators=(",", ":")) + "\n", encoding="utf-8")


def convert(state, dest):
    if not all(t.is_floating_point() and torch.isfinite(t).all() for t in state.values()):
        raise ValueError("Expected finite floating-point inference state")
    save_file({k: v.detach().cpu().contiguous() for k, v in state.items()}, dest)
    restored = load_file(dest)
    if set(restored) != set(state):
        raise ValueError("Missing tensor after serialization")
    for k, v in state.items():
        t = restored[k]
        if t.dtype != v.dtype or t.shape != v.shape or not torch.equal(t, v):
            raise ValueError(f"Tensor changed: {k}")
    print(dest.name, len(state), "tensors exactly matched")


def export(src, dest):
    if dest.exists():
        raise FileExistsError("Please specify a new output directory")
    for d in FILES:
        (dest / d).mkdir(parents=True)
    base = torch.load(src / "e70.pt", weights_only=True, map_location="cpu")
    planner = torch.load(src / "planner.pt", weights_only=True, map_location="cpu")
    vocab = read_json(src / "classes.json")
    native = "".join(c for c in vocab if 0x4e00 <= ord(c) <= 0x9fff)
    if (native != planner["train"] or planner["sources"]["e70.pt"] != digest(src / "e70.pt")
            or len(vocab) != len(set(vocab)) or len(vocab) != base["model"]["text.0.weight"].shape[0]):
        raise ValueError("Mismatched base, vocabulary or planner")
    convert(base["model"], dest / "base/base.safetensors")
    convert(planner["planner"], dest / "structure/planner.safetensors")
    write_json(dest / "base/vocabulary.json", vocab)
    write_json(dest / "base/config.json", {"architecture": FAMILY, "slots": 12, "width": 320,
                                           "style_dim": 128, "vocabulary_size": len(vocab)})
    styles = read_json(src / "presets.json")
    if len(styles) != 1:
        raise ValueError("Expected one default vector")
    vector = next(iter(styles.values()))
    if len(vector) != 128 or not torch.isfinite(torch.tensor(vector)).all():
        raise ValueError("Invalid style")
    write_json(dest / "style/default.json", vector)
    symbols = read_json(src / "symbols.json")
    write_json(dest / "symbols/ids.json", symbols["ids"])
    write_json(dest / "symbols/strokes.json", symbols["codes"])
    write_json(dest / "extended/ids.json", read_json(src / "extra_ids.json"))
    for name, keys in FILES.items():
        folder = dest / name
        write_json(folder / "manifest.json", {
            "schema": 1, "family": FAMILY, "pack": name,
            "requires": {k: digest(dest / k / "manifest.json") for k in REQUIRES[name]},
            "files": {k: digest(folder / k) for k in keys},
        })
    print(Resources(dest).verify())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    torch.set_num_threads(1)
    args.output.parent.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=args.output.parent) as tmp:
        candidate = Path(tmp) / "assets"
        export(args.source, candidate)
        if args.output.exists():
            raise FileExistsError(args.output)
        candidate.rename(args.output)
