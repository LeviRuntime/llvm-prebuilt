"""Create the SDK release archive and its real SHA-256 checksum."""

import argparse
from collections import deque
from concurrent.futures import ThreadPoolExecutor
import gzip
import hashlib
import os
import pathlib
import sys
import tarfile
import tempfile
import time

from check_update import VERSION
from common import ROOT, read_profile


class ArchiveWriter:
    def __init__(self, output, executor, jobs, level):
        self.output = output
        self.executor = executor
        self.jobs = jobs
        self.level = level
        self.buffer = bytearray()
        self.pending = deque()
        self.checksum = hashlib.sha256()
        self.total = 0
        self.completed = 0
        self.written = 0
        self.started = time.monotonic()
        self.reported = 0

    def write(self, data):
        self.buffer.extend(data)
        if len(self.buffer) >= 8 * 1024 ** 2:
            self.submit()
        return len(data)

    def submit(self):
        data = bytes(self.buffer)
        self.buffer.clear()
        # Concatenated gzip members allow parallel compression of one standard tar.gz stream.
        self.pending.append((len(data), self.executor.submit(gzip.compress, data, compresslevel=self.level, mtime=0)))
        if len(self.pending) >= self.jobs:
            self.drain()

    def drain(self):
        size, future = self.pending.popleft()
        data = future.result()
        self.output.write(data)
        self.checksum.update(data)
        self.written += len(data)
        if self.written >= 2 * 1024 ** 3:
            raise RuntimeError("SDK archive exceeds the release asset size limit")
        self.completed += size
        self.report()

    def report(self, final=False):
        now = time.monotonic()
        if not final and now - self.reported < (0.25 if sys.stderr.isatty() else 5):
            return
        self.reported = now
        elapsed = max(now - self.started, 0.001)
        rate = self.completed / elapsed
        fraction = self.completed / self.total if self.total else 1
        filled = min(int(fraction * 24), 24)
        remaining = max(self.total - self.completed, 0) / rate if rate else 0
        message = (
            f"[{'=' * filled}{' ' * (24 - filled)}] {fraction:6.1%} "
            f"{self.completed / 1024 ** 2:.0f}/{self.total / 1024 ** 2:.0f} MiB "
            f"{rate / 1024 ** 2:.1f} MiB/s elapsed {elapsed:.0f}s ETA {remaining:.0f}s"
        )
        print(message, file=sys.stderr, end="\r" if sys.stderr.isatty() and not final else "\n", flush=True)

    def finish(self):
        if self.buffer:
            self.submit()
        while self.pending:
            self.drain()
        self.report(final=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sdk", type=pathlib.Path, default=ROOT / "dist/windows-x64")
    parser.add_argument("--jobs", type=int, default=min(os.cpu_count() or 1, 4), help="Parallel compression workers (default: up to 4)")
    parser.add_argument("--compression-level", type=int, choices=range(1, 10), default=6, help="Gzip compression level (default: 6)")
    args = parser.parse_args()
    if not 1 <= args.jobs <= 64:
        parser.error("--jobs must be between 1 and 64")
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
    output.parent.mkdir(parents=True, exist_ok=True)
    print(f"Scanning SDK files; compression workers={args.jobs}, level={args.compression_level}", file=sys.stderr, flush=True)
    with tempfile.TemporaryDirectory(prefix=".package-", dir=output.parent) as temporary:
        staging = pathlib.Path(temporary) / output.name
        with staging.open("wb") as handle, ThreadPoolExecutor(max_workers=args.jobs) as executor:
            writer = ArchiveWriter(handle, executor, args.jobs, args.compression_level)
            with tarfile.open(fileobj=writer, mode="w|", bufsize=1024 ** 2) as archive:
                entries = []
                size = 0
                for item in [sdk, *sorted(sdk.rglob("*"))]:
                    info = archive.gettarinfo(item, arcname=item.relative_to(sdk).as_posix())
                    entries.append((item, info))
                    size += len(info.tobuf(archive.format, archive.encoding, archive.errors))
                    size += (info.size + 511) // 512 * 512
                writer.total = (size + 1024 + tarfile.RECORDSIZE - 1) // tarfile.RECORDSIZE * tarfile.RECORDSIZE
                writer.started = time.monotonic()
                writer.report()
                for item, info in entries:
                    if info.isfile():
                        with item.open("rb") as source:
                            archive.addfile(info, source)
                    else:
                        archive.addfile(info)
            writer.finish()
        staging.replace(output)
        checksum = writer.checksum.hexdigest()
    output.with_suffix(output.suffix + ".sha256").write_text(f"{checksum}  {output.name}\n", encoding="utf-8")
    if github_output := os.environ.get("GITHUB_OUTPUT"):
        with open(github_output, "a", encoding="utf-8") as handle:
            handle.write(f"sha256={checksum}\n")
    print(output)
    print(checksum)


if __name__ == "__main__":
    main()
