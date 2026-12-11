# LLVM prebuilt

Matching LLVM and Clang development SDK for LeviRuntime.

`upstream.json` records the default upstream tag, exact source commit and SDK version. SDK versions follow the upstream LLVM version, such as `23.1.7`. It provides LLVM/Clang C++ headers and static libraries, static libclang, matching compiler executables, LLVM tools and compiler resources. All libraries use `/MD`, so the MSVC CRT is dynamically linked. X86 and AArch64 backends are included. Assertions are enabled, with RTTI, exceptions and DIA integration disabled.

Build, validation, packaging and release-state tooling uses Python 3.11+. Source builds require Windows x64, Visual Studio x64 C++ tools, clang-cl, CMake, Ninja and Git. The build script initializes the Visual Studio environment when needed.

```console
python scripts/build.py --jobs 4
python scripts/verify.py
python scripts/package.py
python scripts/verify.py --archive dist/llvm-windows-x64.tar.gz
```

The SDK is installed to `dist/windows-x64/`. Installation stages files in a fresh directory before replacing the previous SDK, so removed targets cannot leave shared libraries in the package. `--ref` and `--version` select another exact LLVM commit and matching `X.Y.Z` version. Linking is limited to one job.

`package.py` compresses the tar stream with up to four parallel workers and computes SHA-256 while writing. It shows a progress bar, processed bytes, throughput, elapsed time and estimated time remaining. Interactive terminals update in place; CI logs receive an update every five seconds. `--jobs` controls compression concurrency and `--compression-level` selects gzip levels 1–9, with level 6 as the default. The archive uses concatenated gzip members and remains a standard `.tar.gz` file. A completed archive replaces the previous output after compression succeeds.

`verify.py` checks required headers and libraries, SDK metadata, tool versions, configured backends, relocatable installation prefixes and CMake static library exports. Archive verification checks SHA-256, required files and the embedded profile. Validation and packaging reject LLVM/Clang DLLs. These checks do not compile C++ programs.

The workflow checks stable LLVM releases daily. It uses the Windows 2022 runner and explicitly selects Visual Studio 2022 to keep the bootstrap Clang compatible with the MSVC standard library. Manual runs can set `version` and `upstream_tag`, while leaving them empty selects the latest stable release. It resolves the tag to a source commit, builds the SDK, validates the installation and archive, records the source and version, then publishes the release and checksum. Published versions are skipped on subsequent runs.

After publishing, this repository's `scripts/update_package.py` writes the build's SDK version and SHA-256 into `packages/l/llvm-prebuilt/versions.txt` in `LeviRuntime/xmake-repo` and pushes the updated version list. The xmake recipe loads this file with `add_versionfiles`. Configure the `XMAKE_REPO_TOKEN` Actions secret in this repository with Contents read/write access to `xmake-repo`. The workflow's built-in token publishes this repository's release, while the separate token authenticates the cross-repository push. Retrying after publication retrieves the existing release checksum and retries the version-list update.

Consumers use the `llvm-prebuilt` package from [LeviRuntime/xmake-repo](https://github.com/LeviRuntime/xmake-repo), without specifying a local LLVM path.

The host SDK currently targets Windows x64. AArch64 code generation is included, while Android runtime integration is reserved for future work. Binary ASTs must be regenerated when the producer toolchain changes.
