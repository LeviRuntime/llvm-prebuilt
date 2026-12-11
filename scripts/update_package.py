"""Write the published SDK version and SHA-256 into the xmake package repository."""

import argparse
import os
import pathlib
import re
import subprocess

from check_update import VERSION

ENTRY = re.compile(r'^    add_versions\("([^"\n]+)", "([a-f0-9]{64})"\)\n', re.MULTILINE)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", type=pathlib.Path, required=True, help="Checked-out xmake-repo directory")
    parser.add_argument("--version", default=os.environ.get("SDK_VERSION", ""))
    parser.add_argument("--sha256", default=os.environ.get("SDK_SHA256", ""))
    parser.add_argument("--commit", action="store_true", help="Commit and push the updated recipe")
    args = parser.parse_args()
    if not VERSION.fullmatch(args.version) or not re.fullmatch(r"[a-f0-9]{64}", args.sha256):
        parser.error("Expected an X.Y.Z SDK version and its SHA-256 checksum")
    root = args.repository.resolve(strict=True)
    recipe = root / "packages/l/llvm-prebuilt/xmake.lua"
    original = recipe.read_text(encoding="utf-8")
    matches = list(ENTRY.finditer(original))
    versions = {match[1]: match[2] for match in matches}
    if matches:
        start, end = matches[0].start(), matches[-1].end()
        if original[start:end] != "".join(match[0] for match in matches):
            raise RuntimeError("Expected consecutive LLVM version entries")
    else:
        url = re.search(r'^    add_urls\([^\n]+\)\n', original, re.MULTILINE)
        if not url:
            raise RuntimeError("The LLVM recipe has no archive URL")
        start = end = url.end()
    versions[args.version] = args.sha256
    ordered = sorted(versions, key=lambda version: tuple(map(int, VERSION.fullmatch(version).groups())), reverse=True)
    entries = "".join(f'    add_versions("{version}", "{versions[version]}")\n' for version in ordered)
    updated = original[:start] + entries + original[end:]
    if original == updated:
        print(f"LLVM SDK {args.version} package is already current")
        return
    recipe.write_text(updated, encoding="utf-8")
    print(f"Updated LLVM SDK {args.version} package checksum to {args.sha256}")
    if args.commit:
        subprocess.run(["git", "config", "user.name", "github-actions[bot]"], cwd=root, check=True)
        subprocess.run(["git", "config", "user.email", "41898282+github-actions[bot]@users.noreply.github.com"], cwd=root, check=True)
        subprocess.run(["git", "add", "--", str(recipe.relative_to(root))], cwd=root, check=True)
        subprocess.run(["git", "commit", "-m", f"build: update LLVM SDK package to {args.version}"], cwd=root, check=True)
        subprocess.run(["git", "push"], cwd=root, check=True)


if __name__ == "__main__":
    main()
