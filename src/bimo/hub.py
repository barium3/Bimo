"""Resolve the frozen Bimo snapshot. Only this module accesses the Hub."""
import os
from pathlib import Path
import re

from .errors import ResourceError
from .resources import FILES, FAMILY, Resources, digest, read_json


# The SDK alias does not require a corresponding Git tag. The official source is pinned to its immutable commit.
DEFAULT_REPO = "Barium3/Bimo"
TAG = "v0.1.0"
REVISION = "542d77e85394d3f308589e56c58b58c09b2003be"
MODEL_VERSION = "0.1.0"
# Trusted digest of the descriptor, which includes the five pack manifest hashes.
RELEASE_SHA256 = "a2bd1abcbcab64e4d453687b61b34d984ff35d945c515ff7d6ad96ab8fc2e9a1"
ARTIFACTS = ("bimo.json",) + tuple(
    f"{pack}/{name}" for pack, files in FILES.items() for name in ("manifest.json", *files)
)


def verify_snapshot(root):
    """Verify the exact release, including every dependency and tensor file."""
    assets = Resources(root)
    index = assets.root / "bimo.json"
    if any(not (assets.root / name).is_file() for name in ARTIFACTS):
        raise ResourceError("Incomplete Bimo snapshot. Run bimo download to complete it.",
                            code="incomplete_snapshot")
    if digest(index) != RELEASE_SHA256:
        raise ResourceError("Expected the pinned Bimo release descriptor.", code="version_mismatch")
    data = read_json(index)
    # The immutable descriptor digest above also pins its internal build string.
    # This string is independent of the Python and JavaScript package versions.
    version = data.get("version")
    if ((data.get("schema"), data.get("family")) != (1, FAMILY)
            or not isinstance(version, str)
            or not re.fullmatch(re.escape(MODEL_VERSION) + r"(?:rc[1-9][0-9]*)?", version)):
        raise ResourceError("Incompatible Bimo release.", code="version_mismatch")
    for pack in FILES:
        if digest(assets.root / pack / "manifest.json") != data["packs"][pack]:
            raise ResourceError(f"Wrong Bimo pack revision: {pack}", code="version_mismatch")
    assets.verify()
    return assets


def _client():
    try:
        from huggingface_hub import snapshot_download
        from huggingface_hub.errors import LocalEntryNotFoundError
    except ImportError as exc:
        raise ResourceError("Install the Hub extra from the private checkout or supply local assets.", code="hub_unavailable") from exc
    return snapshot_download, LocalEntryNotFoundError


def _offline(explicit):
    return explicit or any(os.getenv(key, "").strip().upper() in {"1", "TRUE", "YES", "ON"}
                           for key in ("BIMO_OFFLINE", "HF_HUB_OFFLINE"))


def download(repo_id=None, *, revision=None, cache_dir=None, local_files_only=False,
             force_download=False, token=None):
    """Get a verified Bimo snapshot, trying the local HF cache before any network call."""
    if type(local_files_only) is not bool or type(force_download) is not bool:
        raise ResourceError("local_files_only and force_download must be booleans.")
    offline = _offline(local_files_only)
    if offline and force_download:
        raise ResourceError("Force download is disabled in offline mode.", code="offline")
    if repo_id is None:
        repo_id = os.getenv("BIMO_REPO_ID") or DEFAULT_REPO
    if (not isinstance(repo_id, str) or not re.fullmatch(r"[\w-]+/[\w.-]+", repo_id)
            or ".." in repo_id or repo_id.endswith(".")):
        raise ResourceError("Specify a Hugging Face model ID (owner/Bimo) or set BIMO_REPO_ID.")
    if revision is None:
        revision = REVISION if repo_id == DEFAULT_REPO else TAG
    if not isinstance(revision, str) or (revision != TAG and not re.fullmatch(r"[0-9a-f]{40}", revision)):
        raise ResourceError(f"Use {TAG} or an immutable Hub commit.", code="version_mismatch")
    if repo_id == DEFAULT_REPO and revision not in (TAG, REVISION):
        raise ResourceError("This SDK targets the frozen Bimo commit.", code="version_mismatch")
    if repo_id == DEFAULT_REPO:
        revision = REVISION  # The official tag is an alias, including when offline.
    snapshot_download, cache_miss = _client()
    kwargs = dict(repo_id=repo_id, repo_type="model", revision=revision,
                  allow_patterns=list(ARTIFACTS), cache_dir=cache_dir, max_workers=3,
                  library_name="bimo", library_version=MODEL_VERSION)
    if not force_download:
        try:
            # Cached reads must also work after signing out. Never refresh a token here.
            cached = snapshot_download(**kwargs, local_files_only=True, token=False)
        except cache_miss:
            cached = None
        except (OSError, ValueError) as exc:
            raise ResourceError("Cannot read the Hugging Face cache.", code="cache_error") from exc
        if cached is not None:
            try:
                return verify_snapshot(cached)
            except ResourceError as exc:
                if exc.code != "incomplete_snapshot" or offline:
                    raise
    if offline:
        raise ResourceError("No complete Bimo cache. Run bimo download online first.", code="offline")
    try:
        root = snapshot_download(**kwargs, token=token, force_download=force_download)
    except Exception as exc:
        # Raw transport errors may include temporary signed URLs. Do not echo them.
        status = getattr(getattr(exc, "response", None), "status_code", None)
        if status in (401, 403, 404) or type(exc).__name__ == "LocalTokenNotFoundError":
            raise ResourceError("Check the private repository ID, revision and hf auth login.",
                                code="hub_access") from None
        raise ResourceError("Hub download failed. Check access and connectivity, then retry.",
                            code="download_failed") from None
    return verify_snapshot(Path(root))


def resolve(assets=None, **options):
    """Explicit paths always win. Missing local files never trigger a remote fallback."""
    if assets == "":
        raise ResourceError("Explicit asset path cannot be empty.")
    path = assets if assets is not None else os.getenv("BIMO_HOME") or None
    if path is not None:
        if (Path(path).expanduser() / "bimo.json").is_file():
            return verify_snapshot(path)
        return Resources(path)
    return download(**options)
