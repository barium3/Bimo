# Bimo.js · 0.1.0

[English](README.md) · [接口类型](src/bimo.d.mts)

`@barium3/bimo@0.1.0` 提供浏览器端中文手写轨迹生成。浏览器通过 ES Modules、Web Worker 和 WebAssembly SIMD 执行书写。单独使用 SDK 不依赖 p5.js、Python 或推理服务。包内有类型声明、四个 WASM 文件、内核源代码和两个 p5.js 示例。模型资源单独保管，包内没有权重、密钥或生成笔迹。

Bimo.js 自研代码采用 [MIT 许可证](LICENSE)。示例所用的 p5.js 见[第三方声明](THIRD_PARTY.md#第三方声明)。

[Python SDK](https://github.com/barium3/Bimo/blob/main/README.zh-CN.md) · [模型文件](https://huggingface.co/Barium3/Bimo)

## 从源码运行

进入仓库的 `js/` 目录。使用带有五个资源包的本地目录，或使用已获授权的 Python 客户端执行 `python -m bimo --offline download` 输出的目录。

```sh
node bin/bimo-serve.mjs --assets /path/to/bimo --port 53553
node --test tests/api.test.mjs
```

可选的 `npm run test:types` 需要安装 TypeScript。`npm run test:browser` 需要 Chrome 和资源目录，分别设置 `BIMO_CHROME` 和 `BIMO_TEST_ASSETS`。浏览器测试会把输出保存在忽略提交的 `results/` 中。使用 `pnpm pack` 创建私有压缩包。

## 从本地包运行

需要 Node.js 20 或更高版本和一个已经备好的 Bimo 资源目录。只在本机安装。以下命令中的路径按本地文件位置调整。

```sh
npm install --offline --ignore-scripts ./barium3-bimo-0.1.0.tgz
./node_modules/.bin/bimo-serve --assets /path/to/bimo --port 53553
```

访问 [书写实验室](http://127.0.0.1:53553/) 或 [p5.js 极简示例](http://127.0.0.1:53553/minimal/)。命令行只监听 127.0.0.1，启动时校验资源，不包含写文件接口。macOS 可加 `--open`，`--solo` 用于模拟无跨源隔离的页面。改端口会切换缓存。首次访问实验室后，点右上角“本地缓存”，确认模型资源 7/7、离线页面已保存。可先点“预建默认索引”，也可以等首次组字时自动建立。

七个文件相对于资源根目录的位置如下，校验值见 [pins.mjs](src/pins.mjs)。仅使用已授权的本机文件。SDK 不从外部模型站下载文件。

```text
base/base.safetensors
base/vocabulary.json
style/default.json
structure/planner.safetensors
symbols/ids.json
symbols/strokes.json
extended/ids.json
```

## 在自己的页面中调用

需要安全上下文、模块 Worker、Web Crypto 和 WebAssembly SIMD。把资源目录同源挂载在 `/assets/`。保留 SDK 各模块的相对路径，最简方式是将静态文件复制进一个空目录，再从 HTML 的模块脚本导入。

```sh
./node_modules/.bin/bimo-copy public/bimo
```

```js
import {Bimo, Layout, Result} from '/bimo/bimo.mjs'

const pen = await Bimo.load({assets: '/assets/', workers: 6})
const result = await pen.write('山[沐⿰]水')
console.log(result[0].ink, result.length, result.warnings)
for (const glyph of result) console.log(glyph.char, glyph.via)

const one = await pen.compose('⿰氵木')
const page = result.layout(new Layout({
  bounds: [0, 0, 500, 300], fontSize: 96, direction: 'vertical',
  letterSpacing: 4, lineSpacing: 12, align: 'center', padding: 16
}))
const drawing = page.toSVG()
const restored = Result.from(page.toJSONRecord(), pen)
const longer = await restored.append('木')
pen.close()
```

使用能解析包名的构建工具时，可直接从 `@barium3/bimo` 导入。若构建工具没有自动处理嵌套的 Worker 或 WASM，使用上面的静态复制命令，并传入 `workerURL: '/bimo/worker.mjs'`。ES 模块使用 JavaScript MIME 类型，WASM 使用 `application/wasm`。页面允许加载同源脚本、Worker 和资源。在严格 CSP 下还需要允许 WebAssembly 编译。多线程依赖页面处于跨源隔离状态，示例服务已发送以下响应头。缺少隔离时自动用单线程内核。

```text
Cross-Origin-Opener-Policy: same-origin
Cross-Origin-Embedder-Policy: require-corp
```

## 书写、风格与续写

- `pen.write('山水')` 返回可迭代、可索引的 Result。原始 `ink` 点为 `[x, y, 起笔标志]`，1 代表新笔，0 代表延续。每次最多 64 个书写单元，每个最多 550 点。查看 `completed`、`truncated`、`warnings` 判断是否触顶、未续出新笔迹或发生排版缩放。
- `沐` 按字表选择原生或结构路径，`沐⿰` 按指定布局查询拆分，`⿰氵木` 直接指定部件。混排用 `山[⿰氵木]水`。缺少拆分、部件证据不足或输入无效会报错。生成成功不能保证书写正确。
- 单字按 `via` 区分 `native`、`structure`、`compose`。用 `pen.characters` 和 `pen.structural` 查询两个字表。风格预设只有 `default`，也支持 128 维数组或 Float32Array。可用 `pen.style.mix`、`interpolate`、`distance` 和 `pen.explore`。
- 独立书写可批量并行。连续书写使用同一段上下文。空格和换行需要启用 `layout: {}`，常用中文标点映射用 `mapPunctuation: true`。支持 `horizontal`、`vertical` 和 `vertical-lr`，`wrap` 控制换行。使用 `placed` 绘制排版坐标，续写应保留原始坐标。
- 同一实例每次只执行一个请求。新请求会取消旧请求，可手动 `pen.cancel()`。被取消的 Promise 以 `AbortError` 结束。离开页面或结束使用时调用 `pen.close()` 释放线程。多个实例可以共享同源磁盘缓存。

```js
const pen = await Bimo.load()
const style = pen.explore({seed: 12, amount: 2})
const line = await pen.write('山沐水', {continuous: true, style})
const half = line.cut(0.5, 2)
const resumed = await pen.write('山沐水', {prefix: half})
for await (const {index, point} of pen.stream('山水')) {
  console.log(index, point)
}
pen.close()
```

[p5.js 极简代码](examples/minimal/sketch.mjs) 展示如何按起笔标志绘线。[完整实验室](examples/studio/sketch.mjs) 展示实时播放、手写起笔、续写和导出。所有方法和字段见 [TypeScript 声明](src/bimo.d.mts)。

## 缓存与离线

| Bimo.load 选项 | 读取规则 |
| --- | --- |
| `cache: 'auto'` | 默认先读 IndexedDB，校验失败或缺失时从同源目录补读。无法保存时回退内存 |
| `cache: 'offline'` | 七个资源仅从 IndexedDB 读取，缺失或损坏直接报错。索引可以离线重建 |
| `cache: 'refresh'` | 从同源目录重读并验证模型，首次使用结构路径时重构当前风格的索引 |
| `cache: 'off'` | 完全跳过模型和索引的 IndexedDB 读写 |
| `cacheStyles: false` | 默认仅持久化默认风格的索引。改为 true 时另外保留最近一个自定义风格索引 |
| `indexMiB: 16` | 取 1–128 的整数，控制持久索引投影页在内存中的容量 |

```js
const pen = await Bimo.load({cache:'auto', indexMiB:8})
await pen.prepare({style:'default', onStage:console.log})
console.log(pen.info.cache, pen.stats, await Bimo.cacheInfo())
pen.close()
// 按需执行。all 包含当前资源版本的模型和两类索引
// await Bimo.clearCache({scope:'index'})  // all | assets | index | custom
```

- 模型和符号表约 52.6 MiB，每份持久化索引另需约 137 MiB，另有浏览器存储开销。结构路径首次构建仍需临时内存。关闭持久化、配额不足或自定义风格未选择缓存时，当前完整投影表约 137 MiB 会留在内存中。原生字不触发新建索引。
- `pen.stats.indexBytes` 统计当前投影表或驻留的索引块以及风格中心，不包含浏览器、模型、元数据和构建峰值。`pageReads` 和 `pageHits` 在当前索引实例上累计。`indexSource` 描述最近一次请求。模型加载命中数见 `pen.info.cache.hits`，存储异常见 `pen.stats.cache.warnings`。
- `Bimo.cacheInfo()` 读取当前版本文件清单和索引提交记录，真正使用时再校验数据。`clearCache` 不影响已载入内存的数据和应用静态资源，建议先关闭同源正在工作的实例。浏览器可能因配额、用户清理或隐私模式而移除缓存。缓存中的模型可被同源代码读取，请使用受控的独立来源。
- SDK 不主动注册 Service Worker。自建页面要彻底断网重开，还需自行缓存 HTML、所有模块、Worker、WASM 和渲染依赖。示例服务根页面会注册自己的 Service Worker，缓存完整示例和极简页。其作用域仅在此独立端口。清除整个站点数据会同时移除离线页面。更换程序版本后重新启动服务，联网到本机并刷新页面以更新静态文件。

## 首次构建和移动页面

版本 0.1.0 沿用七份冻结资源。索引格式标记已更新，旧的预建索引需重新生成，浏览器在需要时重建不匹配的索引。标准路径从原生字提取规划、分解对称矩阵和按块投影。六线程求解工作区为 175.25 MiB，整个页面还需模型、词表、解码器、浏览器和临时缓冲区。默认风格和自定义风格均使用这条路径。首次加载可能耗时，建议显示 `pen.prepare({onStage: console.log})` 的进度，并注意此操作会取消该实例的当前请求。

对于同一台机器上的多个浏览器或空缓存实例，可选择提前从冻结资源生成默认投影。只需生成一次，把文件放在受控的本地目录里，避免提交或对外分发。

```sh
./node_modules/.bin/bimo-index /path/to/bimo ./default.bimo
./node_modules/.bin/bimo-serve --assets /path/to/bimo --index ./default.bimo --port 53553
```

- `bimo-index` 使用 Node.js 在本机重现规划和求解，目标文件必须为新文件。文件约 138 MiB，包含特征顺序、风格中心、分块校验值和默认投影，没有新训练的参数或用户笔迹。SDK 安装包不含此文件。
- 启动器的 `--index` 参数仅为两个示例提供这个可选文件。自建页面可调用 `Bimo.load({assets:'/assets/', indexURL:'/default.bimo'})`。只接受同源、无重定向的 Bimo 文件。不会自动搜索其他服务器。
- 仅在 `cache:'auto'`、七个资源已保存、默认风格索引缺失且需要结构规划时使用。首次读取会传输完整文件，逐块校验并写入 IndexedDB。数据损坏时回到本地求解。浏览器已有索引时直接使用已有索引。检查 `pen.stats.indexSource`，对应 `built`、`bundle`、`indexeddb`、`memory` 和 `none`。
- 在限流网络上，传输 138 MiB 可能比本机求解更慢。SDK 默认不指定 `indexURL`。自定义风格继续从冻结模型构建，无法复用默认投影。离线模式不会从服务器读取预建索引。
- 两个演示在主指针为触控的环境下将推理线程上限设为 3，投影页内存上限为 4 MiB，画布像素密度最高为 2。SDK 自身的默认值仍为 6 线程和 16 MiB。无跨源隔离时为单推理通道，构建期间可另外启动一个临时 Worker 并传送小批原生规划。
- 本地启动器只监听电脑的环回地址。移动设备上的 localhost 指向设备自身。嵌入移动页面时要在该页面同源提供模块和获准使用的资源，检查安全上下文、Worker、WASM SIMD 和 IndexedDB 配额。
