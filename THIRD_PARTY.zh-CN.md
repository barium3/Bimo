# 来源与授权核查

[English](THIRD_PARTY.md) · [MIT 许可证](LICENSE) · [发布检查](docs/RELEASE.zh-CN.md)

MIT 许可证适用于 Bimo 的自研软件与配套文档。第三方文件保留各自的许可和声明。

本次按实际选入的条目统计。重建的 8,097 条基础拆分、90,405 条扩展拆分及 8,105 条笔顺与冻结资源逐项一致。上游来源可能重叠。核对文件和条款后仍须按取得资料时适用的协议确认权利。

| 对象 | 已有证据 | 公开前需解决 |
|---|---|---|
| 基础模型与共享规划器 | [CASIA-OLHWDB 使用条件](https://nlpr.ia.ac.cn/databases/handwriting/Application_form.html)涉及研究组范围、学术研究使用、样本权属、致谢和商业授权。历史训练含 1.0、1.1 单字目标，参考池另含 1.2，连续笔迹来自 2.0 至 2.2 | 核对原协议及附加条款对两份权重、预建索引、样例、浏览器下载和下游用途的适用范围 |
| 默认风格 | 从生成笔迹再编码。上游使用一名研究书写者的范字 | 分别确认向量、样张和导出分享的用途。完成关联风险和同意范围评估。不得公开身份映射 |
| [CJKVI ids.txt](https://github.com/cjkvi/cjkvi-ids/tree/86b4d16159f0079437870408f0ca186e529015db#licenses) | 基础 7,909，扩展 79,658。上游指向 [CHISE](https://gitlab.chise.org/CHISE/ids/-/blob/0b45762b5728783fc2bc58a1e3c57ba0a7c5fcfc/README.md#license)，项目说明为 GPL v2 或后续版本 | 核对原始输入适用版本、上游署名、修改记录、许可文本、对应源码和转换流程。分别判断提取表和派生索引的义务 |
| [BabelStone IDS](https://babelstone.co.uk/CJK/IDS.TXT) | 基础 171，扩展 10,626。Andrew West 的 2025-06-27 文件头允许个人和商业使用，未要求署名 | 保留所用版本、原始声明和输入摘要，核对混合来源 |
| [Yi Bai ids_lv1](https://github.com/yi-bai/ids/blob/2f5edf58fe49e4a0dcaba73097756c5f0172da07/ids_lv1.txt) | 基础 17，扩展 121。与上游文件、[MIT 声明](https://huggingface.co/Barium3/Bimo/blob/main/NOTICE-Yi-Bai.txt)一致 | 分发相应资源时随附声明，单独分发的缓存和导出目录也需核对 |
| [GF 0023—2020](https://www.moe.gov.cn/jyb_sjzl/ziliao/A19/202103/W020210318300204215237.pdf#page=1) | 8,105 条五类笔画编码，已与本地提取表核对 | 单独确认提取、改编和成表再分发范围 |
| 评测 | 独立检索参考和 PP-OCRv6 | 参考样本、原型和 OCR 权重不随包分发 |
| 浏览器 | 两份示例共享 p5.js 1.11.3，JS 和 LGPL 2.1 许可与官方包逐字节一致。四个 Wasm 由仓库内 C 源码编译 | 保留声明，落实相应源码提供方式，见 [JS 清单](https://github.com/barium3/Bimo/blob/main/js/THIRD_PARTY.md) |

CASIA 推荐引用 C.-L. Liu、F. Yin、D.-H. Wang、Q.-F. Wang，*CASIA online and offline Chinese handwriting databases*，ICDAR 2011，第 37–41 页。

Python 的 PyTorch、NumPy、safetensors、huggingface_hub 与可选 Playwright、浏览器、Node.js、TypeScript 均外部安装。若未来捆绑依赖，需要按实际版本另行核查。原始文件 SHA-256 见[英文清单](THIRD_PARTY.md#verified-inputs)。
