# Bimo 接口 · 0.1.0

[English](API.md) · [快速开始](../README.zh-CN.md)

## 一次调用，一份结果

```python
from bimo import Bimo

pen = Bimo.load(threads=1)
result = pen.write("山水")
print(len(result), result[0]["char"], result[-1]["via"])
for glyph in result:
    print(glyph["char"], len(glyph["ink"]), glyph["cap"])

result.to_svg("山水.svg")
result.replay("山水回放.svg")
result.to_json("完整记录.json")
```

`Bimo.load(assets=None, *, style="default", threads=None, cache_dir=None, local_files_only=False, token=None)` 依次选择显式目录、BIMO_HOME、Hugging Face 缓存。指定本地目录后若文件缺失会报错，绝不自动切换到远端。指定 threads 会改变 PyTorch 进程的线程数。精确回归用单线程，并保持相同版本、硬件和输入批次。

`pen.write(text, *, style=None, continuous=None, prefix=None, partial=None, map_punctuation=None, max_glyphs=None, layout=None, **placement)` 返回 `bimo.Result`。新写默认逐字解码，关闭标点映射，使用当前风格。传入完整记录时，省略的选项可从记录继承。

结果继承 list，支持遍历、索引、比较和 JSON 数组序列化。非空连续前缀切片如 `result[:2]` 保留 Result 和风格，其他切片返回普通列表。下次写字不会覆盖已有结果。

| 读取或导出 | 含义 |
|---|---|
| `result[0]`、`result.glyphs` | 单个字典、所有字典组成的浅拷贝列表。字典与原结果共享 |
| `result.strokes[i][j]` | 第 i 个字的第 j 笔，依次为原始坐标系的 [x, y]。保留单点笔画 |
| `result.style` | 本次实际使用的 128 维向量副本，可直接传回 write |
| `result.metadata` | 软件版本、模型系列、基础包及规划器版本、PyTorch 版本、线程数、原始文字、标点选项和风格标记 |
| `result.to_dict()` | 完整记录，含 schema_version、glyphs、vector、metadata、状态和可选的排版信息 |
| `result.to_json(path=None)` | 完整记录的字符串。指定路径时另写 UTF-8 文件 |
| `result.to_svg(path=None)`、`result.replay(path=None)` | 返回静态或带动画的 SVG 字符串，可同时写文件。用浏览器打开回放 |
| `json.dumps(result, ensure_ascii=False)` | 只导出字典数组。适合原来的读取程序 |

**完整记录会保存输入文字和风格向量。** 如只需要轨迹，请使用数组格式。修改结果列表及其字典会改变后续导出的内容，元数据仍描述原始请求。录入数据后建议先保存原始记录。

每个字的 `ink` 由 [x, y, pen_start] 组成。x 向右，y 向下。1 表示移动到新笔画的起点，0 表示从前点连线。默认每个字从局部原点开始，SVG 分格等比居中。行文和续写共用页面坐标，SVG 保持相对落位。动画仅用于回放，没有真实计时与压力信息。

## 下载和缓存

```python
from bimo import Bimo
from bimo.hub import download

# 只下载和验收，不加载神经网络
snapshot = download(cache_dir="./model-cache")
print(snapshot.root)
pen = Bimo.load(cache_dir="./model-cache", local_files_only=True, threads=1)
other = Bimo.from_pretrained("Barium3/Bimo", revision="v0.1.0",
                             cache_dir="./model-cache", local_files_only=True)
```

- 安装 `.[inference]` 提供推理和下载功能。只准备缓存可安装 `.[hub]`。首次下载私有模型需事先 `hf auth login`，也可使用环境变量 HF_TOKEN。传入 token 时仅用于联网请求。避免将实际令牌写入源码、参数日志和分享的文件。
- `Bimo.load()` 在无显式目录且未设置 BIMO_HOME 时自动查缓存。`Bimo.from_pretrained(repo_id=None, *, revision=None, cache_dir=None, local_files_only=False, force_download=False, token=None, style="default", threads=None)` 总是走缓存与 Hub 路径，忽略 BIMO_HOME。预下载函数 `bimo.hub.download` 返回校验通过的 Resources。
- 官方模型为 `Barium3/Bimo`，SDK 别名 `v0.1.0` 映射到固定提交 `542d77e85394d3f308589e56c58b58c09b2003be`。可用 BIMO_REPO_ID 指定同一快照的镜像。支持 SDK 别名 `v0.1.0` 或完整提交哈希，不追随 main。程序只请求 14 个推理文件，包括 5 份清单及 bimo.json。所有资源都缓存后，未编码字和部件组合也能离线使用。
- SDK 内置 bimo.json 的 SHA-256。校验链覆盖模型族、版本、每份资源清单、跨包依赖和文件内容。检测到不一致会停止加载。原始本地分包目录可以不带 bimo.json，仍按本地包的依赖和校验规则处理。
- 默认使用 Hugging Face 标准缓存，`cache_dir` 与命令行 `--cache-dir` 指向缓存根目录。`BIMO_HOME` 则直接指向包含 base 等子目录的资源目录。搬迁时请复制完整的实际文件，注意缓存内可能有符号链接。
- `--offline`、`local_files_only=True`、`BIMO_OFFLINE=1` 或 `HF_HUB_OFFLINE=1` 均可禁止下载。缓存完好时不请求版本更新，也无需有效登录。`verify` 始终仅校验本地。缓存不全可联网执行 `bimo download` 补齐。缓存损坏可联网执行 `bimo download --force` 重新下载。已下载的私有文件仍保存在本机，退出登录不会清除它们。

```sh
bimo --cache-dir ./model-cache download
bimo --cache-dir ./model-cache --offline verify
bimo --cache-dir ./model-cache --offline write '山[⿰氵木]水' --svg out.svg
bimo --cache-dir ./model-cache --offline demo
```

## 整幅排版

```python
from bimo import Layout, Result

source = pen.write("清风徐来水波不兴", continuous=True)
sheet = Layout(bounds=(0, 0, 390, 640), font_size=120, padding=28,
               letter_spacing=20, line_spacing=40, direction="vertical", align="center")
poster = source.layout(sheet)
poster.to_svg("竖排.svg")
poster.save("记录.json")
print(poster.frame, poster.bounds, poster.warnings)

# 仅重排，同一份原始笔迹可反复使用
wide = Result.load("记录.json").layout(bounds=(0, 0, 640, 340), font_size=124,
                                     padding=28, letter_spacing=18,
                                     line_spacing=26, align="center")
wide.replay("横排.svg")
assert wide.glyphs == source.glyphs
```

也可一次调用 `pen.write("清风\n徐来", layout=sheet)`，或直接写 `pen.write("山水", bounds=(10, 20, 320, 180), font_size=100)`。排版只处理生成后的轨迹，不参与模型解码。直接使用 `sheet.place(source.glyphs, source.metadata.get("flow"))` 可以获取 Page。加载完整记录、排版和导出只依赖 Python 标准库。见[可运行示例](../examples/typeset.py)。

| 参数 | 含义及默认行为 |
|---|---|
| `bounds=(x, y, width, height)` | 左上角、宽、高。与字号、间距共用 SVG 坐标单位。省略时，按内容生成画布 |
| `font_size=64` | 正方字格边长。字形等比缩放并留出笔画余量，标点占一格 |
| `letter_spacing=0`、`line_spacing=0` | 相邻字格之间、行或列之间的额外距离，均非负。竖排时字距沿纵向 |
| `direction="horizontal"` | 横排从左到右。`vertical` 自上而下、从右向左换列。`vertical-lr` 向右换列。竖排保持字头朝上 |
| `wrap=True` | 在可用宽度或高度放不下下一个字格时换行或换列。设为 False 仍保留显式换行 |
| `padding=0`、`align="start"` | 四边等量留白。每行和整组按阅读方向的起点、中央或终点对齐，可选 start、center、end |
| `overflow="shrink"` | 换行后仍放不下时，等比缩小字号与间距，保留留白，warnings 提供 layout_shrunk 和 factor。设为 error 时抛出 layout_overflow |

- `result.frame` 是画布。`result.bounds` 是轨迹点的实际外接框，不含笔宽。两者均为 (x, y, width, height)。`size` 是实际框的宽高。
- `result.placed` 返回展示用坐标副本。启用排版后，`line` 和 `cell` 是从 0 起算的行或列号和格号。`row` 仍是模型原行号。索引、`glyphs`、`strokes` 始终读取原始轨迹。续写时传完整记录或原始点，排版后的字典不能用作前缀。
- `result.fit(800, 600, padding=32)` 把已有构图整体等比放入新画布，不重新断行。适合保留连续书写的相对落位。另有 `move(x, y)`、`scale(factor)`、`rotate(degrees)`。移动会带着画布一起平移，缩放和顺时针旋转以画布中心为基准。以上操作均返回新结果，可链式调用。再次 `layout(...)` 从原始笔迹开始，清除几何变换。
- 只需改变导出尺寸时可以调用 `result.to_svg("整幅.svg", width=800, height=600, padding=32, align="center")`。`replay` 也接受这些参数。
- 启用排版后每个空格占一格，制表符占四格，换行符强制换行或换列。空白不会生成字或改变模型的上下文。行内结构式 `[⿰氵木]` 占一格。预览页打开「整幅排版」后可用 Shift+Enter 插入换行，先应用排版再提交含空白的文本。

## 连续书写和半字续写

这两个选项属于实验功能，默认独立解码。

```python
page = pen.write("山沐[⿰氵木]水", continuous=True)
page.replay("连写.svg")
for glyph in page:
    print(glyph["char"], glyph["row"], glyph["cap"])

# 单字续写，传入已写的点
ink = page[0]["ink"]
one = pen.write("山", prefix=ink[:len(ink)//2])

# 保留第一个字，接着第二个字向后写，允许改变风格
part = page[1]["ink"]
prefix = [page[0], dict(page[1], ink=part[:len(part)//2])]
v = pen.explore(seed=17, amount=0.35)
continued = pen.write("山沐[⿰氵木]水", continuous=True, prefix=prefix, style=v)

# 两个已写完的字，从第三个字开始
more = pen.write("山沐清风", continuous=True, prefix=page[:2], partial=False)
```

- text 应包含完整目标文字，包括已给出的部分。连续书写会保留已完成字的状态，自动预测下一字落点和换行。每个字仍会重新起笔。纸宽通过排版层控制，不会改变模型预判的行号。每次 write 重新建立缓存，跨调用衔接需传入前缀。
- 原生字保留下一字预读。下一字为未编码字或显式组合时，该位置的文字预读置零，保留风格和前文。轮到该字时使用共享规划器的 12 个槽位。无需扩展字向量。
- prefix 可传非空点数组、单个字典或按字排列的字典数组。每个字典提供 ink 和可选的 row、char。行号从 0 开始，省略时沿用当前行，显式指定时只能保持或加 1。char 应与对应的目标单元一致。行内结构式算一个单元。用原始字典数组多字续写要求 continuous=True。独立字可以用 Result 追加文字。
- 各字使用同一个坐标系。原项目数据的 x、y 原始值除以 128，外部设备应先对齐单位、方向和比例。每字 1 至 550 点，首点必须起笔。单字局部坐标可以直接试写。不要将逐字居中的独立轨迹直接拼成多字前缀。仅有图片或文本时需要先获得时序轨迹。
- 原始点或字典数组默认续写最后一字。完整记录默认固定所有已写完的字，cut 留下的半字自动续写。partial=False 表示末字也已写完。partial=True 需要提供前缀。输入 style 控制续写部分，前缀不会自动改变风格坐标。
- 行文和续写输出额外包含 row（行号）与 given（保留点数）。用 `g["ink"][:g["given"]]` 读取给定部分，用 `g["ink"][g["given"]:]` 读取新增部分。用 `result.prefix` 取原始前缀副本，无前缀时为 None。完整记录的 metadata 另含 continuous、partial 和 prefix_units。
- 先用短句测试。字间位置可能漂移，模型也可能提前停止或触顶。`cap=False` 不能保证新增笔画、字形完整或可读。未编码字和组合字尤其需要目视核对。**导出的轨迹、SVG 和完整记录均包含已给的笔迹。**
- 预览页可勾选连续书写并点击「写出来」，切换整页或单字。向左拖动进度条，点击「从进度处续写」，或用「导入前缀 JSON」读取点数组或字典列表。页面续写操作只对本次请求生效。可运行[完整示例](../examples/continue_writing.py)。


### 保存与接写

```python
from bimo import Result

start = pen.write("清风", continuous=True, style=pen.explore(seed=17, amount=0.35))
full = start.append("徐来")                  # start 仍只有两个字
part = full.cut(0.5, unit=2)                 # 保留“清”和“风”的前半段点
again = pen.write("清风徐来", prefix=part)
full.save("行文.json")
longer = Result.load("行文.json", pen=pen).append("水波不兴")
print(longer.completed, longer.truncated, longer.warnings)
```

- `append("新文字")` 只接收要追加的文字，返回新结果。`pen.write(..., prefix=...)` 需要完整目标文字。两者默认沿用记录中的风格、连续书写模式、标点映射和排版，可显式传参覆盖。独立字按字保留，连续书写重建前文状态。新写部分可能因预读变化而与一次写完整句有差异。
- `cut(fraction, unit=None)` 按点数保留指定字开头的比例，向下取整且至少保留一点。比例大于 0 且不超过 1。unit 从 1 开始，默认最后一字。保留此前的整字，移除后文。真正截短的字记录为 unfinished。
- `Result.load(path)` 和 `Result.from_dict(record)` 检查原始轨迹，重算排版。可读取旧版完整记录。没有绑定 pen 时，追加文字会使用 Bimo.load 的默认资源查找顺序。若需控制运行环境，传入 `pen=pen`。
- `truncated` 表示有字触及点数上限。`completed` 表示未发现触顶、切开的半字或半字续写没有新增落笔运动等问题，不能判断识别率或书写质量。`warnings` 给出 point_limit、unfinished、no_new_motion 等提示。排版缩小不影响 completed。

`base_revision` 和 `planner_revision` 保存经过校验的资源清单 SHA-256，后者在纯原生请求中为 null。规划器清单还绑定基础包和符号包。复现时应保留同一组资源，包括使用过的可选扩展拆分表。不同运行环境和批次可能改变输出。保留原始轨迹即可直接渲染，不依赖再次推理。

## 文字与组字

| 输入 | 处理方式 |
|---|---|
| `pen.write("山水")` | 原生字直调，via 为 native |
| `pen.write("沐")` | 原生字表外且笔顺表支持时走共享规划器，via 为 structure |
| `pen.write("沐⿰")` | 查字名的已知拆分并核对左右布局，via 为 compose |
| `pen.write("⿰氵木")` | 直接组合部件。也可写 氵⿰木 或 氵木⿰ |
| `pen.write("山[⿰氵木]水")` | 方括号标出行内结构式，共三个单元 |
| `pen.compose("⿱艹⿰氵木")` | 递归使用前缀表达式。compose 沿用单个字典返回值 |
| `pen.write("你好，世界！", map_punctuation=True)` | 对未收录的 ，！？：； 尝试半角映射，original 保留原字符 |

`char` 是输入标签。`via` 记录生成路径。`cap` 为真表示达到 550 点上限。以上字段都不能判断字是否写对。组合字还提供 query、ids、effective、support、root_lookup 等信息。扩展表可补充快捷式，查到拆分并不保证按字直调或正确书写。

Bimo 统一处理普通文字与结构式之间的空白。含空格或换行的请求请启用排版，例如 `layout=Layout()`。以前用空格分隔的结构式，也可以改用连续的方括号。单条显式结构式最多 96 个符号，最多嵌套 8 层。max_glyphs 可设为正整数限制本次单元数。任一单元失败时整次调用抛错。

## 风格空间

```python
a = pen.get_style()
b = pen.explore(seed=17, amount=0.35)
mid = pen.style.interpolate(a, b, t=0.5)
v = pen.style.mix([a, b, mid], weights=[2, 1, 1])
print(pen.style.distance(a, v))
pen.style.save(v, "point.json")
result = pen.write("清风", style=pen.style.load("point.json"))
```

- 唯一预设为 `default`。也可自带 128 个有限数的向量。坐标转换为 float32，不自动归一化。
- `pen.explore(seed=17, amount=-0.3, origin=None)` 默认从当前点沿编号确定的方向移动。seed 为 0 至 4294967295 的整数。用 NumPy default_rng 生成标准正态向量并归一成单位方向，amount 为有符号距离。建议保存完整坐标。
- 插值比例 t 在 0 至 1 之间。mix 默认等权，允许非负权重，按总和归一，至少有一个权重大于零。distance 是向量欧氏距离，不能当作视觉相似度评分。
- 上述运算和 load 都不改变当前点。`pen.set_style(v)` 更新后续调用，无参时恢复默认。共享实例上建议按次传入 style。新坐标首次组字需重建索引。
- `from bimo import StyleSpace, vector, explore, formula, units` 支持无权重使用。显式向量运算与文件读写可用 `StyleSpace()`，只有随机探索需要 NumPy。字名快捷式需要提供拆分查找函数。
- [研究示例](../examples/slots.py)演示底层规划与解码。研究模块属于实验性接口。

## 错误处理

```python
from bimo import BimoError

try:
    pen.write("山[⿰氵木]🙂")
except BimoError as e:
    print(e.code, e.unit, e.token)  # unsupported_character 3 🙂
```

`BimoError` 继承 ValueError。StyleError 和 ResourceError 都继承 BimoError。`e.as_dict()` 与 HTTP 失败响应、命令行执行错误的 JSON 相同。error 为可读消息，code 供程序判断，unit 为从 1 开始的书写单元序号，input 为出错内容。没有具体位置时这两个字段为 null。Python 列表索引从 0 开始。

| code | 检查内容 |
|---|---|
| empty_text、invalid_text、too_many_units | 空输入、文字类型或编码、单元上限 |
| invalid_formula、unsupported_character、unsupported_space、unsupported_punctuation | 结构式、缺字、空白、标点选项 |
| invalid_layout、layout_overflow、invalid_record | 排版参数、严格模式空间不足或保存的记录无效 |
| invalid_prefix | 点格式、点数、目标字名、行号或前缀模式不匹配 |
| hub_unavailable、hub_access、download_failed | 缺少依赖、无私有仓库访问权限或下载失败 |
| offline、cache_error、incomplete_snapshot、version_mismatch | 禁止联网、缓存读取异常、资源不全或版本不匹配 |
| invalid_style、resource_error | 风格参数或本地资源完整性 |
| composition_failed、planning_failed、numeric_error | 部件证据、规划过程、数值异常 |
| invalid_request、invalid_size、unsupported_media_type、forbidden、not_found | 选项或 HTTP 请求 |
| execution_error | 命令行执行时的其他环境或文件错误 |

## 命令行

```sh
bimo explore --seed 17 --amount 0.35 --out a.json
bimo explore --seed 8 --amount 0.25 --out b.json
bimo interpolate a.json b.json --t 0.5 --out mid.json
bimo mix a.json b.json --weights 3 1 --out point.json
bimo distance a.json b.json
bimo write '山[⿰氵木]水' --style point.json --json ink.json --record full.json --svg ink.svg --replay
bimo write '你好，世界！' --map-punctuation --save-style actual.json
bimo --json-errors write '山[⿰氵木]🙂'
bimo write '清风徐来' --continuous --record page.json --svg page.svg --replay
bimo write '清' --prefix ink-prefix.json --record continued.json
bimo write '清风徐来' --continuous --prefix complete.json --complete-prefix --svg more.svg
bimo layout page.json --bounds 0 0 390 640 --font-size 120 --letter-spacing 20 --line-spacing 40 --direction vertical --padding 28 --align center --svg vertical.svg --placed placed.json
bimo write '清风徐来水波不兴' --prefix page.json --record longer.json
bimo demo --port 8765 --no-browser
```

`--json` 写原始轨迹，`--placed` 写排版轨迹，`--record` 写完整记录。`write` 和 `layout` 共用排版选项，包括 `--no-wrap` 和 `--overflow error`。`layout` 无需权重。`--json-errors` 放在子命令前，执行失败时向 stderr 写 JSON，退出码为 2。命令行语法错误由 argparse 报告。

## 本地 HTTP

命令行的 `--prefix` 读取 UTF-8 JSON 前缀文件，格式同 Python 的 prefix。可直接传入完整记录。

启动预览后使用 `http://127.0.0.1:8765`。仅接受本机同源请求。POST 使用 application/json，/style 最大 32 KiB，/write 和 /layout 各最大 2 MiB，最多 16 个单元。服务不保存笔迹、向量或文件路径。

| 路径 | 内容 |
|---|---|
| GET /style | 当前起点的 name、vector，以及结构包清单是否存在的 structure 标记 |
| POST /style | operation 省略或为 explore 时传 seed、amount 和可选 style，返回 vector |
| POST /style | interpolate 传 a、b 和可选 t，mix 传 points 和可选 weights，返回 vector |
| POST /style | distance 传 a、b，返回 distance |
| POST /write | 传 text 和可选的 style、map_punctuation、continuous、prefix、partial、layout，返回与 result.to_dict() 相同的记录 |
| POST /layout | 传 record 完整记录和可选的 layout 参数对象。未提供 layout 时恢复原记录，传入新参数时离线重排 |

```json
{"text":"山[⿰氵木]水，清风","style":"default","map_punctuation":true,"continuous":true,"prefix":[[0,0,1],[0.01,0.06,0]]}
```

风格输入为 default 或 128 个数的一维数组，省略时继承完整前缀记录的风格，无记录时使用服务的当前点。每次请求独立。页面默认关闭标点映射。输入错误返回 HTTP 400，保留原字符串字段 error，并增加可机读的错误信息。
