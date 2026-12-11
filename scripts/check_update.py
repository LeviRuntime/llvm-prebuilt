"""Select an immutable SDK version and resolve its upstream source commit."""

import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request

UPSTREAM = "llvm/llvm-project"
ASSET = "llvm-windows-x64.tar.gz"
VERSION = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$")
TAG = re.compile(r"^llvmorg-(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$")


def api_get(path):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "LeviRuntime-LLVM-SDK"}
    if token := os.environ.get("GITHUB_TOKEN"):
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(f"https://api.github.com{path}", headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return None
        raise


def latest_tag():
    candidates = []
    for page in range(1, 11):
        releases = api_get(f"/repos/{UPSTREAM}/releases?per_page=100&page={page}")
        if not isinstance(releases, list):
            raise ValueError("Cannot read upstream LLVM releases")
        for release in releases:
            match = TAG.fullmatch(release["tag_name"])
            if match and not release["prerelease"] and not release["draft"]:
                candidates.append((tuple(map(int, match.groups())), release["tag_name"]))
        if len(releases) < 100:
            break
    if not candidates:
        raise ValueError("No stable LLVM release found")
    return max(candidates)[1]


def source_commit(tag):
    reference = api_get(f"/repos/{UPSTREAM}/git/ref/tags/{urllib.parse.quote(tag, safe='')}")
    if reference is None:
        raise ValueError(f"Upstream tag does not exist: {tag}")
    value = reference["object"]
    for _ in range(8):
        if value["type"] == "commit" and re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", value["sha"]):
            return value["sha"]
        if value["type"] != "tag":
            break
        value = api_get(f"/repos/{UPSTREAM}/git/tags/{value['sha']}")["object"]
    raise ValueError(f"Cannot resolve upstream commit: {tag}")


def select(version="", upstream_tag=""):
    version = version.removeprefix("v")
    match = VERSION.fullmatch(version) if version else None
    if version and not match:
        raise ValueError("SDK version must use the upstream LLVM version, for example 23.1.7")
    if not upstream_tag:
        upstream_tag = "llvmorg-" + version if match else latest_tag()
    upstream = TAG.fullmatch(upstream_tag)
    if not upstream:
        raise ValueError("Only stable llvmorg-X.Y.Z upstream tags are supported")
    core = ".".join(upstream.groups())
    if match and version != core:
        raise ValueError("SDK version and upstream LLVM version disagree")
    version = version or core
    repository = os.environ.get("GITHUB_REPOSITORY", "LeviRuntime/llvm-prebuilt")
    release = api_get(f"/repos/{repository}/releases/tags/v{version}")
    if release:
        assets = {asset["name"]: asset for asset in release.get("assets", [])}
        if not {ASSET, ASSET + ".sha256"}.issubset(assets) or release.get("draft"):
            raise ValueError(f"Existing release v{version} is incomplete; repair it explicitly")
        checksum = (assets[ASSET].get("digest") or "").removeprefix("sha256:")
        if not re.fullmatch(r"[a-f0-9]{64}", checksum):
            request = urllib.request.Request(assets[ASSET + ".sha256"]["browser_download_url"], headers={"User-Agent": "LeviRuntime-LLVM-SDK"})
            with urllib.request.urlopen(request, timeout=30) as response:
                fields = response.read(1024).decode("utf-8").split()
            if len(fields) != 2 or not re.fullmatch(r"[a-f0-9]{64}", fields[0]) or fields[1] != ASSET:
                raise ValueError(f"Invalid SDK checksum in release v{version}")
            checksum = fields[0]
        return {"has_update": "false", "version": version, "tag": f"v{version}", "upstream_ref": upstream_tag, "sha256": checksum}
    return {
        "has_update": "true", "version": version, "tag": f"v{version}",
        "upstream_ref": upstream_tag, "source": source_commit(upstream_tag),
    }


def main():
    values = select(os.environ.get("FORCED_VERSION", "").strip(), os.environ.get("FORCED_UPSTREAM_TAG", "").strip())
    for name, value in values.items():
        print(f"{name}={value}")
        if output := os.environ.get("GITHUB_OUTPUT"):
            with open(output, "a", encoding="utf-8") as handle:
                handle.write(f"{name}={value}\n")


if __name__ == "__main__":
    main()
