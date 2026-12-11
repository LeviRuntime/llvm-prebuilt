"""Create the SDK release archive and its real SHA-256 checksum."""

import argparse
import hashlib
import pathlib
import tarfile

from check_update import VERSION
from common import ROOT, read_profile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sdk", type=pathlib.Path, default=ROOT / "dist/windows-x64")
    args = parser.parse_args()
    sdk = args.sdk.resolve(strict=True)
    for name in ("toolchain.txt", "bin/clang.exe", "bin/llvm-config.exe", "lib/clangFrontend.lib", "lib/LLVMOrcJIT.lib"):
        if not (sdk / name).is_file():
            raise RuntimeError(f"Incomplete SDK: {name}")
    profile = read_profile(sdk)
    if not VERSION.fullmatch(profile.get("version", "")):
        raise RuntimeError("Missing SDK version")
    if profile.get("runtime") != "MD" or profile.get("linkage") != "static" or list(sdk.rglob("*.dll")):
        raise RuntimeError("Expected a static LLVM/Clang SDK built with /MD")
    output = ROOT / "dist/llvm-windows-x64.tar.gz"
    with tarfile.open(output, "w:gz", compresslevel=6) as archive:
        archive.add(sdk, arcname=".")
    if output.stat().st_size >= 2 * 1024 ** 3:
        raise RuntimeError("SDK archive exceeds the release asset size limit")
    with output.open("rb") as handle:
        checksum = hashlib.file_digest(handle, "sha256").hexdigest()
    output.with_suffix(output.suffix + ".sha256").write_text(f"{checksum}  {output.name}\n", encoding="utf-8")
    print(output)
    print(checksum)


if __name__ == "__main__":
    main()
