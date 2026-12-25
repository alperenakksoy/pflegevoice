#!/usr/bin/env python3
"""Download the self-hosted model weights into ./models (about 5.1 GB).

Everything PflegeVoice needs runs on your own hardware. The weights come from
their publishers' public registries and are verified against pinned SHA-256
digests, so a changed or truncated file is rejected instead of loaded.

    python3 scripts/fetch_models.py            # default set
    python3 scripts/fetch_models.py --llm e2b  # smaller, faster, less accurate

Standard library only. Existing, complete files are skipped.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import tarfile
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "models"
SHERPA = "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models"

# (target file, Docker Hub repository, blob digest, size in bytes)
LLMS = {
    "e4b": (
        "llm.gguf",
        "ai/gemma4",
        "df0fd4ee07072c607c29a0a1cb4f98918426cca12f45a2776bdd6ee6d09a4de3",
        4215695776,
    ),
    "e2b": (
        "llm.gguf",
        "ai/gemma4",
        "e531007218dfab990486a5de7676a6932d6ea8dea233d1f698d7c21cf8a16889",
        2620370976,
    ),
}
EMBEDDING = (
    "embedding.gguf",
    "ai/embeddinggemma",
    "a0f7b4e13c397a6e1b32c2de75b1f65a14c92ec524d5f674d94a4290a1c4969b",
    328577056,
)
# (target, URL, digest, is an archive to unpack)
SPEECH = [
    (
        "silero_vad.onnx",
        f"{SHERPA}/silero_vad.onnx",
        "9e2449e1087496d8d4caba907f23e0bd3f78d91fa552479bb9c23ac09cbb1fd6",
        False,
    ),
    (
        "sherpa-onnx-whisper-turbo",
        f"{SHERPA}/sherpa-onnx-whisper-turbo.tar.bz2",
        "b11acbbcd660b44a8e0df33724feb5aaa709cf65668f2823d59f656312544f22",
        True,
    ),
]


def download(url: str, target: Path, digest: str, headers: dict[str, str] | None = None) -> None:
    part = target.with_name(target.name + ".part")
    sha = hashlib.sha256()
    request = urllib.request.Request(url, headers=headers or {})
    with urllib.request.urlopen(request, timeout=60) as response, part.open("wb") as out:
        while chunk := response.read(1 << 20):
            sha.update(chunk)
            out.write(chunk)
    if sha.hexdigest() != digest:
        part.unlink()
        raise RuntimeError(f"{target.name}: checksum mismatch, got {sha.hexdigest()}")
    part.replace(target)


def docker_hub_blob(name: str, repo: str, digest: str, size: int) -> str:
    target = ROOT / name
    marker = ROOT / f"{name}.sha256"
    if target.exists() and target.stat().st_size == size and marker.exists():
        if marker.read_text().strip() == digest:
            return f"{name}: already there"
    auth = f"https://auth.docker.io/token?service=registry.docker.io&scope=repository:{repo}:pull"
    with urllib.request.urlopen(auth, timeout=30) as response:
        token = json.load(response)["token"]
    url = f"https://registry-1.docker.io/v2/{repo}/blobs/sha256:{digest}"
    download(url, target, digest, {"Authorization": f"Bearer {token}"})
    marker.write_text(digest + "\n")
    return f"{name}: downloaded ({size / 1e9:.1f} GB)"


def speech_asset(name: str, url: str, digest: str, is_archive: bool) -> str:
    target = ROOT / name
    if target.exists():
        return f"{name}: already there"
    if not is_archive:
        download(url, target, digest)
        return f"{name}: downloaded"
    archive = ROOT / f"{name}.tar.bz2"
    download(url, archive, digest)
    staging = ROOT / f".{name}.unpacking"
    shutil.rmtree(staging, ignore_errors=True)
    with tarfile.open(archive) as tar:
        tar.extractall(staging, filter="data")
    (staging / name).rename(target)
    shutil.rmtree(staging)
    archive.unlink()
    return f"{name}: downloaded and unpacked"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--llm", choices=sorted(LLMS), default="e4b")
    args = parser.parse_args()

    ROOT.mkdir(exist_ok=True)
    with ThreadPoolExecutor(4) as pool:
        jobs = [
            pool.submit(docker_hub_blob, *LLMS[args.llm]),
            pool.submit(docker_hub_blob, *EMBEDDING),
            *(pool.submit(speech_asset, *asset) for asset in SPEECH),
        ]
        failed = 0
        for job in jobs:
            try:
                print(job.result(), flush=True)
            except Exception as error:  # report every failed file, not only the first
                failed += 1
                print(f"FAILED {error}", file=sys.stderr, flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
