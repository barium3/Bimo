# Bimo.js · 0.1.0

[简体中文](https://github.com/barium3/Bimo/blob/main/js/README.zh-CN.md) · [TypeScript reference](https://github.com/barium3/Bimo/blob/main/js/src/bimo.d.mts)

Write Chinese pen trajectories in a browser. The engine uses ES modules, workers and WebAssembly SIMD. Inference runs locally, including component planning and continuation. The SDK archive contains no model files. Bimo.js uses the [MIT License](https://github.com/barium3/Bimo/blob/main/js/LICENSE).

[Python SDK](https://github.com/barium3/Bimo) · [Model files](https://huggingface.co/Barium3/Bimo)

## Install

Use Node.js 20 or later. Run these commands in your project, then [prepare the seven model files](https://github.com/barium3/Bimo#deployment) under `public/assets/`. Serve `public/` over HTTPS or on localhost.

```sh
npm install @barium3/bimo
./node_modules/.bin/bimo-copy public/bimo
```

### Build from source

Use Node.js 20+ for packaging. Run `pnpm pack` in the checkout’s `js` directory and install the resulting archive in your project.

```sh
npm install --offline --ignore-scripts ./barium3-bimo-0.1.0.tgz
```

Follow the [browser deployment guide](https://github.com/barium3/Bimo#deployment) to download the seven model files. If you already have the Python cache, run `python -m bimo --offline download` to print its snapshot path. The SDK checks the [seven file hashes](https://github.com/barium3/Bimo/blob/main/js/src/pins.mjs).

## Use the SDK

Import from `@barium3/bimo` if your build handles worker URLs and Wasm. Alternatively run `./node_modules/.bin/bimo-copy public/bimo` in your project. Preserve relative paths and mount the seven model files under the same origin at `/assets/`. Serve ES modules as JavaScript and Wasm as `application/wasm`. A secure context, module workers, Web Crypto and Wasm SIMD are required.

```js
import {Bimo, Layout, Result} from '/bimo/bimo.mjs'

const pen = await Bimo.load({assets: '/assets/', workers: 6})
try {
  const result = await pen.write('山[沐⿰]水')
  for (const glyph of result) console.log(glyph.char, glyph.via, glyph.cap)
  const page = result.layout(new Layout({
    bounds: [0, 0, 500, 300], fontSize: 96, direction: 'vertical',
    letterSpacing: 4, lineSpacing: 12, align: 'center', padding: 16
  }))
  const svg = page.toSVG()
  const restored = Result.from(page.toJSONRecord(), pen)
  const longer = await restored.append('木')
  const style = pen.explore({seed: 12, amount: 2})
  const line = await pen.write('山沐水', {continuous: true, style})
  const resumed = await pen.write('山沐水', {prefix: line.cut(0.5, 2)})
  const glyph = await pen.compose('⿰氵木')
  for await (const {index, point} of pen.stream('山水')) console.log(index, point)
} finally {
  pen.close()
}
```

Each instance handles one active request. A new request or `pen.cancel()` rejects the old one with `AbortError`. Use `workerURL` to override worker resolution. Cross-origin isolation enables parallel inference with shared memory. Configure your server to send `Cross-Origin-Opener-Policy: same-origin` and `Cross-Origin-Embedder-Policy: require-corp`. The fallback has one inference lane. Permit same-origin workers, scripts, assets and Wasm compilation in your content security policy.

### Input and output

- `pen.write` accepts up to 64 units. Inspect `result[0].ink` for raw points [x, y, stroke start]. A value of 1 starts a stroke. Use `placed` for display and raw points for continuation. Records include the text, style and any supplied ink. Treat them as private.
- `沐` uses the native vocabulary or shared planner. `沐⿰` requests a known left-right split. `⿰氵木` supplies components explicitly. Use brackets in mixed text. Check `via` for native, structure or compose. Unknown decompositions can fail. A completed trace can still depict the wrong character.
- Independent glyphs can run in parallel. Continuous writing and prefix completion are experimental. Check `completed`, `truncated`, `warnings` and the 550-point cap. Use `layout: {}` for whitespace, `mapPunctuation: true` for optional punctuation mapping, and `horizontal`, `vertical` or `vertical-lr` for page direction.
- `default` is the only preset. A 128-number array or Float32Array also works. Use `pen.style.mix`, `interpolate`, `distance` or `pen.explore`. Share vectors to reproduce a style across runtimes.

## Cache and index

| Option | Behavior |
|---|---|
| `cache: 'auto'` | Verify IndexedDB entries, fetch missing or damaged assets from the same origin and fall back to memory when necessary |
| `cache: 'offline'` | Require all seven cached files. Rebuild the planner index locally if needed |
| `cache: 'refresh'` | Fetch and verify assets again. Rebuild the current style index on demand |
| `cache: 'off'` | Bypass persistent model and index storage |
| `cacheStyles: false` | Save the default index only. Enable to retain one additional custom style |
| `indexMiB: 16` | Integer 1–128, resident projection page budget for a persisted index |

Call `await pen.prepare({onStage: console.log})` to warm up a style. Native requests skip the build. The seven files occupy about 52.6 MiB. Each persistent index adds about 137 MiB. Building also needs temporary buffers. If the index cannot be persisted the full projection stays in memory. `pen.stats.indexBytes` excludes the model, metadata, solver scratch space and browser overhead. Inspect `pen.info.cache`, `pen.stats.indexSource` and `await Bimo.cacheInfo()`. Close active instances before `await Bimo.clearCache({scope: 'all'})`. Other scopes are assets, index and custom.

For offline restarts, your application must also cache its HTML, modules, workers and Wasm. The SDK manages model and index storage in IndexedDB. Browser eviction, site-data cleanup and private mode can remove access. Protect this origin because other code there can read its data.

### Optional default projection

```sh
./node_modules/.bin/bimo-index /path/to/bimo ./default.bimo
```

Use a fresh destination outside Git. Keep the optional 138 MiB index local. Rebuild older projections for this format. In your own app, set `indexURL: '/default.bimo'` for same-origin, redirect-free loading. Auto mode imports it only on a missing default index with all assets stored. Damaged data falls back to local computation. Custom styles require their own solver run. A constrained network can make preloading slower.

On memory-constrained devices, try `workers: 3` and `indexMiB: 4`. Test on the intended device.

## Verify

Run `node --test tests/api.test.mjs` with no weights. Set `BIMO_TEST_ASSETS` to cover the seven model file hashes. With Chrome installed, set `BIMO_CHROME` to its executable and run `npm run test:browser`. Output goes to ignored `results/`. The optional `npm run test:types` needs TypeScript. Use `pnpm pack` to create a local archive. The optional kernel rebuild uses Apple Clang and Python 3.
