"""Load CPU inference tensors with explicit architecture and key checks."""
import torch
from safetensors.torch import load_file

from ..resources import FAMILY, ResourceError, read_json
from .network import Model


def restore(model, path):
    state = load_file(str(path), device="cpu")
    expected = model.state_dict()
    if state.keys() != expected.keys():
        raise ResourceError(f"Incompatible tensor names in {path.name}")
    for key, t in state.items():
        if (t.shape != expected[key].shape or t.dtype != expected[key].dtype
                or not torch.isfinite(t).all()):
            raise ResourceError(f"Invalid tensor {key} in {path.name}")
    model.load_state_dict(state, strict=True)
    return model.eval().requires_grad_(False)


def backbone(assets):
    folder = assets.require("base")
    config = read_json(folder / "config.json")
    vocab = read_json(folder / "vocabulary.json")
    if (not isinstance(vocab, list) or not vocab
            or not all(isinstance(c, str) and len(c) == 1 for c in vocab)
            or len(set(vocab)) != len(vocab)):
        raise ResourceError("Invalid vocabulary")
    if config != {"architecture": FAMILY, "slots": 12, "width": 320,
                   "style_dim": 128, "vocabulary_size": len(vocab)}:
        raise ResourceError("Incompatible Bimo architecture")
    with torch.random.fork_rng(devices=[]):
        net = restore(Model(len(vocab)), folder / "base.safetensors")
    return net, {c: i for i, c in enumerate(vocab)}
