"""Build and verify a local project archive; no publishing or messages.

Explicit allowlist excludes .git, environments and unrelated local files.
"""

import argparse
from datetime import datetime, timezone
import hashlib
from importlib.metadata import PackageNotFoundError, version
import json
from pathlib import Path
import platform
from zipfile import ZIP_DEFLATED, ZipFile


def build(output: Path) -> Path:
    root = Path(__file__).resolve().parents[1]
    output.mkdir(parents=True, exist_ok=True)
    directories = ("finmath", "tests", "docs", "scripts", "data",
                   "output/diagnostics", "output/btc_comparison", "output/cycle_experiments",
                   "output/spot_validation", "output/integrated_options", "output/integrated_partial", "output/option_market")
    files = [root / name for name in ("README.md", "pyproject.toml", ".gitignore", ".gitattributes")]
    allowed_suffixes = {".py", ".md", ".toml", ".csv", ".json", ".png", ".zip", ".CHECKSUM"}
    for directory in directories:
        files.extend(p for p in (root / directory).rglob("*") if p.is_file()
                     and not p.is_symlink() and "__pycache__" not in p.parts
                     and p.suffix in allowed_suffixes)
    checks = root / "output/bundle/checks.json"
    if checks.exists():
        files.append(checks)
    files = sorted(set(files))
    hashes = {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    dependencies = {}
    for package in ("numpy", "matplotlib", "setuptools"):
        try:
            dependencies[package] = version(package)
        except PackageNotFoundError:
            dependencies[package] = None
    manifest = dict(
        snapshot="finmath-project",
        status="Shared BTC simulation and option-book hedging ready; option trading and settlement ready; calibration pending",
        created_at_utc=datetime.now(timezone.utc).isoformat(),
        python=platform.python_version(), dependencies=dependencies,
        file_count=len(files), files_sha256=hashes,
        publication="Local archive only; not a GitHub commit or message to teammates",
        checks=json.loads(checks.read_text()) if checks.exists() else None,
    )
    manifest_bytes = json.dumps(manifest, indent=2, ensure_ascii=False).encode("utf-8")
    archive_path = output / "project_bundle.zip"
    prefix = "Fin_Math_Project/"
    with ZipFile(archive_path, "w", compression=ZIP_DEFLATED) as archive:
        for path in files:
            archive.write(path, prefix + str(path.relative_to(root)))
        archive.writestr(prefix + "BUNDLE_MANIFEST.json", manifest_bytes)
    with ZipFile(archive_path) as archive:
        if archive.testzip() is not None:
            raise RuntimeError("Archive integrity check failed")
        for name, expected in hashes.items():
            if hashlib.sha256(archive.read(prefix + name)).hexdigest() != expected:
                raise RuntimeError(f"Archived content mismatch: {name}")
    (output / "BUNDLE_MANIFEST.json").write_bytes(manifest_bytes)
    digest = hashlib.sha256(archive_path.read_bytes()).hexdigest()
    (output / "project_bundle.zip.sha256").write_text(f"{digest}  {archive_path.name}\n")
    print(f"Verified {len(files)} source/data/result files plus manifest")
    print(archive_path.resolve())
    return archive_path


def main():
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=root / "output/bundle")
    args = parser.parse_args()
    build(args.output)


if __name__ == "__main__":
    main()
