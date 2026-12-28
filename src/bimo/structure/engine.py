"""Load the structure network only when a structural request is made."""
from collections import OrderedDict
import torch

from ..model.weights import restore
from .components import Components
from .features import apply
from .planner import Bank, Planner


class Structure:
    def __init__(self, assets, symbols):
        self.symbols = symbols
        folder = assets.require("structure")
        with torch.random.fork_rng(devices=[]):
            self.planner = restore(Planner(), folder / "planner.safetensors")
        self._banks = OrderedDict()

    def _index(self, net, code):
        key = code.numpy().tobytes()
        if key not in self._banks:
            if len(self._banks) >= 2:
                self._banks.popitem(last=False)
            bank = Bank(net, self.symbols, code)
            if not torch.isfinite(bank.h).all() or not torch.isfinite(bank.coef).all():
                raise ValueError("部件索引数值异常，请减小风格向量的改动")
            self._banks[key] = (bank, Components(bank.lex))
        self._banks.move_to_end(key)
        return self._banks[key]

    def compose(self, net, code, request):
        bank, components = self._index(net, code)
        (signals, attrs), rows = components.make([request], bank)
        return apply(self.planner(signals, attrs), net), rows

    def named(self, net, code, chars):
        bank, _ = self._index(net, code)
        (signals, attrs), rows = bank.inputs(chars)
        plans = [apply(self.planner(s, a), net)
                 for s, a in zip(signals.split(192), attrs.split(192))]
        return torch.cat(plans), [dict(r, via="structure") for r in rows]
