"""Public Bimo interface. Imports of the numerical runtime happen at load time."""
from functools import cached_property
from threading import RLock

from copy import deepcopy

from .errors import BimoError
from .layout import Layout
from .prefix import prepare
from .resources import FAMILY
from .result import Result
from .style import StyleSpace, explore
from .syntax import Formula, formula, units

PUNCTUATION = {"，": ",", "！": "!", "？": "?", "：": ":", "；": ";"}


class Bimo:
    """CPU writer with independent glyphs and optional causal page decoding."""

    @classmethod
    def load(cls, assets=None, *, style="default", threads=None, cache_dir=None,
             local_files_only=False, token=None):
        """Load a directory, BIMO_HOME or the pinned Hub snapshot, in that order."""
        from .hub import resolve
        resources = resolve(assets, cache_dir=cache_dir, local_files_only=local_files_only, token=token)
        return cls._load(resources, style, threads)

    @classmethod
    def from_pretrained(cls, repo_id=None, *, revision=None, cache_dir=None, local_files_only=False,
                        force_download=False, token=None, style="default", threads=None):
        """Use a verified Hub snapshot even if BIMO_HOME points to local assets."""
        from .hub import download
        resources = download(repo_id, revision=revision, cache_dir=cache_dir, token=token,
                             local_files_only=local_files_only, force_download=force_download)
        return cls._load(resources, style, threads)

    @classmethod
    def _load(cls, resources, style, threads):
        resources.require("base")
        space = StyleSpace(resources)
        point = space.resolve(style)
        try:
            import torch
            from .model.weights import backbone
        except ImportError as exc:
            raise RuntimeError("Install the Bimo inference extra (torch, numpy, safetensors).") from exc
        if threads is not None:
            if type(threads) is not int or threads < 1:
                raise BimoError("threads must be a positive integer")
            torch.set_num_threads(threads)
        net, vocab = backbone(resources)
        return cls(resources, space, point, net, vocab)

    def __init__(self, resources, space, point, net, vocab):
        self.assets = resources
        self.style = space
        self.styles = space  # compatibility alias
        self._point = point
        self._net = net
        self._vocab = vocab
        self._lock = RLock()

    @cached_property
    def _symbols(self):
        from .structure.symbols import Symbols
        return Symbols(self.assets, self._vocab)

    @cached_property
    def _structure(self):
        from .structure.engine import Structure
        return Structure(self.assets, self._symbols)

    def _spelling(self, char):
        return self._symbols.spelling(char)

    def get_style(self):
        with self._lock:
            return self._point.copy()

    def set_style(self, style="default"):
        with self._lock:
            self._point = self.style.resolve(style)
        return self

    def explore(self, *, seed, amount, origin=None):
        point = self.get_style() if origin is None else self.styles.resolve(origin)
        return explore(point, seed=seed, amount=amount)

    def compose(self, expression, *, style=None):
        """Produce precisely one structural glyph without using a target embedding."""
        rows, _ = self._generate([formula(expression, self._spelling)], style)
        return rows[0]

    def write(self, text, *, style=None, continuous=None, prefix=None, partial=None,
              map_punctuation=None, max_glyphs=None, layout=None, **placement) -> Result:
        """Write text or IDS. Complete records inherit their style and writing mode.

        Raw points imply an unfinished last glyph. Layout is applied to a separate
        view after decoding, so placement can never affect continuation coordinates.
        """
        from . import __version__
        import torch
        if isinstance(prefix, dict) and ("schema_version" in prefix or "glyphs" in prefix):
            prefix = Result.from_dict(prefix, pen=self)
        saved = prefix if isinstance(prefix, Result) else None
        meta = saved.metadata if saved is not None else {}
        if saved is not None:
            if style is None:
                style = saved.style
            if partial is None:
                partial = meta.get("unfinished", False)
        if continuous is None:
            continuous = meta.get("continuous", False)
        if map_punctuation is None:
            map_punctuation = meta.get("map_punctuation", False)
        if type(map_punctuation) is not bool:
            raise BimoError("map_punctuation 应为布尔值")
        if max_glyphs is not None and (type(max_glyphs) is not int or max_glyphs < 1):
            raise BimoError("max_glyphs 应为正整数")
        inherit = saved is not None and layout is None and not placement
        spec = saved._layout if inherit else Layout.parse(layout, **placement)
        steps = saved._transforms if inherit else ()
        tokens, flow, mapped = self._tokens(text, spec, map_punctuation)
        if max_glyphs is not None and len(tokens) > max_glyphs:
            raise BimoError(f"请输入 1 至 {max_glyphs} 个书写单元", code="too_many_units")
        independent = saved is not None and not continuous and not meta.get("continuous", False)
        supplied, partial = prepare(prefix, tokens, continuous, partial, independent=independent)
        if independent:
            rows, point = self._resume_independent(tokens, saved, supplied, partial, style)
        else:
            rows, point = self._generate(tokens, style, continuous, supplied, partial)
            # The page decoder consumed these as fixed context, even if a
            # previous run had hit the point cap. Preserve that fact.
            if saved is not None:
                for i in range(len(supplied)-int(partial)):
                    rows[i]["cap"] = saved[i].get("cap", False)
                    rows[i]["style"] = saved[i].get("style", meta.get("style", "custom"))
        for i, original in mapped.items():
            rows[i]["original"] = original
        structural = any(row.get("via", "native") != "native" for row in rows)
        return Result(rows, style=point, pen=self, layout=spec, transforms=steps, metadata={
            "version": __version__, "model": FAMILY,
            "base_revision": self.assets.revision("base"),
            "planner_revision": self.assets.revision("structure") if structural else None,
            "torch": str(torch.__version__), "threads": torch.get_num_threads(),
            "text": text, "map_punctuation": map_punctuation, "flow": flow,
            "style": self.style.name(point),
            "continuous": continuous, "partial": partial, "prefix_units": len(supplied),
        })

    def _tokens(self, text, spec, map_punctuation):
        if isinstance(text, str):
            text = text.replace("\r\n", "\n").replace("\r", "\n")
        tokens, flow, mapped = [], [], {}
        for token in units(text, self._spelling, keep_whitespace=True):
            i = len(tokens)
            if isinstance(token, str):
                if token.isspace():
                    if spec is None:
                        raise BimoError("空格或换行需要启用排版，例如 layout=Layout()",
                                        code="unsupported_space", unit=i+1, token=token)
                    flow.append("\n" if token == "\n" else "    " if token == "\t" else " ")
                    continue
                if token in PUNCTUATION and token not in self._vocab:
                    target = PUNCTUATION[token]
                    if not map_punctuation or target not in self._vocab:
                        raise BimoError("未收录。请改用受支持的标点。", code="unsupported_punctuation",
                                        unit=i+1, token=token)
                    mapped[i], token = token, target
            flow.append("g")
            tokens.append(token)
        if not tokens:
            raise BimoError("请先输入一个字或结构式", code="empty_text")
        return tokens, "".join(flow), mapped

    def _resume_independent(self, tokens, saved, supplied, partial, style):
        """Keep complete glyphs intact, prime only the cut unit, then restart."""
        fixed = len(supplied) - int(partial)
        rows = deepcopy(list(saved)[:fixed])
        for row in rows:
            row["given"] = len(row["ink"])
        point = self.style.resolve(style)
        if partial:
            last = dict(supplied[-1], row=0)
            part, _ = self._generate(tokens[fixed:fixed+1], point, False, [last], True)
            rows.extend(part)
        if len(supplied) < len(tokens):
            rest, _ = self._generate(tokens[len(supplied):], point)
            rows.extend(rest)
        if len(rows) > 1:
            for row in rows:
                row.pop("row", None)
        return rows, point

    def _generate(self, tokens, style, continuous=False, prefix=None, partial=False):
        import torch
        point = self.get_style() if style is None else self.style.resolve(style)
        name = self.style.name(point)
        code = torch.tensor(point, dtype=torch.float32)
        with self._lock, torch.inference_mode():
            # Check the whole request before splitting a mixed run into singletons.
            for unit, token in enumerate(tokens, 1):
                is_formula = isinstance(token, Formula)
                if not is_formula and token in self._vocab:
                    continue
                try:
                    if not is_formula and token not in self._symbols.strokes:
                        raise BimoError("不在按字字表内，请提供部件。", code="unsupported_character")
                    self.assets.require("structure")
                except BimoError as exc:
                    raise exc.at(unit, token.raw if is_formula else token) from exc
            if continuous or prefix:
                from .model.page import draw_page
                plans, future, rows = self._page_plans(tokens, code)
                return draw_page(self._net, plans, future, rows, prefix, partial, name), point
            # Keep batch boundaries identical to the frozen single-glyph runtime.
            # Greedy decoding can amplify very small changes in floating point.
            if not any(isinstance(t, Formula) for t in tokens):
                return self._batch(tokens, code, name), point
            rows = []
            for unit, token in enumerate(tokens, 1):
                try:
                    rows.extend(self._batch([token], code, name))
                except BimoError as exc:
                    raw = token.raw if isinstance(token, Formula) else token
                    raise exc.at(unit, raw) from exc
            return rows, point

    def _page_plans(self, tokens, code):
        import torch
        from .model.page import lookahead

        if all(isinstance(t, str) and t in self._vocab for t in tokens):
            labels = torch.tensor([[self._vocab[t] for t in tokens]])
            plans, future = self._net.plan(labels, code[None])
            rows = [dict(char=c, via="native") for c in tokens]
        else:
            # Explicit formulas are anonymous even if their label is native.
            if any(isinstance(t, Formula) for t in tokens):
                blocks, rows = [], []
                for unit, token in enumerate(tokens, 1):
                    try:
                        part, info = self._plans([token], code)
                    except BimoError as exc:
                        raw = token.raw if isinstance(token, Formula) else token
                        raise exc.at(unit, raw) from exc
                    blocks.append(part)
                    rows.extend(info)
                plans = torch.cat(blocks)
            else:
                plans, rows = self._plans(tokens, code)
            future = lookahead(self._net, code, rows, self._vocab)
        if not torch.isfinite(plans).all() or not torch.isfinite(future).all():
            raise BimoError("行文规划数值异常，请减小风格向量的改动", code="numeric_error")
        return plans, future, rows

    def _plans(self, tokens, code):
        import torch
        if isinstance(tokens[0], Formula):
            try:
                plan, rows = self._structure.compose(self._net, code, tokens[0])
            except BimoError:
                raise
            except ValueError as exc:
                raise BimoError(str(exc), code="composition_failed") from exc
        else:
            plan = torch.empty(len(tokens), 12, 320)
            rows = [dict(char=c, via="native") for c in tokens]
            native = [i for i, c in enumerate(tokens) if c in self._vocab]
            other = [i for i, c in enumerate(tokens) if c not in self._vocab]
            if native:
                ids = torch.tensor([self._vocab[tokens[i]] for i in native])
                plan[native] = self._net.plan(ids[:, None], code.expand(len(native), -1))[0]
            if other:
                chars = "".join(tokens[i] for i in other)
                try:
                    plan[other], info = self._structure.named(self._net, code, chars)
                except BimoError:
                    raise
                except ValueError as exc:
                    raise BimoError(str(exc), code="planning_failed") from exc
                for i, row in zip(other, info):
                    rows[i] = row
        if not torch.isfinite(plan).all():
            raise BimoError("规划数值异常，请减小风格向量的改动", code="numeric_error")
        return plan, rows

    def _batch(self, tokens, code, name):
        from .model.decoder import draw
        plan, rows = self._plans(tokens, code)
        try:
            samples = [s for batch in plan.split(240) for s in draw(self._net, batch, code=code)]
        except ValueError as exc:
            raise BimoError(str(exc), code="numeric_error") from exc
        return [dict(r, ink=v["ink"].tolist(), cap=v["cap"], style=name)
                for r, v in zip(rows, samples, strict=True)]
