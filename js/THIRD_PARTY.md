# Bundled files and separate resources

The two demos share an unmodified local p5.js 1.11.3 distribution. Its banner credits the p5.js project. The license is included in [p5-license.txt](examples/studio/p5-license.txt). The SDK engine does not import p5.js.

The four Wasm modules are built from the accompanying C sources in `kernel/`. Rebuilding uses a local Apple Clang toolchain. Node.js, TypeScript, browsers and developer tools are not redistributed.

Bimo model parameters, the planner, the style coordinate, symbol and decomposition tables, and reference handwriting are separate private resources. This archive includes only their file identifiers, lengths and hashes. Review rights to each resource, the SDK and the examples before any distribution. See [LICENSE.md](LICENSE.md).

The optional default projection produced by bimo-index is derived from the Bimo resources. It is private and separately stored. No right to redistribute it is granted by this SDK.

The copy matches [p5 1.11.3](https://www.npmjs.com/package/p5/v/1.11.3) and its license file byte for byte. See the [corresponding upstream source](https://github.com/processing/p5.js/tree/v1.11.3) and [LGPL 2.1 text](examples/studio/p5-license.txt). Retain the library notice and settle corresponding source delivery before sharing the demos.

两个示例共用一份未经修改的 p5.js 1.11.3，已核对源包、文件和随附的 LGPL 2.1 文本。分发前还需落实相应源码的提供方式。四个 Wasm 文件可以用随附的 C 代码构建。模型资源与预计算索引独立保管，本包不授予其分发权。
