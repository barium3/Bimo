"""Generate geometric fixtures and exercise both forward paths, without optimization."""
from pathlib import Path
import tempfile

import numpy as np
import torch

from base import evaluate
from corpus import Corpus
from structure import history, loss, motion_loss
from bimo.model.network import Model
from bimo.structure.planner import Planner
from bimo.syntax import OPS


def fixtures(folder):
    # Two fake groups, two multi-line runs, and two isolated targets.
    meta, ink = [], []
    pattern = np.array([[0, 0, 1], [9, 21, 0], [16, 9, 1], [20, 16, 0]], dtype="f")
    for group in range(2):
        for i in range(128):
            meta.append([group + 1, i // 16, i % 16, 4])
            ink.extend(pattern + [i % 16 * 60, (i // 16) * 64, 0])
    for i in range(2):
        meta.append([-1, -1, i, 4])
        ink.extend(pattern)
    np.save(folder / "val_meta.npy", np.asarray(meta, dtype="i8"))
    np.save(folder / "val_ink.npy", np.asarray(ink, dtype="f"))
    np.save(folder / "val_ref.npy", np.tile(pattern, (512, 1)))
    np.savez(folder / "val_style.npz", group=np.r_[np.repeat([0, 1], 128), 0, 1],
             label=np.arange(512) % 32, length=np.full(512, 4))
    return Corpus("val", folder)


@torch.inference_mode()
def main():
    torch.set_num_threads(1)
    torch.manual_seed(7)
    m = Model(32).eval().requires_grad_(False)
    planner = Planner().eval().requires_grad_(False)
    with tempfile.TemporaryDirectory() as tmp:
        data = fixtures(Path(tmp))
        assert sum(g * len(v) for g, v in data.schedule(0, 12288)) == 258
        scores = evaluate(m, data, "cpu", 1)
        assert len(scores) == 15 and np.isfinite(list(scores.values())).all()
    signals = torch.randn(2, 7, 12, 320)
    z = torch.randn(2, 1 + len(OPS) + 15)
    prediction = planner(signals, z)
    assert prediction.shape == (2, 12, 320)
    cost = loss(prediction, signals[:, 1], signals[:, 0])
    trace = torch.tensor([[0., 0., 1.], [.4, .2, 0.], [.2, 0., 1.]])
    motion = motion_loss(m.eval(), prediction, history([trace, trace]), torch.zeros(1, 1, 320))
    assert torch.isfinite(cost + motion)
    assert all(x.grad is None for model in (m, planner) for x in model.parameters())
    print("Synthetic CPU forward checks passed, including 15 evaluation settings and planner losses.")


if __name__ == "__main__":
    main()
