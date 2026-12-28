# Bimo Python API · 0.1.0

[简体中文](API.zh-CN.md) · [Setup](../README.md) · [Model card](../MODEL_CARD.md)

## Start with a result

```python
from bimo import Bimo, Layout, Result

pen = Bimo.load(threads=1)
result = pen.write("山水")
print(result[0]["char"], result[-1]["via"])
for glyph in result:
    print(glyph["char"], len(glyph["ink"]), glyph["cap"])
result.to_svg("ink.svg")
result.replay("ink-replay.svg")
result.save("ink.json")
```

`pen.write(text, *, style=None, continuous=None, prefix=None, partial=None, map_punctuation=None, max_glyphs=None, layout=None, **placement)` returns a list-like Result. New requests default to independent glyphs, literal punctuation and the current style. A full prefix record can supply omitted options. Nonempty slices starting from the first glyph with unit step retain the style and result methods. Other slices return ordinary lists.

| Field or method | Meaning |
|---|---|
| `glyphs` | Shallow list copy. Glyph dictionaries are shared |
| `strokes[i][j]` | Raw x,y pairs for stroke j in glyph i, including single-point strokes |
| `style`, `metadata` | Actual 128-number vector, software and model details, original request and options |
| `to_dict()`, `to_json(path=None)` | Full record including raw ink, input, vector, status and optional layout |
| `to_svg(path=None)`, `replay(path=None)` | Static or animated SVG, optionally saved to disk |
| `json.dumps(result, ensure_ascii=False)` | Glyph array, including any supplied prefix ink |

Coordinates increase right and down. Each raw `ink` point is [x, y, pen_start], where 1 begins a stroke and 0 continues one. Independent glyphs start locally. Continuous text uses shared page coordinates. Playback speed is illustrative. Avoid sharing handwriting, text and style records without permission.

## Download and cache

```python
from bimo.hub import download

snapshot = download(cache_dir="./model-cache")
print(snapshot.root)
pen = Bimo.from_pretrained("Barium3/Bimo", revision="v0.1.0",
                           cache_dir="./model-cache", local_files_only=True, threads=1)
```

Install `bimo-ink[inference]` from PyPI for inference or `bimo-ink[hub]` for download only. The first download reads the pinned model files from [Hugging Face](https://huggingface.co/Barium3/Bimo). `Bimo.load(assets=None, *, style="default", threads=None, cache_dir=None, local_files_only=False, token=None)` resolves an explicit directory first, then BIMO_HOME, then the Hub cache. An incomplete local directory fails without network fallback. Setting threads affects PyTorch process-wide.

`Bimo.from_pretrained` always uses the Hub path. The SDK alias `v0.1.0` resolves locally to commit `542d77e85394d3f308589e56c58b58c09b2003be` for the official repository. This does not depend on a remote tag. Mirrors specified via BIMO_REPO_ID must provide the same descriptor and packs. Supply a full immutable mirror commit if the alias is unavailable there. The client checks 14 files, including the descriptor and five manifests, with SHA-256 and pack dependency checks. Local packs without a descriptor use local manifest checks.

Use `--offline`, `BIMO_OFFLINE=1`, `HF_HUB_OFFLINE=1` or `local_files_only=True` to disable downloads. Once the cache is complete, the client reuses it without checking for updates. `bimo download` fills missing entries and `bimo download --force` refreshes a damaged cache. `--cache-dir` selects the Hub cache parent. BIMO_HOME points to the actual snapshot. Resolve symlinks when copying caches.

## Inputs and composition

| Example | Route |
|---|---|
| `pen.write("山水")` | Vocabulary rows, `native` |
| `pen.write("沐")` | Missing label with symbolic support, `structure` |
| `pen.write("沐⿰")` | Look up a split and require the requested arrangement, `compose` |
| `pen.write("⿰氵木")` | Explicit parts. Simple alternatives include 氵⿰木 and 氵木⿰ |
| `pen.write("山[⿰氵木]水")` | Three units, one bracketed formula |
| `pen.compose("⿱艹⿰氵木")` | Nested prefix notation, returns one dictionary |
| `pen.write("你好，世界！", map_punctuation=True)` | Try half-width mappings for ，！？：； and retain the original |

`via` identifies the route. The input label and any symbolic support fields describe the request. Inspect `cap` for the 550-point limit. A lookup or normal stop cannot establish readability. Formulas allow 96 symbols and eight nesting levels. Set a positive `max_glyphs` for a per-call limit. A failed unit fails the call.

## Style space

```python
a = pen.get_style()
b = pen.explore(seed=17, amount=0.35)
mid = pen.style.interpolate(a, b, t=0.5)
v = pen.style.mix([a, b, mid], weights=[2, 1, 1])
print(pen.style.distance(a, v))
pen.style.save(v, "point.json")
variant = pen.write("清风", style=pen.style.load("point.json"))
```

The sole preset is `default`. Vectors are 128 finite float32 values. Exploration moves a signed distance in a seeded unit direction using NumPy. Seeds span 0 through 4294967295. Save the actual vector across runtimes. Interpolate with t in [0,1]. Use nonnegative weights with a positive sum. Distance is Euclidean. Only `pen.set_style(v)` changes future calls. Reset with `pen.set_style()`. A new style can trigger a component index build. `StyleSpace`, `vector`, `formula` and `units` are also available without weights.

## Continuous writing and partial completion

```python
start = pen.write("清风", continuous=True, style=v)
full = start.append("徐来")
part = full.cut(0.5, unit=2)
again = pen.write("清风徐来", prefix=part)
full.save("page.json")
longer = Result.load("page.json", pen=pen).append("水波不兴")
print(longer.completed, longer.truncated, longer.warnings)
```

Use the entire target with `write` and only the suffix with `append`. A prefix can be raw points, a glyph dictionary, an ordered list or a saved record. Each glyph starts with a stroke start and contains 1–550 points. Raw multi-glyph prefixes require continuous mode. Keep the shared coordinates and match any supplied labels. Row numbers start at zero and stay constant or advance by one. Match external input to the scale of the model, which used study coordinates divided by 128.

Raw input defaults to an unfinished last glyph. Use `partial=False` to preserve a complete last glyph. Complete records keep finished glyphs. `cut(fraction, unit=None)` retains at least one point of a one-based unit, defaulting to the last, with 0 < fraction ≤ 1. `given` counts retained points. `prefix` returns the original prefix. Warnings cover unfinished glyphs, point limits and missing new motion. Continuous writing uses previous state and native lookahead. Explicit or missing next characters have zero text lookahead. Appending can differ from one-pass output.

## Page layout

```python
page = full.layout(bounds=(0, 0, 390, 640), font_size=120, padding=28,
                   direction="vertical", letter_spacing=20, line_spacing=40,
                   align="center")
page.to_svg("vertical.svg")
wide = Result.load("page.json").fit(800, 320, padding=32)
wide.replay("wide.svg")
```

Layout is independent of decoding. Use `Layout()` with `pen.write(..., layout=...)` or reflow existing records without weights. A space consumes one cell, a tab four and a newline starts a line or column. Whitespace requires layout. The raw trajectory remains available for continuation.

| Option | Default and behavior |
|---|---|
| `bounds` | Optional x, y, width, height. Omit for content size |
| `font_size`, `letter_spacing`, `line_spacing` | Square cell 64, gaps 0 and 0 |
| `direction` | horizontal, vertical for columns from right to left, vertical-lr for the reverse |
| `wrap`, `padding`, `align` | True, 0, start. Also center or end |
| `overflow` | shrink proportionally with a warning or error for strict bounds |

`frame` describes the canvas and `bounds` the path extent excluding stroke width. Read `placed` for display coordinates with zero-based line and cell. Preserve raw ink for continuation. `fit` keeps composition intact. Chain `move`, `scale` and clockwise `rotate` on copies. Reapplying layout starts from raw ink.

## CLI and errors

```sh
bimo --offline verify
bimo write '山[⿰氵木]水' --continuous --record full.json --svg ink.svg --replay
bimo layout full.json --bounds 0 0 390 640 --direction vertical --placed placed.json
bimo --json-errors write '山🙂'
```

`--record` saves a reusable record, `--json` raw glyphs and `--placed` display points. `--prefix` reads UTF-8 JSON. `--complete-prefix` keeps the final supplied glyph. Use `bimo --help` for style commands. Runtime errors with `--json-errors` write to stderr and exit with 2. In Python catch `BimoError` (including StyleError and ResourceError). Inspect `as_dict()`, `code`, one-based `unit` and `token`. Handle unsupported input, invalid layout or prefix, missing resources, cache corruption and Hub access separately.

## Local HTTP API

Call `bimo.web.serve(pen, port=8765)` after importing `bimo.web`. The API accepts JSON on the loopback interface and checks the host and origin. GET /style returns the current vector and structure availability. POST /style accepts explore, interpolate, mix and distance operations with a 32 KiB limit. POST /write accepts text, style, map_punctuation, continuous, prefix, partial and layout. POST /layout accepts record and optional layout. Both use JSON up to 2 MiB and 16 units. Invalid inputs return HTTP 400 with structured error information.
