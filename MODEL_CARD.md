# Bimo 0.1.0

[简体中文](MODEL_CARD.zh-CN.md)

Bimo generates pen trajectories for Chinese handwriting. It supports independent glyphs, experimental component composition, continuous writing and partial completion. [Python and browser code](README.md) use the [MIT License](LICENSE). Inference resources are hosted on [Hugging Face](https://huggingface.co/Barium3/Bimo).

## Architecture and inputs

The frozen backbone has 13,138,972 parameters and 3,961 input symbols, including 3,876 Han characters. Its glyph plan consists of 12 slots of width 320. The autoregressive decoder predicts pen state and movement. Runtime style conditioning uses a 128-dimensional coordinate during planning and generation. The model contains a learned training-time condition. The user-facing preset list contains only one externally supplied default coordinate.

The shared structure planner adds 98,424 trained parameters and a fixed 12-value buffer. It was fitted after freezing the backbone using planning supervision for 3,876 native Han labels and movement supervision from 3,845 of the backbone's own untruncated samples. The component index is reconstructed from native plans and symbolic features. No bank of separately fitted target character embeddings is used.

- Native requests use a vocabulary row.
- A named missing character uses an IDS decomposition and five-category stroke information. The supplied study table contains 8,105 characters, including 3,870 in the native vocabulary and 4,235 missing from it.
- A formula such as `⿰氵木` specifies parts without requiring the name of the resulting character. It uses learned structure processing and component evidence. Shorthand such as `沐⿰` first looks up a known decomposition. Reassembling a native training character does not establish generalization to an unseen character.
- The optional extended catalogue supplies another 90,405 decomposition records. The number of entries is a lookup statistic.

The original backbone was trained from scratch on isolated and continuous CASIA-OLHWDB handwriting with writer-disjoint development splits. The single style coordinate was encoded from generated handwriting whose upstream conditioning used reference handwriting from a single study writer. The preset, weights and symbolic tables are withheld from the source tree. See [training notes](docs/TRAINING.md) and [data provenance](THIRD_PARTY.md).

## Evaluation

Historical paired evaluation at the frozen default coordinate, with single-glyph decoding. A hit requires a nonempty trace, a normal stop and correct first choices from both an independent handwriting retrieval metric and image OCR. Capped samples count as failures.

| Input | Hits | Hit rate | Capped |
|---|---:|---:|---:|
| Native | 436 / 512 | 85.2% | 3 |
| Named missing | 115 / 512 | 22.5% | 17 |
| Component expression | 68 / 128 | 53.1% | 2 |

The native labels were included when fitting the planner. The missing-character sample was drawn from 3,169 labels with handwriting metric coverage. The third row reuses 64 simple binary decompositions from each of the first two samples. There are 1,024 unique labels. The rows do not establish a ranking between APIs. Automatic recognition is sensitive to writing style. No full-catalogue human legibility claim follows from these numbers.

The port was checked for equality of traces and stop flags with the frozen build in a matched CPU environment. See [verification](docs/RELEASE.md). Reproducing these outputs and measuring recognition are different tests.

## Bimo page layout

Bimo retains the frozen backbone, planner, style and symbol packs. No parameters were fitted for this update. The optional layout layer positions and scales existing glyphs on a canvas after decoding. It preserves raw model coordinates for continuation. Layout can correct spacing and line breaks. It cannot restore missing strokes, turn a truncated output into a completed glyph or improve the underlying recognition measurements.

## Continuous writing and completion

These inference changes use the same frozen parameters as independent writing. On one CPU installation, 267 native glyph positions across three style coordinates matched the original stream decoder for coordinates, lifts, row indices, number of supplied points and cap flags. This includes complete, partial and translated multi-line inputs.

A local diagnostic used 32 native and 32 non-native targets from the existing evaluation set plus explicit formulas for eight of those non-native targets. Four style coordinates gave 288 positions in mixed runs. Of these, 28 reached the point limit. In a separate 864 single-glyph continuations from held-out handwriting at 25%, 50% and 75% of the points, all supplied points were retained, 810 cases added motion and stopped normally, 51 hit the limit and 3 added no motion. These repeated cases are not independent tests of generalization. The short mixed runs and a separate 100-character passage showed strong sensitivity to style. On the latter the four cap counts were 24, 8, 0 and 2. These samples do not establish human readability or production readiness.

## Use and limitations

Best suited to local experimentation, handwriting research, animation of pen paths and component exploration. Page writing uses the frozen stream attention, previous glyph state, geometry, native lookahead and predicted placement. Unknown and explicitly composed next glyphs have zero text lookahead. The structure planner supplies their slots at the current step. A supplied prefix is consumed point by point, with all original points retained. No pressure or physical timing is inferred. Outputs can omit strokes, stop at the 550-point limit, or resemble another character. Changing styles, numeric runtime or batch boundaries can affect greedy decoding. Do not rely on this model to authenticate handwriting, reproduce signatures, impersonate a writer or produce authoritative stroke-order guidance.

Trajectory exports retain any supplied prefix, even without metadata. Avoid publishing identifiable reference material or style coordinates without permission. Check memorization and writer association before any public release. The [model files](https://huggingface.co/Barium3/Bimo) are available for local inference. Bimo provides no hosted inference service or telemetry.
