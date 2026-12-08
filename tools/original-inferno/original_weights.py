"""Read verified BF16 tensors from Cyclone Labs' pinned Hugging Face checkpoint."""

import hashlib
import json
import os
import shutil
import urllib.request
from pathlib import Path

REPO = "Cyclone-Labs/Glittering-Inferno-31B"
REV = "3c02ccf2b02c84c10345a50b8672315b091a9d1f"
ROOT = Path(os.environ["USERPROFILE"]) / "Downloads" / "GlitteringInferno" / "original"
CACHE = ROOT / REV
GIB = 1024**3
SMALL = {
    "config.json",
    "generation_config.json",
    "model.safetensors.index.json",
    "processor_config.json",
    "tokenizer.json",
    "tokenizer_config.json",
    "chat_template.jinja",
}


def manifest():
    import truststore

    truststore.inject_into_ssl()
    CACHE.mkdir(parents=True, exist_ok=True)
    file = CACHE / "manifest.json"
    if not file.exists():
        url = f"https://huggingface.co/api/models/{REPO}/revision/{REV}?blobs=true"
        with urllib.request.urlopen(url, timeout=90) as response:
            meta = json.load(response)
        if meta["sha"] != REV:
            raise RuntimeError("Unexpected checkpoint revision")
        tmp = file.with_suffix(".tmp")
        tmp.write_text(json.dumps(meta), encoding="utf-8")
        tmp.replace(file)
    meta = json.loads(file.read_text(encoding="utf-8"))
    return [
        s
        for s in meta["siblings"]
        if s["rfilename"] in SMALL or s["rfilename"].endswith(".safetensors")
    ]


def obtain(entry):
    name, size = entry["rfilename"], entry["size"]
    out = CACHE / name
    if out.exists() and out.stat().st_size == size:
        return out
    part = out.with_suffix(out.suffix + ".part")
    offset = part.stat().st_size if part.exists() else 0
    if offset > size:
        part.unlink()
        offset = 0
    if shutil.disk_usage(CACHE).free < size - offset + GIB:
        raise OSError(f"Need {size - offset + GIB:,} available bytes for {name}")
    if offset < size:
        print(f"Downloading {name} ({size / 1e9:.2f} GB)", flush=True)
        headers = {"Range": f"bytes={offset}-"} if offset else {}
        req = urllib.request.Request(
            f"https://huggingface.co/{REPO}/resolve/{REV}/{name}", headers=headers
        )
        with urllib.request.urlopen(req, timeout=120) as response:
            append = offset and response.status == 206
            if append and not response.headers.get("Content-Range", "").startswith(
                f"bytes {offset}-"
            ):
                raise RuntimeError("Unexpected download range")
            with part.open("ab" if append else "wb") as stream:
                shutil.copyfileobj(response, stream, length=4 * 1024 * 1024)
    if part.stat().st_size != size:
        raise OSError(f"Incomplete download of {name}")
    with part.open("rb") as stream:
        if entry.get("lfs"):
            valid = (
                hashlib.file_digest(stream, "sha256").hexdigest()
                == entry["lfs"]["sha256"]
            )
        else:
            h = hashlib.sha1(f"blob {size}\0".encode())
            h.update(stream.read())
            valid = h.hexdigest() == entry["blobId"]
    if not valid:
        part.unlink()
        raise RuntimeError(f"Checksum mismatch: {name}")
    part.replace(out)
    return out
