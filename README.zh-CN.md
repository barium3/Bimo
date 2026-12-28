<h1 align="center">Bimo</h1>

<p align="center">一个生成中文手写轨迹的模型</p>

<p align="center">
  <img src="docs/media/bimo.gif" width="336" alt="Bimo 与「笔墨」交替写成，笔迹被拉出画面">
</p>

<p align="center">
  <a href="README.md">English</a> ·
  <a href="#部署">部署</a> ·
  <a href="docs/API.zh-CN.md">Python</a> ·
  <a href="js/README.zh-CN.md">Bimo.js</a> ·
  <a href="https://huggingface.co/Barium3/Bimo">模型权重</a>
</p>

输入一段中文，Bimo 会按书写顺序生成一串坐标，并标出每一笔从哪里开始。你可以沿着轨迹回放书写过程，在任意一点停下，再把已经写好的部分交给模型续写。

Python 和 Bimo.js 共用同一套模型，都在本地推理。笔迹可以导出为 SVG，也可以保存为 JSON，留给自己的绘图程序或交互作品使用。

## 模型原理

Bimo 写一个字，先规划整字，再决定笔尖下一步往哪里走。书写规划由 12 个向量共同表示。解码器在每一步读取这份规划和已经走过的轨迹，预测下一点的位置、是否另起一笔，以及何时收笔。

**汉字结构。** 基础模型原生支持 3,876 个汉字。遇到字表之外的字，结构规划器会参考部件及其位置关系，尝试生成整字的书写规划。例如「沐」可以按字名查找拆分，也可以写成 `⿰氵木`，直接指定左边是氵、右边是木。两条路径都由同一个解码器落笔。

<p align="center">
  <img src="docs/media/characters.gif" width="448" alt="汉字书写规划的 t-SNE 投影。粉点代表原生字，白点代表组合字。">
</p>

**书写风格。** 一个 128 维向量同时影响整字的规划和笔尖的运动。Bimo 只提供一个默认风格。你可以从这个位置出发，探索附近的写法，或在两个向量之间插值。保存一个向量，就能把同一种风格用在另一段文字上。

<p align="center">
  <img src="docs/media/style.gif" width="320" alt="不同风格下的「永」字，笔画长短和转折随之变化。">
</p>

## 案例

两个案例都用 Bimo.js 生成笔迹，用 [p5.js](https://p5js.org/) 绘制。

### 半字续写

[在线演示](https://editor.p5js.org/barium1022/full/CO3nbthYz) · [p5.js 示例代码](https://editor.p5js.org/barium1022/sketches/CO3nbthYz)

用四种不同的写法起笔，看看 Bimo 如何续完同一个「好」字。白色是模拟输入，粉色是模型续写的笔迹。

<p align="center">
  <img src="docs/media/completion.gif" width="320" alt="用四种不同的起笔续写「好」，包括分笔和连笔。">
</p>

### 连续书写

[在线演示](https://editor.p5js.org/barium1022/full/ItHQX9_sW) · [p5.js 示例代码](https://editor.p5js.org/barium1022/sketches/ItHQX9_sW)

拖动白框右边缘调整行宽。松手后，文字自动换行，Bimo 从同一个位置起笔，逐行重写整段文字。

<p align="center">
  <img src="docs/media/continuous.gif" width="320" alt="左边框和起笔点固定，右边框收窄后，同一句话从两行改写成五行。">
</p>

## 部署

Python 和 JavaScript 共用同一套 [Hugging Face 模型文件](https://huggingface.co/Barium3/Bimo)。选择一种部署方式即可。以下命令适用于 macOS 和 Linux。

### Python 本地部署

使用 Python 3.11 或更高版本创建虚拟环境，从 [PyPI](https://pypi.org/project/bimo-ink/) 安装 `bimo-ink`。下载命令会把与当前客户端匹配的模型存入本机缓存，并输出目录路径。

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install 'bimo-ink[inference]'
python -m bimo download
python -m bimo --offline verify
```

最后一条命令会在断网模式下检查文件是否完整、版本是否匹配。验证通过后即可离线推理。已有模型目录也可以通过 `BIMO_HOME` 指定。详见[下载和缓存](docs/API.zh-CN.md#下载和缓存)。

### JavaScript 浏览器部署

使用 Node.js 20 或更高版本，在项目目录从 [npm](https://www.npmjs.com/package/@barium3/bimo) 安装 Bimo.js。浏览器通过 Web Worker 和 WebAssembly 执行推理，无需 Python 服务。

```sh
npm install @barium3/bimo
./node_modules/.bin/bimo-copy public/bimo
```

<details>
<summary>用 Hugging Face CLI 将七个模型文件下载到 <code>public/assets/</code></summary>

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

将 `public/` 作为静态站点根目录，通过 HTTPS 或 localhost 提供服务。网页从同一来源的 `/bimo/` 加载 SDK，从 `/assets/` 读取模型。

首次加载时，SDK 会校验资源并尝试写入浏览器缓存。打开[浏览器示例](js/README.zh-CN.md#在自己的页面中调用)，确认能生成 SVG，即可验证整条推理流程。

<details>
<summary>从源码安装（可选）</summary>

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

## 能力边界与资源

结构组字、半字续写和连续书写仍在实验中。能拆出部件的字仍可能写错或漏笔，长段落也可能提前中断。生成轨迹包含坐标和起笔标记，回放速度由应用决定。

[Python 接口](docs/API.zh-CN.md) · [Bimo.js](js/README.zh-CN.md) · [模型卡与评估](MODEL_CARD.zh-CN.md) · [训练说明](docs/TRAINING.zh-CN.md) · [来源与致谢](THIRD_PARTY.zh-CN.md)

Bimo 自研代码和配套文档采用 [MIT 许可证](LICENSE)。模型权重与相关资源单独托管在 [Hugging Face](https://huggingface.co/Barium3/Bimo)。
