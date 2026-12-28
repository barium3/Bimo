# Bimo

[中文说明](README.zh-CN.md) · [Model card](MODEL_CARD.md) · [Python API](docs/API.md) · [Bimo.js](https://github.com/barium3/Bimo/tree/main/js) · [Research](docs/TRAINING.md) · [Release checklist](docs/RELEASE.md)

Bimo generates Chinese handwriting as ordered pen movements. It writes native characters, composes parts such as `⿰氵木` experimentally, and lets you explore a 128-dimensional style space. Output can be replayed, inspected and exported. Glyphs are independent by default. The SDK includes offline typesetting and reusable records alongside experimental continuous writing and partial handwriting completion.

**Local client 0.1.0 targets the frozen Bimo model.** This repository contains code, tests and a synthetic example. Check [licensing status](LICENSE.md) and [third-party sources](THIRD_PARTY.md) before any distribution. The weights are private. Explicit local paths always take priority. Without a path or BIMO_HOME, model loading can download the pinned revision on a cache miss.

**Private build 0.1.0** · Python 3.11+ and Bimo.js for modern browsers. Install in a new environment from this checkout. [The PyPI project named bimo](https://pypi.org/project/bimo/) is an unrelated terminal UI library. Avoid installing by name.

## Run the p5.js demos

After the private download below, use Node.js 20+ from the repository root. The browser performs inference locally. The server shares the seven pinned files on loopback only. Keep Hub credentials out of the page.

```sh
node js/bin/bimo-serve.mjs --assets "$(python -m bimo --offline download)" --port 53553
```

Open the [studio](http://127.0.0.1:53553/) or [minimal sketch](http://127.0.0.1:53553/minimal/). See the [browser guide](https://github.com/barium3/Bimo/blob/main/js/README.md) for the typed API, offline cache, index preparation and mobile limits. The Python source distribution and browser package are built separately.

## Try it without weights

From this checkout with Python 3.11 or later, in a virtual environment with the build backend installed, run

```sh
python -m pip install --no-index --no-build-isolation .
python -m bimo example --svg example.svg --replay
python -m unittest discover -s tests -v
```

Open the SVG locally. The demonstration uses a few geometric strokes created in code. It exercises rendering without representing a model prediction. Structure parsing, vector validation and SVG output need only the Python standard library.

## Private model and offline inference

The private [Barium3/Bimo](https://huggingface.co/Barium3/Bimo) repository requires access for the first download. Install the client from this checkout. Authentication uses the official Hugging Face CLI.

```sh
python -m pip install '.[inference]'
hf auth login
python -m bimo download
python -m bimo --offline verify
python -m bimo --offline write '山水' --svg ink.svg
```

`Bimo.load()` uses a supplied directory, BIMO_HOME or the cached Bimo snapshot in that order. It can populate the cache automatically. To bypass BIMO_HOME and require a cached snapshot, use `Bimo.from_pretrained("Barium3/Bimo", local_files_only=True)`. Set `HF_HUB_OFFLINE=1` to disable Hub downloads. Inference always runs locally. Never commit tokens or model files.

## Generate trajectories

Inference requires PyTorch, NumPy and safetensors. See [the tested environment](docs/RELEASE.md). With dependencies available in a local wheel directory and separately cleared assets installed outside the repository, run

```sh
python -m pip install --no-index --find-links /path/to/wheels --no-build-isolation '.[inference]'
export BIMO_HOME=/path/to/local/assets
python -m bimo verify
python -m bimo write '清风徐来' --svg ink.svg --json ink.json
python -m bimo demo
```

The preview binds to the loopback interface. It uses local assets and limits each request to 16 glyphs. Stop it with Ctrl+C. To specify assets per command, use `python -m bimo --assets /path/to/assets write 山`.

```python
from bimo import Bimo

pen = Bimo.load(threads=1)
result = pen.write("山水")
print(result[0]["char"], len(result.strokes[0]))
for glyph in result:
    print(glyph["via"], glyph["cap"])
result.to_svg("ink.svg")
result.replay("replay.svg")
result.to_json("record.json")

v = pen.explore(seed=17, amount=0.35)
variant = pen.write("山水", style=pen.style.interpolate("default", v))
glyph = pen.compose("⿰氵木")          # optional structure and symbols packs
mixed = pen.write("山[⿰氵木]水")
```

The returned `Result` is a list of glyphs. Use `json.dumps(result)` for the original array or `result.to_json()` for a full record that **includes input text and the style vector**. The only named style is `default`. An explicit 128-number array can replace the style pack. A per-call override leaves the next call unchanged.

## Offline page layout

```python
from bimo import Result

source = pen.write("清风徐来", continuous=True).append("水波不兴")
page = source.layout(bounds=(0, 0, 390, 640), font_size=120, padding=28,
                     direction="vertical", letter_spacing=20, line_spacing=40, align="center")
page.to_svg("vertical.svg")
page.save("record.json")
Result.load("record.json").layout(bounds=(0, 0, 640, 340), font_size=124).replay("wide.svg")
```

Bounds use x, y, width and height. Read `page.frame` for the canvas and `page.bounds` for the actual path extent. A layout wraps by cell and shrinks to fit unless `overflow="error"`. Set `direction` to `horizontal`, `vertical` (rightmost column first) or `vertical-lr`. For whole-page scaling that preserves the model’s placement use `source.fit(900, 320, padding=32)`. Reflow and SVG export work from a saved record without inference dependencies. See [the example](examples/typeset.py).

## Experimental page writing and continuation

```python
page = pen.write("山沐[⿰氵木]水", continuous=True, style=v)
page.replay("page.svg")
ink = page[0]["ink"]
continued = pen.write("山", prefix=ink[:len(ink)//2])
extended = pen.write("山沐清风", continuous=True, prefix=page[:2], partial=False, style=v)
```

Supply the entire target text. A prefix accepts one point array or ordered glyph records with `ink` and a zero-based `row` in shared coordinates. Points are [x, y, pen_start], with 1 at each stroke start. A raw prefix treats the last glyph as unfinished unless `partial=False`. A Result inherits style and mode and keeps complete glyphs fixed. Use `page.cut(0.5, unit=2)` for a partial second glyph. Output includes the supplied points in full, including in trajectory-only exports. Check `given` and `cap` on each glyph. Start with short runs. Long outputs can drift or truncate. See the [working example](examples/continue_writing.py).

## Components

| Local pack | Used for |
|---|---|
| `base` | CPU backbone, architecture settings and ordered vocabulary |
| `style` | Sole default vector. Optional with an explicit vector |
| `symbols` | Component expressions and stroke codes |
| `structure` | Shared planner for structure requests and missing characters, loaded on demand |
| `extended` | Optional lookups for additional shorthand and nested components |

The native vocabulary includes 3,876 Han characters. Coverage of a symbolic table does not guarantee readable handwriting. See the [model card](MODEL_CARD.md) for the measured limits. [Local examples](examples/write.py) and [verification instructions](docs/RELEASE.md) are included.
