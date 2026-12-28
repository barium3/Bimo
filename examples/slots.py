"""Experimental lower-level access to native slots and independent decoding."""
import torch
from bimo import Resources, StyleSpace
from bimo.model.decoder import draw
from bimo.model.weights import backbone


@torch.inference_mode()
def main():
    assets = Resources()
    model, vocab = backbone(assets)
    point = torch.tensor(StyleSpace(assets).resolve(), dtype=torch.float32)
    slots, context = model.plan(torch.tensor([[vocab["山"]]]), point[None])
    glyph = draw(model, slots, code=point)[0]
    print("slots", tuple(slots.shape), "context", tuple(context.shape))
    print("points", len(glyph["ink"]), "cap", glyph["cap"])


if __name__ == "__main__":
    main()
