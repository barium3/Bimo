# Bimo.js · 0.1.0

[简体中文](README.zh-CN.md) · [TypeScript reference](src/bimo.d.mts) · [Minimal sketch](examples/minimal/sketch.mjs) · [Studio](examples/studio/sketch.mjs)

Write Chinese pen trajectories in a browser. The engine uses ES modules, workers and WebAssembly SIMD. The two demos add p5.js for drawing. Inference runs locally, including component planning and continuation. The private archive contains no model files. Bimo.js uses the [MIT License](LICENSE). See [third-party notices](THIRD_PARTY.md) for p5.js.

[Python SDK](https://github.com/barium3/Bimo) · [Model files](https://huggingface.co/Barium3/Bimo)

## Start locally

Use Node.js 20+ and authorized local packs. From the Git checkout, change to the `js` directory. The Python client prints the verified snapshot path with `python -m bimo --offline download` after private setup. Pass that directory to the local host.

```sh
node bin/bimo-serve.mjs --assets /path/to/bimo --port 53553
```

Open the [studio](http://127.0.0.1:53553/) or [minimal sketch](http://127.0.0.1:53553/minimal/). The host binds to loopback, verifies the [seven file hashes](src/pins.mjs) and serves an allowlist. Use `--solo` to test without cross-origin isolation. Changing ports creates another storage origin. Keep tokens and private files out of any public directory.

To use a locally built archive in a separate project, run

```sh
npm install --offline --ignore-scripts ./barium3-bimo-0.1.0.tgz
./node_modules/.bin/bimo-serve --assets /path/to/bimo --port 53553
```

## Use the SDK

Import from `@barium3/bimo` if your build handles worker URLs and Wasm. Alternatively run `./node_modules/.bin/bimo-copy public/bimo` in an authorized local project. Preserve relative paths and mount the seven approved files under the same origin at `/assets/`. The SDK never needs a Hub token. Serve ES modules as JavaScript and Wasm as `application/wasm`. A secure context, module workers, Web Crypto and Wasm SIMD are required.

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

Each instance handles one active request. A new request or `pen.cancel()` rejects the old one with `AbortError`. Use `workerURL` to override worker resolution. Cross-origin isolation enables parallel inference with shared memory. The local host sends `Cross-Origin-Opener-Policy: same-origin` and `Cross-Origin-Embedder-Policy: require-corp`. The fallback has one inference lane. Permit same-origin workers, scripts, assets and Wasm compilation in your content security policy.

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

The studio registers a service worker for both demos. Visit it first, check storage and wait for installation before restarting offline. The SDK alone leaves static asset caching to your application. Browser eviction, site-data cleanup and private mode can remove access. Protect this origin because other code there can read its data.

### Optional default projection

```sh
node bin/bimo-index.mjs /path/to/bimo ./default.bimo
node bin/bimo-serve.mjs --assets /path/to/bimo --index ./default.bimo
```

Use a fresh destination outside Git. The optional 138 MiB file is private. Rebuild older projections for this format. In your own app, set `indexURL: '/default.bimo'` for same-origin, redirect-free loading. Auto mode imports it only on a missing default index with all assets stored. Damaged data falls back to local computation. Custom styles require their own solver run. A constrained network can make preloading slower.

Touch-first demos request at most three workers, a 4 MiB projection page budget and pixel density up to 2. Test on the intended device before promising support. On a phone, localhost refers to the phone itself.

## Verify

Run `node --test tests/api.test.mjs` with no weights. Set `BIMO_TEST_ASSETS` to cover the seven private file pins. With Chrome installed, set `BIMO_CHROME` to its executable and run `npm run test:browser`. Output goes to ignored `results/`. The optional `npm run test:types` needs TypeScript. Use `pnpm pack` for a private archive. The optional kernel rebuild uses Apple Clang and Python 3.
