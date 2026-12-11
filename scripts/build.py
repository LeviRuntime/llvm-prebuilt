"""Build and install the pinned LLVM/Clang C++ SDK."""

import argparse
import json
import os
import pathlib
import re
import shutil
import subprocess
import tempfile

from check_update import VERSION
from common import ROOT, capture, run, windows_environment


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ref", default=os.environ.get("LLVM_SOURCE"), help="Exact upstream source commit")
    parser.add_argument("--version", default=os.environ.get("SDK_VERSION"), help="Matching X.Y.Z-lr.N SDK version")
    parser.add_argument("--jobs", type=int, default=os.environ.get("BUILD_JOBS", 4))
    parser.add_argument("--build-dir", type=pathlib.Path, default=ROOT / "build/windows-x64")
    args = parser.parse_args()
    if not 1 <= args.jobs <= 64:
        parser.error("--jobs must be between 1 and 64")
    state = json.loads((ROOT / "upstream.json").read_text(encoding="utf-8"))
    revision = args.ref or state["source"]
    version = args.version or state["version"]
    match = VERSION.fullmatch(version)
    if not match:
        parser.error("Expected an SDK version in the form X.Y.Z-lr.N")
    upstream_version = ".".join(match.groups()[:3])
    environment = windows_environment()
    source = ROOT / "build/source"
    build = args.build_dir.resolve()
    install = ROOT / "dist/windows-x64"
    source.parent.mkdir(parents=True, exist_ok=True)
    created = not (source / ".git").exists()
    if created:
        run("git", "-c", "core.longpaths=true", "clone", "--filter=blob:none", "--no-checkout", "https://github.com/llvm/llvm-project.git", source)
    elif capture("git", "status", "--porcelain", cwd=source):
        raise RuntimeError("The LLVM checkout has local changes; use a clean build/source directory")
    result = subprocess.run(["git", "cat-file", "-e", f"{revision}^{{commit}}"], cwd=source, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if result.returncode:
        run("git", "fetch", "--depth=1", "origin", revision, cwd=source)
    run("git", "checkout", "--detach", revision, cwd=source)
    options = [
        "-DCMAKE_BUILD_TYPE=Release", f"-DCMAKE_INSTALL_PREFIX={install.as_posix()}",
        "-DCMAKE_C_COMPILER=clang-cl", "-DCMAKE_CXX_COMPILER=clang-cl",
        "-DCMAKE_MSVC_RUNTIME_LIBRARY=MultiThreadedDLL", "-DLLVM_ENABLE_PROJECTS=clang;lld",
        "-DLLVM_ENABLE_RUNTIMES=compiler-rt", "-DLLVM_TARGETS_TO_BUILD=X86;AArch64",
        "-DBUILD_SHARED_LIBS=OFF", "-DLLVM_BUILD_LLVM_DYLIB=OFF", "-DLLVM_BUILD_LLVM_C_DYLIB=OFF",
        "-DLLVM_ENABLE_PIC=OFF", "-DLLVM_ENABLE_RTTI=OFF", "-DLLVM_ENABLE_EH=OFF",
        "-DLLVM_INSTALL_UTILS=ON", "-DLLVM_PARALLEL_LINK_JOBS=1", "-DLLVM_ENABLE_ASSERTIONS=ON",
        "-DLLVM_INCLUDE_TESTS=OFF", "-DLLVM_INCLUDE_EXAMPLES=OFF", "-DLLVM_INCLUDE_BENCHMARKS=OFF",
        "-DLLVM_ENABLE_ZLIB=OFF", "-DLLVM_ENABLE_ZSTD=OFF", "-DLLVM_ENABLE_LIBXML2=OFF",
        "-DLLVM_ENABLE_Z3_SOLVER=OFF", "-DLLVM_ENABLE_DIA_SDK=OFF", "-DCLANG_INCLUDE_TESTS=OFF",
        "-DLIBCLANG_BUILD_STATIC=ON", "-DCLANG_INSTALL_STATIC_LIBS=ON",
        "-DCLANG_BUILD_CLANG_DYLIB=OFF", "-DCLANG_LINK_CLANG_DYLIB=OFF",
        "-DCOMPILER_RT_BUILD_SANITIZERS=OFF", "-DCOMPILER_RT_BUILD_XRAY=OFF",
        "-DCOMPILER_RT_BUILD_LIBFUZZER=OFF", "-DCOMPILER_RT_BUILD_PROFILE=OFF",
    ]
    run("cmake", "-S", source / "llvm", "-B", build, "-G", "Ninja", *options, env=environment)
    configuration = (build / "include/llvm/Config/llvm-config.h").read_text(encoding="utf-8")
    if not re.search(r'#define LLVM_VERSION_STRING "' + re.escape(upstream_version) + r'"', configuration):
        raise RuntimeError("Configured LLVM version does not match the requested SDK version")
    run("cmake", "--build", build, "--parallel", args.jobs, env=environment)
    install.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".install-", dir=install.parent) as temporary:
        stage = pathlib.Path(temporary)
        run("cmake", "--install", build, "--prefix", stage, env=environment)
        if capture(stage / "bin/llvm-config.exe", "--version", env=environment) != upstream_version:
            raise RuntimeError("Installed LLVM version does not match the requested SDK version")
        if list(stage.rglob("*.dll")):
            raise RuntimeError("The static SDK unexpectedly contains shared libraries")
        commit = capture("git", "rev-parse", "HEAD", cwd=source)
        license_directory = stage / "share/licenses/llvm"
        license_directory.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source / "llvm/LICENSE.TXT", license_directory / "LICENSE.TXT")
        profile = [f"source={commit}", f"version={version}", "runtime=MD", "linkage=static", "assertions=ON", "rtti=OFF",
            "exceptions=OFF", "dia=OFF", "targets=X86;AArch64", "host=windows-x64", "profile=LeviRuntime"]
        (stage / "toolchain.txt").write_text("\n".join(profile) + "\n", encoding="utf-8")
        if install.exists():
            if not install.resolve().is_relative_to(ROOT / "dist"):
                raise RuntimeError("SDK install directory resolves outside dist")
            shutil.rmtree(install)
        shutil.copytree(stage, install)
    print(install)


if __name__ == "__main__":
    main()
