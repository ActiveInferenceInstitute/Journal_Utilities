"""Release-hosted asset bundles: manifests, deterministic tarballs, verification.

Generated corpora are kept out of git and published as one tarball per GitHub
release (a release holds at most 1,000 *assets*, so bundling members also dodges
that limit).  Two tracked TSV files describe each release:

``release-manifest-<date>.tsv``
    ``asset  bytes  sha256  path`` — one row per bundle in the release.  The
    digest is the SHA-256 of the downloaded asset; ``path`` is the repository
    directory the bundle unpacks into.

``release-inventory-<date>.tsv``
    ``asset  bytes  sha256  path`` — one row per *member* file.  ``asset`` names
    the bundle that carries it, ``bytes``/``sha256`` describe the member, and
    ``path`` is its repository-relative destination.

A Journal raw-layer manifest adds a leading ``layer`` column:
``layer  asset  bytes  sha256  path``.  It is the inventory for several bundles
(one layer per release asset) and doubles as the layer -> asset mapping.

Bundles are deterministic: members are sorted, tar metadata is fixed
(mode 0644, uid/gid 0, mtime 0) and gzip is written with mtime 0, so rebuilding
the same corpus produces the same bytes and digest.
"""

from __future__ import annotations

import gzip
import hashlib
import re
import shutil
import tarfile
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

RELEASE_HEADER: tuple[str, ...] = ("asset", "bytes", "sha256", "path")
LAYER_HEADER: tuple[str, ...] = ("layer", "asset", "bytes", "sha256", "path")
SHA256_PATTERN = re.compile(r"[0-9a-f]{64}")
_CHUNK = 1024 * 1024
_RETRIES = 3
_TIMEOUT = 120
FETCH_SCRIPT = "scripts/fetch_release_assets.sh"


@dataclass(frozen=True)
class ManifestRow:
    """One row of a release manifest, inventory, or layer manifest."""

    asset: str
    size: int
    sha256: str
    path: str
    layer: str | None = None


@dataclass
class VerificationReport:
    """Outcome of checking a set of inventory rows against a tree."""

    present: int = 0
    missing: list[ManifestRow] = field(default_factory=list)
    mismatched: list[tuple[ManifestRow, str]] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        """True when every row is present and digest-correct."""
        return not self.missing and not self.mismatched

    def merge(self, other: VerificationReport) -> None:
        """Fold another report into this one."""
        self.present += other.present
        self.missing.extend(other.missing)
        self.mismatched.extend(other.mismatched)

    def summary(
        self,
        *,
        subject: str = "release-hosted file",
        fetch_hint: str | None = None,
    ) -> str:
        """Render a short, actionable report (no traceback)."""
        if self.ok:
            return f"{self.present} {subject}(s) present and sha256-verified"
        lines: list[str] = []
        if self.missing:
            lines.append(f"{len(self.missing)} {subject}(s) missing:")
            lines.extend(f"  {row.path}" for row in self.missing[:10])
            if len(self.missing) > 10:
                lines.append(f"  ... and {len(self.missing) - 10} more")
        if self.mismatched:
            lines.append(f"{len(self.mismatched)} {subject}(s) failed verification:")
            lines.extend(f"  {row.path}: {problem}" for row, problem in self.mismatched[:10])
            if len(self.mismatched) > 10:
                lines.append(f"  ... and {len(self.mismatched) - 10} more")
        if fetch_hint:
            lines.append(f"fetch them with: {fetch_hint}")
        return "\n".join(lines)


def sha256_file(path: Path) -> str:
    """Stream a file through SHA-256."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(_CHUNK):
            digest.update(chunk)
    return digest.hexdigest()


def read_manifest(path: Path, *, layers: bool | None = None) -> list[ManifestRow]:
    """Read a release manifest, inventory, or layer manifest.

    ``layers`` is inferred from the header when omitted.
    """
    lines = path.read_text(encoding="utf-8").splitlines()
    if not lines:
        raise ValueError(f"{path}: empty manifest")
    header = tuple(lines[0].split("\t"))
    if layers is None:
        layers = header == LAYER_HEADER
    expected = LAYER_HEADER if layers else RELEASE_HEADER
    if header != expected:
        raise ValueError(f"{path}: header {header!r}, expected {expected!r}")
    rows: list[ManifestRow] = []
    for number, line in enumerate(lines[1:], start=2):
        if not line.strip():
            continue
        parts = line.split("\t")
        if len(parts) != len(expected):
            raise ValueError(f"{path}:{number}: expected {len(expected)} columns, got {len(parts)}")
        layer: str | None = None
        if layers:
            layer, asset, size_text, sha, dest = parts
        else:
            asset, size_text, sha, dest = parts
        try:
            size = int(size_text)
        except ValueError as exc:
            raise ValueError(f"{path}:{number}: bytes {size_text!r} is not an integer") from exc
        if size < 0:
            raise ValueError(f"{path}:{number}: negative size")
        if not SHA256_PATTERN.fullmatch(sha):
            raise ValueError(f"{path}:{number}: sha256 {sha!r} is not 64 lowercase hex digits")
        for value, label in ((asset, "asset"), (dest, "path"), (layer, "layer")):
            if value is None:
                continue
            if not value or "\t" in value or "\n" in value or "\r" in value:
                raise ValueError(f"{path}:{number}: invalid {label} {value!r}")
        rows.append(ManifestRow(asset=asset, size=size, sha256=sha, path=dest, layer=layer))
    return rows


def write_manifest(
    path: Path,
    rows: Iterable[ManifestRow],
    *,
    layers: bool = False,
) -> None:
    """Write a deterministic manifest (sorted rows, LF line endings)."""
    ordered = sorted(rows, key=lambda row: (row.layer or "", row.asset, row.path))
    lines = ["\t".join(LAYER_HEADER if layers else RELEASE_HEADER)]
    for row in ordered:
        fields = [row.asset, str(row.size), row.sha256, row.path]
        if layers:
            fields.insert(0, row.layer or "")
        lines.append("\t".join(fields))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def member_name(dest_root: str, path: str) -> str:
    """Return the bundle member name for a repository-relative *path*."""
    root = PurePosixPath(dest_root)
    candidate = PurePosixPath(path)
    if root == PurePosixPath("."):
        relative = candidate
    else:
        try:
            relative = candidate.relative_to(root)
        except ValueError as exc:
            raise ValueError(f"path {path!r} is outside destination root {dest_root!r}") from exc
    if relative.is_absolute() or not relative.parts or ".." in relative.parts:
        raise ValueError(f"unsafe bundle member name for {path!r}")
    return relative.as_posix()


def _check_safe_path(path: str) -> PurePosixPath:
    candidate = PurePosixPath(path)
    if candidate.is_absolute() or not candidate.parts or ".." in candidate.parts:
        raise ValueError(f"unsafe repository path {path!r}")
    return candidate


def build_bundle(
    root: Path,
    rows: Sequence[ManifestRow],
    *,
    dest_root: str,
    output: Path,
) -> ManifestRow:
    """Write a deterministic ``.tar.gz`` and return its release-manifest row."""
    if not rows:
        raise ValueError("cannot build an empty bundle")
    entries: list[tuple[str, ManifestRow]] = []
    seen: set[str] = set()
    for row in rows:
        member = member_name(dest_root, row.path)
        if member in seen:
            raise ValueError(f"duplicate bundle member {member}")
        seen.add(member)
        entries.append((member, row))
    entries.sort(key=lambda entry: entry[0])

    output.parent.mkdir(parents=True, exist_ok=True)
    with (
        output.open("wb") as raw,
        gzip.GzipFile(filename="", mode="wb", fileobj=raw, compresslevel=9, mtime=0) as gzipped,
        tarfile.open(
            fileobj=gzipped,
            mode="w",
            format=tarfile.GNU_FORMAT,
            encoding="utf-8",
        ) as archive,
    ):
        for member, row in entries:
            source = root / row.path
            with source.open("rb") as handle:
                info = tarfile.TarInfo(member)
                info.size = source.stat().st_size
                info.mtime = 0
                info.mode = 0o644
                info.uid = 0
                info.gid = 0
                info.uname = ""
                info.gname = ""
                archive.addfile(info, handle)
    return ManifestRow(
        asset=output.name,
        size=output.stat().st_size,
        sha256=sha256_file(output),
        path=dest_root,
    )


def extract_bundle(
    bundle: Path,
    root: Path,
    rows: Sequence[ManifestRow],
    *,
    dest_root: str,
    allow_extra: bool = False,
) -> int:
    """Extract *bundle* into *root*, verifying every member digest.

    Members are written next to their destination as ``.part`` and only
    replaced after size and SHA-256 match.  Returns the number of files
    extracted.
    """
    expected = {member_name(dest_root, row.path): row for row in rows}
    if len(expected) != len(rows):
        raise ValueError("duplicate destination paths in inventory")
    seen: set[str] = set()
    with tarfile.open(bundle, "r:gz") as archive:
        for member in archive:
            if not member.isfile():
                continue
            if member.name not in expected:
                if allow_extra:
                    continue
                raise ValueError(f"{bundle}: unexpected member {member.name!r}")
            row = expected[member.name]
            destination = root / _check_safe_path(row.path)
            destination.parent.mkdir(parents=True, exist_ok=True)
            partial = destination.with_name(destination.name + ".part")
            source = archive.extractfile(member)
            if source is None:  # pragma: no cover - tarfile guarantees it for regular files
                raise ValueError(f"{bundle}: cannot read member {member.name!r}")
            digest = hashlib.sha256()
            size = 0
            with source, partial.open("wb") as handle:
                while chunk := source.read(_CHUNK):
                    digest.update(chunk)
                    size += len(chunk)
                    handle.write(chunk)
            if size != row.size or digest.hexdigest() != row.sha256:
                partial.unlink(missing_ok=True)
                raise ValueError(
                    f"{bundle}: member {member.name!r} failed verification "
                    f"({size} bytes, sha256 {digest.hexdigest()})"
                )
            partial.replace(destination)
            seen.add(member.name)
    missing = sorted(set(expected) - seen)
    if missing:
        raise ValueError(f"{bundle}: missing members {missing[:5]}")
    return len(seen)


def verify_rows(root: Path, rows: Sequence[ManifestRow]) -> VerificationReport:
    """Check every row exists under *root* with the recorded size and digest."""
    report = VerificationReport()
    for row in rows:
        try:
            path = root / _check_safe_path(row.path)
        except ValueError as exc:
            report.mismatched.append((row, str(exc)))
            continue
        if not path.is_file():
            report.missing.append(row)
            continue
        if path.stat().st_size != row.size:
            report.mismatched.append(
                (row, f"size {path.stat().st_size}, expected {row.size}")
            )
            continue
        digest = sha256_file(path)
        if digest != row.sha256:
            report.mismatched.append((row, f"sha256 {digest}, expected {row.sha256}"))
            continue
        report.present += 1
    return report


def inventory_assets(rows: Sequence[ManifestRow]) -> dict[str, list[ManifestRow]]:
    """Group inventory rows by the release asset that carries them."""
    grouped: dict[str, list[ManifestRow]] = {}
    for row in rows:
        grouped.setdefault(row.asset, []).append(row)
    return grouped


def _download(url: str, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    partial = destination.with_name(destination.name + ".part")
    last_error: Exception | None = None
    for _ in range(_RETRIES):
        try:
            with urllib.request.urlopen(url, timeout=_TIMEOUT) as response:
                with partial.open("wb") as handle:
                    shutil.copyfileobj(response, handle, _CHUNK)
            partial.replace(destination)
            return
        except (OSError, urllib.error.URLError) as exc:
            last_error = exc
            partial.unlink(missing_ok=True)
    raise ValueError(f"could not download {url}: {last_error}")


def _fetch_asset(source: str, destination: Path) -> None:
    if source.startswith(("http://", "https://", "file://")):
        _download(source, destination)
        return
    local = Path(source)
    if not local.is_file():
        raise ValueError(f"release asset not found: {local}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(local, destination)


def fetch_release(
    *,
    root: Path,
    release_manifest: Path,
    inventory: Path,
    tag: str,
    release_base: str,
    cache_dir: Path | None = None,
    pattern: str | None = None,
    keep: bool = False,
) -> VerificationReport:
    """Download, verify, and extract a release's bundles into *root*.

    Files already present with the right digest are skipped.  ``pattern`` is a
    Python regular expression matched against inventory paths, so a caller can
    restore only the members it needs.
    """
    assets = read_manifest(release_manifest)
    members = read_manifest(inventory)
    matcher = re.compile(pattern) if pattern else None
    selected: dict[str, list[ManifestRow]] = {}
    for row in members:
        if matcher is None or matcher.search(row.path):
            selected.setdefault(row.asset, []).append(row)
    cache_root = cache_dir or (root / "data" / "output" / ".release-cache" / tag)
    report = VerificationReport()
    for asset_row in assets:
        wanted = selected.get(asset_row.asset)
        if not wanted:
            continue
        current = verify_rows(root, wanted)
        if current.ok:
            report.merge(current)
            continue
        cached = cache_root / asset_row.asset
        if cached.is_file() and sha256_file(cached) != asset_row.sha256:
            cached.unlink()
        if not cached.is_file():
            source = f"{release_base.rstrip('/')}/{urllib.parse.quote(tag)}/{asset_row.asset}"
            _fetch_asset(source, cached)
            digest = sha256_file(cached)
            if digest != asset_row.sha256:
                cached.unlink(missing_ok=True)
                raise ValueError(
                    f"{asset_row.asset}: sha256 {digest}, expected {asset_row.sha256}"
                )
        extract_bundle(
            cached,
            root,
            wanted,
            dest_root=asset_row.path,
            allow_extra=matcher is not None,
        )
        report.merge(verify_rows(root, wanted))
        if not keep:
            cached.unlink(missing_ok=True)
    return report


def fetch_hint(
    *,
    manifest: Path,
    inventory: Path,
    tag: str,
    release_base: str,
    root: Path,
) -> str:
    """Command line that restores the files described by a manifest pair."""
    return (
        "python scripts/release_assets.py fetch "
        f"--root {root} --manifest {manifest} --inventory {inventory} "
        f"--tag {tag} --release-base {release_base}"
    )


def release_inventory(root: Path, output_dir: str = "data/output") -> dict[str, ManifestRow]:
    """Map every release-listed path to its inventory row."""
    listed: dict[str, ManifestRow] = {}
    directory = root / output_dir
    for inventory in sorted(directory.glob("release-inventory-*.tsv")):
        for row in read_manifest(inventory):
            listed[row.path] = row
    return listed


def missing_release_inputs(root: Path, paths: Iterable[str]) -> list[ManifestRow]:
    """Rows among *paths* that are release-hosted but absent from the tree."""
    listed = release_inventory(root)
    return [
        listed[path]
        for path in paths
        if path in listed and not (root / _check_safe_path(path)).is_file()
    ]
