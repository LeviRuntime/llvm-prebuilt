"""Check SDK contents, static linkage, tool versions and release archives."""

import argparse
import hashlib
import pathlib
import tarfile

from check_update import VERSION
from common import ROOT, capture, read_profile, windows_environment

REQUIRED = (
    "include/clang/Frontend/CompilerInstance.h", "include/clang/Serialization/ASTReader.h",
    "include/llvm/ExecutionEngine/Orc/LLJIT.h", "lib/clangFrontend.lib", "lib/clangTooling.lib",
    "lib/LLVMCore.lib", "lib/LLVMOrcJIT.lib", "lib/libclang.lib", "bin/clang.exe", "bin/clang-cl.exe",
    "bin/llvm-config.exe", "lib/cmake/llvm/LLVMConfig.cmake", "lib/cmake/clang/ClangConfig.cmake", "toolchain.txt",
)


def check_profile(profile):
    version = VERSION.fullmatch(profile.get("version", ""))
    if not version:
        raise RuntimeError("SDK version is missing")
    expected = dict(
        runtime="MD", linkage="static", assertions="ON", rtti="OFF",
        exceptions="OFF", dia="OFF", targets="X86;AArch64",
    )
    for key, value in expected.items():
        if profile.get(key) != value:
            raise RuntimeError(f"Unexpected SDK profile: {key} must be {value}")
    return ".".join(version.groups()[:3])


def verify_sdk(sdk, environment):
    for name in REQUIRED:
        if not (sdk / name).is_file():
            raise RuntimeError(f"Incomplete SDK: {name}")
    version = check_profile(read_profile(sdk))
    if list(sdk.rglob("*.dll")):
        raise RuntimeError("The static SDK contains shared libraries")
    config = sdk / "bin/llvm-config.exe"
    if capture(config, "--version", env=environment) != version:
        raise RuntimeError("LLVM executable version does not match the SDK profile")
    if capture(config, "--shared-mode", env=environment) != "static":
        raise RuntimeError("LLVM reports shared linkage")
    if set(capture(config, "--targets-built", env=environment).split()) != {"X86", "AArch64"}:
        raise RuntimeError("LLVM target backends do not match the SDK profile")
    if pathlib.Path(capture(config, "--prefix", env=environment)).resolve() != sdk.resolve():
        raise RuntimeError("LLVM installation prefix is not relocatable")
    if f"clang version {version}" not in capture(sdk / "bin/clang.exe", "--version", env=environment):
        raise RuntimeError("Clang executable version does not match the SDK profile")
    for name in ("llvm/LLVMExports.cmake", "clang/ClangTargets.cmake"):
        if " SHARED IMPORTED)" in (sdk / "lib/cmake" / name).read_text(encoding="utf-8"):
            raise RuntimeError(f"CMake exports contain a shared library: {name}")
    print("LLVM_SDK_CONTENTS_PASS", sdk)


def verify_archive(archive_path):
    expected = archive_path.with_suffix(archive_path.suffix + ".sha256").read_text(encoding="utf-8").split()[0]
    with archive_path.open("rb") as handle:
        actual = hashlib.file_digest(handle, "sha256").hexdigest()
    if actual != expected:
        raise RuntimeError("SDK archive checksum does not match")
    with tarfile.open(archive_path, "r:gz") as archive:
        files = {str(pathlib.PurePosixPath(member.name)): member for member in archive.getmembers()}
        if missing := set(REQUIRED) - files.keys():
            raise RuntimeError(f"Incomplete SDK archive: {sorted(missing)}")
        if any(name.lower().endswith(".dll") for name in files):
            raise RuntimeError("The SDK archive contains shared libraries")
        profile = archive.extractfile(files["toolchain.txt"]).read().decode("utf-8")
        check_profile(dict(line.split("=", 1) for line in profile.splitlines() if "=" in line))
    print("LLVM_ARCHIVE_CONTENTS_PASS", actual)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--sdk", type=pathlib.Path, help="Installed SDK to verify")
    mode.add_argument("--archive", type=pathlib.Path, help="Check release archive contents and checksum")
    args = parser.parse_args()
    if args.archive:
        verify_archive(args.archive.resolve(strict=True))
    else:
        verify_sdk((args.sdk or ROOT / "dist/windows-x64").resolve(strict=True), windows_environment())


if __name__ == "__main__":
    main()
