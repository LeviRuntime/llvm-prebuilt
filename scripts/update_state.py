"""Record the exact SDK source and version after a successful build."""

import argparse
import json
import os
import pathlib
import subprocess

from check_update import TAG, VERSION
from common import ROOT, capture, run

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--version", default=os.environ.get("SDK_VERSION", ""))
parser.add_argument("--upstream", default=os.environ.get("LLVM_TAG", ""))
parser.add_argument("--source", default=os.environ.get("LLVM_SOURCE", ""))
parser.add_argument("--commit", action="store_true", help="Commit verified state and push it in CI")
args = parser.parse_args()
version = VERSION.fullmatch(args.version)
tag = TAG.fullmatch(args.upstream)
if not version or not tag or version.groups()[:3] != tag.groups():
    parser.error("SDK and upstream versions must agree")
if not all(character in "0123456789abcdef" for character in args.source) or len(args.source) not in (40, 64):
    parser.error("Expected an exact upstream commit")
(ROOT / "upstream.json").write_text(json.dumps({
    "upstream": args.upstream, "source": args.source, "version": args.version,
}, indent=4) + "\n", encoding="utf-8")
if args.commit:
    run("git", "config", "user.name", "github-actions[bot]")
    run("git", "config", "user.email", "41898282+github-actions[bot]@users.noreply.github.com")
    run("git", "add", "upstream.json")
    result = subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=ROOT)
    if result.returncode == 1:
        run("git", "commit", "-m", f"chore: build LLVM SDK {args.version}")
    elif result.returncode != 0:
        result.check_returncode()
    run("git", "push")
    if output := os.environ.get("GITHUB_OUTPUT"):
        with open(output, "a", encoding="utf-8") as handle:
            handle.write(f"sha={capture('git', 'rev-parse', 'HEAD')}\n")
