# Bimo

Bimo generates Chinese handwriting as ordered pen movements. Write a line of text, compose a character from components, or give the model a partial path to continue. Each point records x, y and a stroke-start flag.

[GitHub](https://github.com/barium3/Bimo) · [Python API](https://github.com/barium3/Bimo/blob/main/docs/API.md) · [中文文档](https://github.com/barium3/Bimo/blob/main/README.zh-CN.md) · [Model files](https://huggingface.co/Barium3/Bimo)

## Install

Use Python 3.11 or later in a virtual environment. The distribution is `bimo-ink`. Import it as `bimo`.

```sh
python -m pip install 'bimo-ink[inference]'
```

## Write and replay

```python
from bimo import Bimo

pen = Bimo.load(threads=1)
result = pen.write("山水")
result.to_svg("ink.svg")
result.replay("replay.svg")

for glyph in result:
    print(glyph["char"], len(glyph["ink"]))
```

The first call downloads and verifies a pinned model snapshot from Hugging Face. Inference runs locally. To prepare the cache in advance, run the following commands.

```sh
python -m bimo download
python -m bimo --offline verify
```

Then use `Bimo.load(local_files_only=True)` for offline inference. The optional `hub` extra installs only the download dependencies. Install the `inference` extra to generate handwriting.

## 中文说明

使用 Python 3.11 或更高版本，安装 `bimo-ink[inference]` 后即可用 `from bimo import Bimo` 调用。首次加载时自动从 Hugging Face 下载并校验模型文件，之后可离线生成笔迹。上面的例子将“山水”保存为静态 SVG 和书写回放。

Bimo’s original software uses the MIT License. See the [model card](https://github.com/barium3/Bimo/blob/main/MODEL_CARD.md) and [data sources](https://github.com/barium3/Bimo/blob/main/THIRD_PARTY.md) for model limitations and resource information.
