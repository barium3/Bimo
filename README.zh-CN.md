# Bimo

[English](README.md) · [Python 接口](docs/API.zh-CN.md) · [Bimo.js](https://github.com/barium3/Bimo/blob/main/js/README.zh-CN.md) · [模型权重](https://huggingface.co/Barium3/Bimo) · [模型卡](MODEL_CARD.zh-CN.md) · [MIT](LICENSE)

Bimo 将中文文字转换为可以绘制、回放和导出的书写轨迹。用 `pen.write("山水")` 写词语，用 `pen.write("沐⿰")` 按字名查找左右拆分，也可以用 `pen.compose("⿰氵木")` 直接指定部件。Python 与浏览器客户端共用冻结模型和 128 维风格空间。

**0.1.0 · 私有预览。** 模型原生支持 3,876 个汉字。结构组字、连续书写和半字续写仍属实验功能。评估书写效果前，请先看[实测结果与局限](MODEL_CARD.zh-CN.md)。

## 从源码安装

建议新建 Python 3.12 虚拟环境，最低版本为 3.11。请从当前仓库根目录执行以下命令。[PyPI 上的同名项目](https://pypi.org/project/bimo/)是另一个终端界面库。

推理资源托管在 [Barium3/Bimo](https://huggingface.co/Barium3/Bimo)。首次下载需有仓库访问权限。以下命令从本地源码安装，使用 Hugging Face 官方客户端登录。

```sh
python -m pip install '.[inference]'
hf auth login
python -m bimo download
python -m bimo --offline verify
python -m bimo --offline write '山水' --svg ink.svg
```

```python
from bimo import Bimo

pen = Bimo.load(threads=1)
pen.write("清风徐来", continuous=True).replay("清风.svg")
offline = Bimo.from_pretrained("Barium3/Bimo", local_files_only=True, threads=1)
offline.write("山水").to_svg("山水.svg")
```

没有指定本地目录时，`Bimo.load()` 优先查缓存，在缺少文件时自动下载，预下载步骤可以省略。推理完全在本机完成。SDK 固定模型提交，检查版本、资源依赖与文件摘要。输入文字和生成结果不会发送给 Hugging Face。设置 `HF_HUB_OFFLINE=1` 或 `BIMO_OFFLINE=1` 禁止下载。详见[下载和缓存](docs/API.zh-CN.md#下载和缓存)。

## 浏览器与 p5.js

完成上一步的缓存后，在仓库根目录使用 Node.js 20 或更新版本启动。已有资源目录时，可以直接把它的路径传给 `--assets`。

```sh
node js/bin/bimo-serve.mjs --assets "$(python -m bimo --offline download)" --port 53553
```

打开[书写实验室](http://127.0.0.1:53553/)或[极简示例](http://127.0.0.1:53553/minimal/)。本机服务只提供同源静态文件，推理在浏览器内完成。请勿将 Hub 令牌放进网页。参阅[浏览器指南](https://github.com/barium3/Bimo/blob/main/js/README.zh-CN.md)了解类型、缓存、索引和移动端。JS 和 Python 分别打包。

## 无权重体验

如只体验回放和导出，请在已安装 setuptools 77 或更高版本及 wheel 的虚拟环境中运行。

```sh
python -m pip install --no-index --no-build-isolation .
python -m bimo example --svg example.svg --replay
python -m unittest discover -s tests -v
```

浏览器打开 example.svg 可以看到用几何线段手工编写的“山”。这是回放格式示例，不代表模型效果。解析部件、检查向量和渲染轨迹都能脱离模型运行。

## 加载本地模型

推理需要 NumPy、PyTorch 和 safetensors。已安装依赖时可直接使用上面的包。下方离线安装命令需要本地 wheel 目录同时包含 huggingface_hub 及其依赖。使用显式本地路径时也可以单独安装三个推理依赖和基础包，无需 Hub 客户端。将下方示例的目录替换为本地路径。

```sh
python -m pip install --no-index --find-links /path/to/wheels --no-build-isolation '.[inference]'
export BIMO_HOME=/path/to/assets
python -m bimo verify
python -m bimo write '清风徐来' --svg ink.svg --json ink.json
python -m bimo demo
```

预览仅监听本机地址，按 Ctrl+C 退出。也可以用 `python -m bimo --assets /path/to/assets write 山` 单独指定资源目录。

| 用法 | 所需本地资源 |
|---|---|
| 自带 128 维向量写原生字 | base |
| 使用默认风格写原生字 | base、style |
| 按字名写缺字、用部件组字 | 上述任一组合加 structure、symbols |
| 扩展字名快捷式和部分递归拆分 | 再加 extended |

## 书写和导出

```python
from bimo import Bimo

pen = Bimo.load(threads=1)
result = pen.write("山水")
print(result[0]["char"], len(result.strokes[0]))
for glyph in result:
    print(glyph["via"], glyph["cap"])
result.to_svg("山水.svg")
result.replay("回放.svg")
result.to_json("完整记录.json")

v = pen.explore(seed=17, amount=0.35)
variant = pen.write("山水", style=pen.style.interpolate("default", v))
glyph = pen.compose("⿰氵木")
mixed = pen.write("山[⿰氵木]水")
```

`沐⿰` 会核对字名对应的左右拆分。`⿰氵木`、`氵⿰木` 和 `氵木⿰` 直接按部件请求。新向量首次用于结构组字需在内存重建索引，可能等待数秒。默认风格名为 `default`。单次调用传入的向量只影响当次结果。

## 整幅排版

```python
from bimo import Result

source = pen.write("清风徐来", continuous=True).append("水波不兴")
poster = source.layout(bounds=(0, 0, 390, 640), font_size=120, padding=28,
                       letter_spacing=20, line_spacing=40, direction="vertical", align="center")
poster.to_svg("竖排.svg")
poster.save("记录.json")
wide = Result.load("记录.json").layout(bounds=(0, 0, 640, 340), font_size=124, align="center")
wide.replay("横排.svg")
```

排版独立于推理。已有完整记录可在没有权重的环境中重排。`bounds` 按左上角 x、y、宽、高传入，`frame` 返回画布，`placed` 给出排版坐标。字格会自动换行或换列，空间不足时等比缩小并提示。用 `overflow="error"` 要求严格尺寸。想保留模型自然落位，可以直接使用 `source.fit(900, 320, padding=32)`。详见[参数表](docs/API.zh-CN.md#整幅排版)与[排版示例](examples/typeset.py)。

## 连续书写和半字续写

```python
page = pen.write("清风徐来", continuous=True)
page.replay("清风徐来.svg")
ink = page[0]["ink"]
continued = pen.write("清", prefix=ink[:len(ink)//2])
mixed = pen.write("山沐[⿰氵木]水", continuous=True, style=v)
```

原始点数组的末字默认尚未写完。完整 Result 默认保留已写完的字。`page.cut(0.5, unit=2)` 会留下第一字和第二字的前半段笔迹，传回 prefix 就能接写。使用 `partial=False` 保留完整前缀字，从下一个字继续。连续书写使用共享页面坐标，跨字保留上下文，每字重新起笔。新输入应含完整目标文字，笔迹应带起笔标记。请先用短句试写，长文可能发生字距漂移和截断。详见[连续书写与续写](docs/API.zh-CN.md#连续书写和半字续写)和[可运行示例](examples/continue_writing.py)。

返回的 `Result` 兼容列表。`json.dumps(result)` 保留原来的轨迹数组，`result.to_json()` 导出完整记录，**包含原始输入和实际风格向量**。轨迹和完整记录都会保留你输入的笔迹前缀。在分享文件前请核对内容。

模型收录 3,876 个原生汉字。能查到拆分不保证写对。请结合[抽样结果与限制](MODEL_CARD.zh-CN.md)使用。

## 文档与许可

更多实现细节见[训练参考](docs/TRAINING.zh-CN.md)与[验收记录](docs/RELEASE.zh-CN.md)。Bimo 自研软件和配套文档采用 [MIT 许可证](LICENSE)，另有[中文译文](docs/MIT.zh-CN.md)。随附的第三方文件保留各自的[许可和声明](THIRD_PARTY.zh-CN.md)。模型权重、默认风格和符号表单独托管在 [Hugging Face](https://huggingface.co/Barium3/Bimo)。
