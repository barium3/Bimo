# Bimo 0.1.0 验收记录

[English](RELEASE.md) · [授权清单](../THIRD_PARTY.zh-CN.md) · [模型卡](../MODEL_CARD.zh-CN.md)

自研代码采用 [MIT 许可证](../LICENSE)，Python 和 JS 包均附带同一份英文原文。没有新训练。[GitHub](https://github.com/barium3/Bimo) 存放源码，[Hugging Face](https://huggingface.co/Barium3/Bimo) 存放权重和符号资料。两个客户端从同一套冻结资源读取数据。源码树和安装包不含权重、默认向量、真人样本、预建索引和生成记录。

## 已执行的检查

| 项目 | 结果与范围 |
|---|---|
| 冻结核对 | 基础模型 220 个张量、规划器 12 个张量完整复核。重新导出的五个包逐字节一致。四个 Wasm 与 C 源码重编译结果一致。预建索引更新格式标记，投影数据一致 |
| Python | macOS arm64 CPU。单元和集成测试、本地 HTTP 接口、隔离缓存、离线推理与无优化器的合成前向检查。旧版跨 PyTorch 对照中 1,152 个位置的点数、起笔、触顶均一致，1,150 个位置最大坐标差小于 0.0001 |
| Bimo.js | Node.js API、TypeScript 严格模式、离线压缩包安装、Chrome 缓存和恢复、触控模拟、macOS WKWebView。模拟视口不覆盖 iOS 或 Android 真机 |
| 轨迹回归 | 406 组主测试、79 组页面测试与整合前浏览器结果逐字节相同。对照冻结 Python 参考，3,961 个原生单元加 4,235 个结构字中，8,194 / 8,196 满足起笔序列、触顶、元数据一致且最大坐标差小于 0.001。蛇、䦃 保留已知批量差异。页面 370 个位置通过 |
| 可用性限制 | 8,105 个规范字中 133 个达到 550 点上限。正常停笔与轨迹一致性均无法给出人工可读率 |
| 隐私初筛 | 默认风格 3,876 个原生汉字与训练、验证及两组参考池的 3,000,178 对同字轨迹比较。按首点平移、除以 128 后，点数和起笔完全相同且各坐标误差至多 1/128 的命中为零。未涵盖其他风格、变形复现或长段关联。隐私审查仍在进行 |

## 本机复验

从仓库根目录在新环境安装 `.[inference]`，将 BIMO_TEST_ASSETS 设为模型快照目录的绝对路径。确认 `python -m pip show bimo-ink` 显示 0.1.0，且 `bimo --version` 和 `python -m bimo --version` 输出一致。旧版安装包也使用 `bimo` 作为导入名，升级时请新建环境，避免文件相互覆盖。额外的浏览器集成需要 Chrome 和 Node.js 20 或更高版本。不要把结果写入 Git 跟踪目录。

```sh
python -m unittest discover -s tests -v
python training/check.py
python -m bimo --assets "$BIMO_TEST_ASSETS" verify
cd js
node --test tests/api.test.mjs
node tests/typecheck.mjs
node tests/cache.mjs && node tests/recovery.mjs
```

无权重时可先运行 Python 与 JS 单元测试，依赖模型文件的集成测试会跳过。类型检查需 TypeScript。通过 `--offline` 禁止 Hub 请求。校验工具只处理本地资源，SDK 别名与固定提交的关系见[下载和缓存](API.zh-CN.md#下载和缓存)。

五个资源包分别为 base、style、symbols、structure、extended。清单记录模型族 bimo-1、版本、文件摘要和依赖。结构包绑定基础包与符号包，扩展包绑定符号包。仅在可信内部环境用 `tools/export_packs.py` 重新导出，核对张量后将结果写到仓库外。

## 仍需完成

1. 发布前核对贡献署名和第三方声明。在新环境复验 [PyPI](https://pypi.org/project/bimo-ink/) 和 [npm](https://www.npmjs.com/package/@barium3/bimo) 的安装命令，并保持两份部署指南同步。
2. 按[清单](../THIRD_PARTY.zh-CN.md)逐项核对 CASIA 衍生物、默认风格、拆字和笔顺、浏览器下载、预建索引和第三方声明。保留未获准项的访问限制。
3. 完成独立人工盲评、书写者关联风险复核和拟支持平台实测。当前没有 Linux、Windows、GPU、iOS 或 Android 真机验收结论。
4. 定义可分发的具体范围，再按获准版本核查历史、包清单、摘要和全新环境安装。此仓库没有自动公开任务，版本号不代表发布许可。
