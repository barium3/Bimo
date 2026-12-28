# Research and training notes

[简体中文](TRAINING.zh-CN.md)

The inference package does not import the scripts in `training/`. They are separate research entry points in the source distribution. This candidate includes a reference optimization path and forward checks. It does not include the acquisition, alignment and filtering pipeline from raw private records, an accelerator-specific historical execution engine, or the original dataset. Full training reproduction has not been certified.

## Rehearsal without any study data

Install the inference extra and run `python training/check.py`. It constructs temporary geometric records, exercises sequence windows, evaluates 15 input settings and both structure objectives, and performs no optimizer steps. It does not demonstrate model quality.

## Backbone

The archived experiment trained a joint model from scratch for 80 passes and selected the checkpoint at the end of pass 70. Examples were split by writer. The isolated reference pool could include labels outside the target set. Continuous targets were automatically aligned to character boundaries. The sampler forms windows of up to 128 glyphs and mixes learned conditioning with eight same-writer references whose labels differ from target labels.

The reference script expects a user-provided, rights-cleared directory. Use a single ordered `classes.json` array and, for each prefix train and val, supply the following prepared arrays.

| File suffix | Contents |
|---|---|
| _meta.npy | Integer rows [run, line, vocabulary index, point count]. Contiguous positive run IDs first, followed by isolated glyphs with run and line equal to −1 |
| _ink.npy | Concatenated unscaled [x, y, pen_start] points. Every glyph begins with 1. The loader uses a scale of 128 |
| _style.npz | group per target, plus label and length per reference. Use contiguous zero-based group IDs and 256 references per group |
| _ref.npy | Concatenated reference points in the same format |

Provide both isolated examples and runs long enough for validation windows. Include separate writers for mismatched-reference evaluation, enough non-target reference labels, multi-line 128-character windows, and eight-character windows both within and across lines. See the synthetic shape fixture in `training/check.py`. Split writers before preparation, prevent target-reference overlap, and verify line and stroke alignment. Keep archives and intermediate files outside the repository.

`python training/base.py --data PREPARED --run NEW_RUN --device cpu --epochs 80` starts a **new** training run, not a verification command. Only resume trusted checkpoints made by this script. The CPU path is intended for development. A full run requires a suitable compute budget.

## Structure planner

`python training/structure.py --assets ASSETS --run NEW_RUN` fits a new planner while freezing the supplied backbone. It uses native Han labels in vocabulary order, symbolic features, leave-one-out supervision and a regularized linear reconstruction with ridge 0.48. The first 24 epochs target planning features. Two more epochs use the frozen decoder with native synthetic trajectories. The optional teacher cache is an NPZ of chars, ink, off and cap for the exact vocabulary. Without it, the script computes native trajectories locally. Regeneration on different runtimes or batches may yield different greedy trajectories.

The reference scripts write new research artifacts, not distribution approvals. Only use your own or appropriately licensed materials. Do not package input samples, optimizer checkpoints, private traces or reference pools. Deployment uses separate, validated packs as described in [release notes](RELEASE.md).

## Experimental access to the frozen planner

Run [the slots example](../examples/slots.py) with the base and style packs installed. It uses the low-level `bimo.model` modules directly under inference mode. It reads the 12 × 320 slots for one native glyph, the context features and the independent decoder output. These research modules can change between candidates. Use `Bimo.write` for application code.
