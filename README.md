# LLVM prebuilt

Matching LLVM and Clang development SDK for LeviRuntime.

`upstream.json` records the default upstream tag, exact source commit and SDK version. The initial SDK uses LLVM 22.1.8. It provides LLVM/Clang C++ headers and static libraries, static libclang, matching compiler executables, LLVM tools and compiler resources. All libraries use `/MD`, so the MSVC CRT is dynamically linked. X86 and AArch64 backends are included. Assertions are enabled, with RTTI, exceptions and DIA integration disabled.

Build, validation, packaging and release-state tooling uses Python 3.11+. Source builds require Windows x64, Visual Studio x64 C++ tools, clang-cl, CMake, Ninja and Git. The build script initializes the Visual Studio environment when needed.

```console
python scripts/build.py --jobs 4
python scripts/verify.py
python scripts/package.py
python scripts/verify.py --archive dist/llvm-windows-x64.tar.gz
```

The SDK is installed to `dist/windows-x64/`. Installation stages files in a fresh directory before replacing the previous SDK, so removed targets cannot leave shared libraries in the package. `--ref` and `--version` select another exact LLVM commit and matching `X.Y.Z-lr.N` packaging version. Linking is limited to one job.

`verify.py` checks required headers and libraries, SDK metadata, tool versions, configured backends, relocatable installation prefixes and CMake static library exports. Archive verification checks SHA-256, required files and the embedded profile. Validation and packaging reject LLVM/Clang DLLs. These checks do not compile C++ programs.

The workflow checks stable LLVM releases daily. It uses the Windows 2022 runner and explicitly selects Visual Studio 2022 to keep the bootstrap Clang compatible with the MSVC standard library. Manual runs can set `version` and `upstream_tag`, while leaving them empty selects the latest stable release. It resolves the tag to a source commit, builds the SDK, validates the installation and archive, records the source and version, then publishes the release and checksum. Existing releases are immutable. Rebuilding a released LLVM version requires a new packaging revision, such as `22.1.8-lr.2`.

Consumers use the `llvm-prebuilt` package from [LeviRuntime/xmake-repo](https://github.com/LeviRuntime/xmake-repo), without specifying a local LLVM path.

The host SDK currently targets Windows x64. AArch64 code generation is included, while Android runtime integration is reserved for future work. Binary ASTs must be regenerated when the producer toolchain changes.
