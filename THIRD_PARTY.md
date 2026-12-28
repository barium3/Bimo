# Third-party provenance and review

This inventory accompanies the source candidate. It does not grant redistribution rights. The Python archive and wheel omit model files, datasets, style coordinates and numerical libraries. The browser package includes compiled kernels and a separate demo library.

| Resource | Upstream and use | Before any distribution |
|---|---|---|
| Backbone and derived model | [CASIA-OLHWDB](https://nlpr.ia.ac.cn/databases/handwriting/Application_form.html), 1.0 and 1.1 isolated targets, additional 1.2 references, 2.0 to 2.2 text | Check the acquisition agreement, research acknowledgment and specific permissions for public downloads, derivatives, demonstrations and downstream use |
| Default coordinate | Re-encoded generated pen traces conditioned upstream on one study writer | Assess scope of consent, re-identification and permitted uses of the coordinate and generated samples separately |
| IDS data | [CJKVI](https://github.com/cjkvi/cjkvi-ids#licenses), 7,909 core and 79,658 optional entries | Check the referenced [CHISE](https://gitlab.chise.org/CHISE/ids) terms for the precise input revision, modifications, source and notice obligations |
| IDS data | [BabelStone IDS](https://babelstone.co.uk/CJK/IDS.TXT), 171 core and 10,626 optional entries | Preserve the version and file header. See the verified input below |
| IDS data | [Yi Bai IDS](https://github.com/yi-bai/ids), 17 core and 121 optional entries | Attach the matching [MIT notice](https://github.com/yi-bai/ids/blob/main/LICENSE) to any corresponding data distribution |
| Stroke categories | [GF 0023–2020](https://www.moe.gov.cn/jyb_sjzl/ziliao/A19/202103/W020210318300204215237.pdf#page=1), 8,105 entries | Review distribution of the extracted table independently of the document |
| Evaluation | Independent handwriting references and PP-OCRv6 | Keep reference prototypes, personal data and OCR weights out of the release unless independently cleared |

The provider recommends citing C.-L. Liu, F. Yin, D.-H. Wang, Q.-F. Wang, *CASIA online and offline Chinese handwriting databases*, ICDAR, 2011, pp. 37–41.

The inference extra uses [PyTorch](https://github.com/pytorch/pytorch), [NumPy](https://github.com/numpy/numpy) and [safetensors](https://github.com/huggingface/safetensors). The optional browser test uses [Playwright](https://github.com/microsoft/playwright). These dependencies are installed separately. Check the notices for the exact versions if packaging them for distribution.

## Verified inputs

[简体中文](THIRD_PARTY.zh-CN.md) · [Browser notices](https://github.com/barium3/Bimo/blob/main/js/THIRD_PARTY.md)

Reconstruction matched all 8,097 core and 90,405 extended decompositions, plus 8,105 stroke codes from the local extraction. These counts measure selected sources and may overlap in upstream authorship. Public availability of a source does not by itself resolve distribution of a derived pack.

| Input | SHA-256 of input bytes |
|---|---|
| [CJKVI ids.txt](https://github.com/cjkvi/cjkvi-ids/blob/86b4d16159f0079437870408f0ca186e529015db/ids.txt) | `bfc70a8c09f9f5616ebf0543bd6681e67314e9f7ae2307e5ae8c6f15bdc5c6a6` |
| Andrew West, BabelStone IDS dated 2025-06-27 | `4f97d62f2c512b42e83ee4daacd42a38982df866a8bc7bb660e3c855f1d8c98a` |
| [Yi Bai ids_lv1.txt](https://github.com/yi-bai/ids/blob/2f5edf58fe49e4a0dcaba73097756c5f0172da07/ids_lv1.txt) | `7bd8a7c5908e027645bc688e37c8e14ebb61139eed8b4ece3e93fe37b8c756a0` |
| Local GF stroke extraction, before pack conversion | `95b4c32428ca10e62ffe50f23ba7d1a0fcc8ffe4c752d82035635329c737c443` |

The CJKVI and Yi Bai input bytes matched upstream. CJKVI points to the [CHISE terms](https://gitlab.chise.org/CHISE/ids/-/blob/0b45762b5728783fc2bc58a1e3c57ba0a7c5fcfc/README.md#license), which describe GPL version 2 or later. Resolve applicability to the exact data revision and the transformed tables, credits, changes, license text and corresponding source before distribution. Review the derived projection independently. The BabelStone file header permits personal and commercial use without attribution. Retain the header and provenance. The [included Yi Bai notice](notices/Yi-Bai.txt) matches upstream. Carry it with relevant resource distributions, including standalone exports.

The CASIA academic terms cover sample use, research-group scope, acknowledgment and commercial arrangements. The review found no explicit clearance for public weights, downstream derivatives, browser downloads or the single-writer-derived coordinate. Check the acquisition agreement, consent and any supplemental permission before release. Keep access private during review. The Hub extra installs [huggingface_hub](https://github.com/huggingface/huggingface_hub) separately. Browser demos contain a separately licensed p5.js distribution.
