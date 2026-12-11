"""Write the published SDK version and SHA-256 into the xmake package repository."""

import argparse
import os
import pathlib
import re
import subprocess

from check_update import VERSION


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", type=pathlib.Path, required=True, help="Checked-out xmake-repo directory")
    parser.add_argument("--version", default=os.environ.get("SDK_VERSION", ""))
    parser.add_argument("--sha256", default=os.environ.get("SDK_SHA256", ""))
    parser.add_argument("--commit", action="store_true", help="Commit and push the updated version list")
    args = parser.parse_args()
    if not VERSION.fullmatch(args.version) or not re.fullmatch(r"[a-f0-9]{64}", args.sha256):
        parser.error("Expected an X.Y.Z SDK version and its SHA-256 checksum")
    root = args.repository.resolve(strict=True)
    versionFile = root / "packages/l/llvm-prebuilt/versions.txt"
    original = versionFile.read_text(encoding="utf-8")
    versions = {}
    for lineNumber, line in enumerate(original.splitlines(), start=1):
        fields = line.split()
        if not fields:
            continue
        if len(fields) != 2 or not VERSION.fullmatch(fields[0]) or not re.fullmatch(r"[a-f0-9]{64}", fields[1]):
            raise ValueError(f"Invalid LLVM version entry at {versionFile}:{lineNumber}")
        version, checksum = fields
        if version in versions:
            raise ValueError(f"Duplicate LLVM version {version} at {versionFile}:{lineNumber}")
        versions[version] = checksum
    versions[args.version] = args.sha256
    ordered = sorted(versions, key=lambda version: tuple(map(int, VERSION.fullmatch(version).groups())), reverse=True)
    updated = "".join(f"{version} {versions[version]}\n" for version in ordered)
    if original == updated:
        print(f"LLVM SDK {args.version} package is already current")
        return
    versionFile.write_text(updated, encoding="utf-8")
    print(f"Updated LLVM SDK {args.version} package checksum to {args.sha256}")
    if args.commit:
        subprocess.run(["git", "config", "user.name", "github-actions[bot]"], cwd=root, check=True)
        subprocess.run(["git", "config", "user.email", "41898282+github-actions[bot]@users.noreply.github.com"], cwd=root, check=True)
        subprocess.run(["git", "add", "--", str(versionFile.relative_to(root))], cwd=root, check=True)
        subprocess.run(["git", "commit", "-m", f"build: update LLVM SDK package to {args.version}"], cwd=root, check=True)
        subprocess.run(["git", "push"], cwd=root, check=True)


if __name__ == "__main__":
    main()
