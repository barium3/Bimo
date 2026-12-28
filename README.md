<h1 align="center">Bimo</h1>

<p align="center">A generative model for Chinese handwriting</p>

<p align="center">
  <img src="docs/media/bimo.gif" width="336" alt="Bimo and 笔墨 take turns being written and pulled off the page">
</p>

<p align="center">
  <a href="README.zh-CN.md">简体中文</a> ·
  <a href="#deployment">Deployment</a> ·
  <a href="docs/API.md">Python</a> ·
  <a href="js/README.md">Bimo.js</a> ·
  <a href="https://huggingface.co/Barium3/Bimo">Model weights</a>
</p>

Give Bimo a line of Chinese text and it returns a sequence of pen coordinates, marking the start of each stroke. You can replay the writing in order, pause at any point, and give the path so far back to the model to continue.

Python and Bimo.js run the same model locally. Export the handwriting as SVG or save the points as JSON for a drawing tool or an interactive sketch.

## How it works

Bimo plans the whole character before moving the pen. Twelve vectors together represent the plan. At each step, the decoder uses the plan and the path so far to predict where the pen goes next, when to start a new stroke, and when to stop.

**Character structure.** The base model knows 3,876 Han characters. For characters outside its vocabulary, a structure planner uses components and their relative positions to propose a plan. For example, Bimo can look up the structure of 沐 or take `⿰氵木` as an instruction to place 氵 to the left of 木. The same decoder writes the result either way.

<p align="center">
  <img src="docs/media/characters.gif" width="448" alt="A t-SNE projection of handwriting plans for native and composed characters.">
</p>

**Style.** A 128-dimensional vector influences both the character plan and the motion of the pen. Bimo provides one default style. You can explore nearby variations, interpolate between two vectors, or save a vector to reuse the same style with different text.

<p align="center">
  <img src="docs/media/style.gif" width="320" alt="The strokes of 永 change length, slant and curvature across different styles.">
</p>

## Examples

Both sketches use Bimo.js to generate pen paths and [p5.js](https://p5js.org/) to draw them.

### Handwriting completion

[Live demo](https://editor.p5js.org/barium1022/full/CO3nbthYz) · [p5.js code](https://editor.p5js.org/barium1022/sketches/CO3nbthYz)

See how Bimo completes 好 from four different starting paths. White strokes simulate user input. Bimo picks up where the pen stopped and finishes the character in pink.

<p align="center">
  <img src="docs/media/completion.gif" width="320" alt="Four ways to begin 好, with separate and connected strokes.">
</p>

### Continuous writing

[Live demo](https://editor.p5js.org/barium1022/full/ItHQX9_sW) · [p5.js code](https://editor.p5js.org/barium1022/sketches/ItHQX9_sW)

Drag the right edge of the frame to adjust the line width. On release, the text reflows and Bimo rewrites the passage line by line, starting at the same point.

<p align="center">
  <img src="docs/media/continuous.gif" width="320" alt="The first pen position stays fixed as a sentence is rewritten from two lines to five.">
</p>

## Deployment

Choose Python or JavaScript. Both use the same [model files on Hugging Face](https://huggingface.co/Barium3/Bimo). The commands below are for macOS and Linux.

### Python on your machine

Use Python 3.11+ to create a virtual environment and install `bimo-ink` from [PyPI](https://pypi.org/project/bimo-ink/). The download command caches the model revision pinned by the client and prints the local directory.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install 'bimo-ink[inference]'
python -m bimo download
python -m bimo --offline verify
```

The last command verifies the cached files and their versions offline. You can then run inference without a network connection. Set `BIMO_HOME` to use an existing model directory. See [download and cache](docs/API.md#download-and-cache).

### JavaScript in the browser

Use Node.js 20+ to install Bimo.js from [npm](https://www.npmjs.com/package/@barium3/bimo) in your project directory. Inference runs in the browser with Web Workers and WebAssembly. No Python server is required.

```sh
npm install @barium3/bimo
./node_modules/.bin/bimo-copy public/bimo
```

<details>
<summary>Download the seven model files to <code>public/assets/</code> with the Hugging Face CLI</summary>

```sh
rev=542d77e85394d3f308589e56c58b58c09b2003be
for file in base/base.safetensors base/vocabulary.json style/default.json \
            structure/planner.safetensors symbols/ids.json symbols/strokes.json extended/ids.json
do
  src=$(hf download Barium3/Bimo "$file" --revision "$rev" --quiet) || break
  mkdir -p "public/assets/$(dirname "$file")"
  cp "$src" "public/assets/$file"
done
```

</details>

Serve `public/` as the site root over HTTPS or on localhost. The page loads the SDK from `/bimo/` and model files from `/assets/` on the same origin.

On first load, the SDK verifies the files and tries to cache them in the browser. Run the [browser example](js/README.md#use-the-sdk) and check that it produces an SVG.

<details>
<summary>Install from source (optional)</summary>

```sh
git clone https://github.com/barium3/Bimo.git
cd Bimo
```

Python

```sh
python -m pip install '.[inference]'
```

JavaScript

```sh
node js/bin/bimo-copy.mjs public/bimo
```

</details>

## Limitations and resources

Composition, completion and continuous writing are experimental. A character with a known decomposition can still have missing or incorrect strokes. Long passages may stop early. The model supplies coordinates and stroke starts. Your application sets the playback speed.

[Python API](docs/API.md) · [Bimo.js](js/README.md) · [Model card and evaluation](MODEL_CARD.md) · [Training notes](docs/TRAINING.md) · [Sources and credits](THIRD_PARTY.md)

Bimo’s original code and documentation use the [MIT License](LICENSE). [Hugging Face](https://huggingface.co/Barium3/Bimo) hosts the weights and model resources separately.
