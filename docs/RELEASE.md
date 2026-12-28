# Bimo 0.1.0 release checks

[简体中文](RELEASE.zh-CN.md) · [Rights register](../THIRD_PARTY.md)

The [MIT License](../LICENSE) covers the original software. The source is on [GitHub](https://github.com/barium3/Bimo). Both clients use the same frozen model revision on [Hugging Face](https://huggingface.co/Barium3/Bimo). There is no publishing or automatic upload job. Use HF_HUB_OFFLINE=1 with a verified cache or set BIMO_HOME to the local assets for disconnected runs.

## Environment

Reference CPU tests used macOS arm64, Python 3.12.16, PyTorch 2.16.0, NumPy 2.5.5 and safetensors 0.8.0. Set one CPU thread and preserve input batches for strict regression. A second environment used PyTorch 2.7.1. The port matched the legacy engine on the same runtime. Between runtimes all 1,152 primary samples preserved point counts, pen-start sequences and cap flags. In 1,150 cases the maximum absolute coordinate difference was under 0.0001. Coordinates did not match bit for bit between versions. No Linux, Windows or GPU validation is claimed.

## Pack contract

A root contains separate base, style, symbols, structure and extended directories. Each pack contains a manifest.json with schema 1, family bimo-1, the pack name, file SHA-256 values, and required manifest hashes. The structure pack binds the exact base and symbols revisions. Extended binds the symbols revision. Install only the required folders. The code does not require a checksum of its own source tree.

The loader checks resources on first use and caches up to two style-conditioned component indices per writer. To check all installed resources, run `python -m bimo --assets ASSETS verify`. A local checksum detects corruption. Verify distribution hashes through an independent trusted channel before loading any new artifact.

For a trusted internal input set only, `python tools/export_packs.py SOURCE NEW_OUTPUT` reads e70.pt, planner.pt, classes.json, presets.json, symbols.json and extra_ids.json from the source directory. It uses weights-only checkpoint loading, selects only the two model states, and checks each tensor after safetensors conversion. No public inference call accepts pickled models. Keep conversion inputs and destination outside this checkout.

## Rehearsal

Install `.[inference]` from this checkout in a fresh virtual environment for the integration run. Check that `python -m pip show bimo-ink` reports version 0.1.0 and that `bimo --version` matches `python -m bimo --version`.

```sh
python -m unittest discover -s tests -v
export BIMO_TEST_ASSETS=/path/to/local/assets
python -m unittest discover -s tests -v
python training/check.py
```

The first suite can run without any inference dependencies. The integration suite requires all five packs and tests missing packs by constructing temporary subsets. Test output contains generated traces, so write it outside the repository.

## Before distribution

- [x] Include the MIT text in the Python and JavaScript packages and set both license identifiers to MIT.
- [ ] Verify contributor attribution and retain all required upstream notices in the final artifacts.
- [ ] Resolve the rights of each data source, export, style coordinate, sample and model derivative. Keep uncleared items internal. Attach actual notices where required.
- [ ] Complete memorization, writer-association and human readability review. Record failures and dataset limitations.
- [ ] Check target operating systems and package naming. Verify a blank-environment installation against the final public artifacts.
- [ ] Build from a clean tagged revision, check repository history and package contents, then record external archive hashes. Do not ship browser test outputs, private caches, research ZIPs or server operations files.
- [ ] Check the intended distribution scope. Full training reproducibility requires separate validation with authorized source data.

## Integration checks

The Python and browser SDKs share the same frozen model. Re-export verified 220 backbone and 12 planner tensors. Five packs matched byte for byte. The four Wasm kernels rebuilt identically. Updating the default projection header preserved its numerical payload. No training took place.

On macOS arm64, integration tests covered the Python and local HTTP APIs, the typed browser package, Chrome storage recovery and offline restart, simulated touch and desktop WKWebView. Use an absolute BIMO_TEST_ASSETS path and run `node --test tests/api.test.mjs`, `node tests/typecheck.mjs` and `npm run test:browser` from the Git checkout's js directory. TypeScript and Chrome are separate prerequisites. Device checks for iOS and Android remain open.

The browser output matched the preceding implementation byte for byte in 406 main and 79 page batches. Against frozen Python references, 8,194 of 8,196 vocabulary units matched stroke starts, caps and metadata with maximum coordinate error below 0.001. This covers 3,961 native units and 4,235 missing Han labels. The known batch exceptions are 蛇 and 䦃. All 370 page positions passed. Of the 8,105 standard Han labels, 133 reached the 550-point limit. See [the evaluation limits](../MODEL_CARD.md).

The default output for 3,876 native Han labels was screened against 3,000,178 same-label pairs across training, validation and both reference pools. No pair matched point count and all stroke starts with every coordinate within 1/128 after origin alignment and scaling. Other styles, transformed copies, passage overlap and writer association require further review. This screen cannot establish consent, anonymity or legibility.

Both package manifests block registry uploads. Before publishing packages, verify the PyPI name `bimo-ink` and npm scope `@barium3`. After publication, test both installation commands in clean environments and update the GitHub and Hugging Face guides. For upgrades from older builds, use a fresh environment to avoid overlapping files in the `bimo` import package.
