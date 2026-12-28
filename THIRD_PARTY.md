# Third-party provenance and review

This inventory accompanies the source candidate. It does not grant redistribution rights. No third-party dataset, checkpoint, inference library binary, style coordinate or font is embedded in the source archive or Python wheel.

| Resource | Upstream and use | Before any distribution |
|---|---|---|
| Backbone and derived model | [CASIA-OLHWDB](https://nlpr.ia.ac.cn/databases/handwriting/Application_form.html), 1.0 and 1.1 isolated targets, additional 1.2 references, 2.0 to 2.2 text | Check the acquisition agreement, research acknowledgment and specific permissions for public downloads, derivatives, demonstrations and downstream use |
| Default coordinate | Re-encoded generated pen traces conditioned upstream on one study writer | Assess scope of consent, re-identification and permitted uses of the coordinate and generated samples separately |
| IDS data | [CJKVI](https://github.com/cjkvi/cjkvi-ids#licenses), 7,909 core and 79,658 optional entries | Check the referenced [CHISE](https://gitlab.chise.org/CHISE/ids) terms for the precise input revision, modifications, source and notice obligations |
| IDS data | [BabelStone IDS](https://babelstone.co.uk/CJK/IDS.TXT), 171 core and 10,626 optional entries | Preserve the version and file header. Confirm the version used for the build |
| IDS data | [Yi Bai IDS](https://github.com/yi-bai/ids), 17 core and 121 optional entries | Attach the matching [MIT notice](https://github.com/yi-bai/ids/blob/main/LICENSE) to any corresponding data distribution |
| Stroke categories | [GF 0023–2020](https://www.moe.gov.cn/jyb_sjzl/ziliao/A19/202103/W020210318300204215237.pdf#page=1), 8,105 entries | Review distribution of the extracted table independently of the document |
| Evaluation | Independent handwriting references and PP-OCRv6 | Keep reference prototypes, personal data and OCR weights out of the release unless independently cleared |

The provider recommends citing C.-L. Liu, F. Yin, D.-H. Wang, Q.-F. Wang, *CASIA online and offline Chinese handwriting databases*, ICDAR, 2011, pp. 37–41.

The inference extra uses [PyTorch](https://github.com/pytorch/pytorch), [NumPy](https://github.com/numpy/numpy) and [safetensors](https://github.com/huggingface/safetensors). The optional browser test uses [Playwright](https://github.com/microsoft/playwright). These dependencies are installed separately. Check the notices for the exact versions if packaging them for distribution.
