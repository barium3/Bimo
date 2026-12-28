# Bimo.js · Third-party notices

[简体中文](#第三方声明) · [MIT](LICENSE) · [Browser guide](README.md)

The studio and minimal sketch share the unmodified [p5.js 1.11.3](https://www.npmjs.com/package/p5/v/1.11.3) distribution. The library and its [LGPL 2.1 text](examples/studio/p5-license.txt) match the upstream package byte for byte. Retain its notice and consult the [corresponding source](https://github.com/processing/p5.js/tree/v1.11.3) when distributing the demos. The SDK runs independently of p5.js.

The four Wasm files are built from Bimo's C sources in `kernel/`. Node.js, TypeScript, compilers and browsers are installed separately. The package contains the file names, lengths and hashes of the required [model resources](https://huggingface.co/Barium3/Bimo). The weights, style coordinate, symbolic tables and optional projection are stored separately.

## 第三方声明

书写实验室和极简示例共用未经修改的 [p5.js 1.11.3](https://www.npmjs.com/package/p5/v/1.11.3)。库文件及随附的 [LGPL 2.1 文本](examples/studio/p5-license.txt)均已与上游包逐字节核对。分发示例时请保留原声明并核对[对应源码](https://github.com/processing/p5.js/tree/v1.11.3)的提供方式。SDK 可独立于 p5.js 运行。

四个 Wasm 文件由包内 `kernel/` 目录下的自研 C 源码编译。Node.js、TypeScript、编译器和浏览器均需另行安装。包内记录了[模型资源](https://huggingface.co/Barium3/Bimo)的文件名、长度和校验值。权重、风格向量、符号表和可选预建索引单独存放。
