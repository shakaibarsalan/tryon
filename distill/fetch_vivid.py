"""Takes a sample of the ViViD dataset (huggingface.co/datasets/alibaba-yuanjing-aigclab/ViViD,
tagged Apache-2.0) without downloading its 32 GB zip: the zip's directory and the chosen members are
read with HTTP range requests.

    python distill/fetch_vivid.py --list | head                       # what's inside
    python distill/fetch_vivid.py --out data/vivid --clips 400 --frames 3

Writes person frames (from the clips' videos) to <out>/persons/ and the garment photos to
<out>/garments/<tops|bottoms|one-pieces>/. Only these are used: as inputs for the teacher
(make_pairs.py), never as targets. Clips are read by several workers at once (--workers): one
clip takes about 15 s from a Kaggle notebook, mostly waiting on the CDN.
"""

from __future__ import annotations

import argparse
import io
import os
import random
import socket
import sys
import tempfile
import threading
import urllib.error
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from typing import Dict, List, Optional

URL = "https://huggingface.co/datasets/alibaba-yuanjing-aigclab/ViViD/resolve/main/ViViD.zip"

# IPv4 first: where IPv6 is broken, Python tries every IPv6 address of the CDN in turn before
# falling back (curl doesn't), and a request then takes minutes.
_getaddrinfo = socket.getaddrinfo
socket.getaddrinfo = lambda *a, **k: sorted(_getaddrinfo(*a, **k), key=lambda r: r[0] != socket.AF_INET)
BLOCK = 1 << 20


class HttpRangeFile(io.RawIOBase):
    """A read-only, seekable view of a remote file, fetched in 1 MB blocks (a few kept)."""

    def __init__(self, url: str, keep: int = 64):
        self.url = url
        self.pos = 0
        self.cache: Dict[int, bytes] = {}
        self.order: List[int] = []
        self.keep = keep
        self.size = self._resolve()

    def _resolve(self) -> int:
        """Follows Hugging Face's redirect once: the signed CDN address is then used directly (it
        lasts about an hour, and is looked up again when it stops working)."""
        req = urllib.request.Request(self.url, headers={"Range": "bytes=0-0"})
        with urllib.request.urlopen(req, timeout=60) as res:
            self.direct = res.geturl()
            return int(res.headers["Content-Range"].rsplit("/", 1)[1])

    def readable(self) -> bool:
        return True

    def seekable(self) -> bool:
        return True

    def tell(self) -> int:
        return self.pos

    def seek(self, offset: int, whence: int = 0) -> int:
        self.pos = offset if whence == 0 else self.pos + offset if whence == 1 else self.size + offset
        return self.pos

    def _block(self, i: int) -> bytes:
        if i not in self.cache:
            start = i * BLOCK
            end = min(self.size, start + BLOCK) - 1
            for attempt in range(4):
                req = urllib.request.Request(self.direct, headers={"Range": f"bytes={start}-{end}"})
                try:
                    with urllib.request.urlopen(req, timeout=120) as res:
                        self.cache[i] = res.read()
                    break
                except Exception as e:
                    if attempt == 3:
                        raise
                    if isinstance(e, urllib.error.HTTPError) and e.code in (401, 403, 410):
                        self._resolve()  # the signed address expired
            self.order.append(i)
            if len(self.order) > self.keep:
                self.cache.pop(self.order.pop(0), None)
        return self.cache[i]

    def readinto(self, b) -> int:
        n = min(len(b), self.size - self.pos)
        if n <= 0:
            return 0
        out = bytearray()
        while len(out) < n:
            i, off = divmod(self.pos + len(out), BLOCK)
            out += self._block(i)[off : off + n - len(out)]
        b[:n] = out
        self.pos += n
        return n


CATEGORY = {"upper_body": "tops", "lower_body": "bottoms", "dresses": "one-pieces"}


def parse_pairs(text: str):
    """(video, garment photo) file names from a ViViD <cat>/<split>_pairs.txt line list."""
    out = []
    for line in text.splitlines():
        parts = line.split()
        video = next((x for x in parts if x.lower().endswith(".mp4")), None)
        cloth = next((x for x in parts if x.lower().endswith((".jpg", ".jpeg", ".png"))), None)
        if video and cloth:
            out.append((os.path.basename(video), os.path.basename(cloth)))
    return out


def frames_from_video(data: bytes, count: int, rng: random.Random) -> list:
    import cv2

    with tempfile.NamedTemporaryFile(suffix=".mp4") as f:
        f.write(data)
        f.flush()
        cap = cv2.VideoCapture(f.name)
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 1
        picks = sorted(rng.sample(range(total), min(count, total)))
        out = []
        for idx in picks:
            cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
            ok, frame = cap.read()
            if ok:
                out.append((idx, frame))
        cap.release()
    return out


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--url", default=URL)
    p.add_argument("--list", action="store_true", help="print the zip's members and stop")
    p.add_argument("--out", default="data/vivid")
    p.add_argument("--clips", type=int, default=400, help="clips to sample, spread over the three categories")
    p.add_argument("--frames", type=int, default=3, help="person frames per clip")
    p.add_argument("--seed", type=int, default=7)
    p.add_argument("--split", default="train", help="train or test (ViViD's own split)")
    p.add_argument("--workers", type=int, default=8, help="clips read at once")
    p.add_argument("--categories", default="upper_body,dresses,lower_body", help="ViViD categories to sample")
    p.add_argument("--garments-only", action="store_true", help="skip the videos (people come from elsewhere)")
    args = p.parse_args()

    remote = HttpRangeFile(args.url)
    z = zipfile.ZipFile(io.BufferedReader(remote, buffer_size=BLOCK))
    names = z.namelist()
    if args.list:
        for n in names:
            print(n)
        return 0

    import cv2

    have = set(names)
    rng = random.Random(args.seed)
    wanted = [c for c in args.categories.split(",") if c in CATEGORY]
    weight = {"upper_body": 0.6, "dresses": 0.2, "lower_body": 0.2}
    share = {c: weight[c] / sum(weight[w] for w in wanted) for c in wanted}
    chosen = []
    for cat in wanted:
        pairs = [
            (cat, v, c)
            for v, c in parse_pairs(z.read(f"ViViD/{cat}/{args.split}_pairs.txt").decode("utf-8", "replace"))
            if f"ViViD/{cat}/videos/{v}" in have and f"ViViD/{cat}/images/{c}" in have
        ]
        take = rng.sample(sorted(pairs), min(len(pairs), round(args.clips * share[cat])))
        print(f"{cat}: {len(pairs)} clips in {args.split}, taking {len(take)}", flush=True)
        chosen += take
    if not chosen:
        print("No clips found: check the layout with --list", file=sys.stderr)
        return 1

    os.makedirs(os.path.join(args.out, "persons"), exist_ok=True)
    for cat in CATEGORY.values():
        os.makedirs(os.path.join(args.out, "garments", cat), exist_ok=True)
    local = threading.local()

    def archive() -> zipfile.ZipFile:  # one reader per worker: the range reader isn't thread-safe
        if not hasattr(local, "z"):
            local.z = z if threading.current_thread() is threading.main_thread() else zipfile.ZipFile(io.BufferedReader(HttpRangeFile(args.url), buffer_size=BLOCK))
        return local.z

    def fetch_one(item) -> None:
        i, (cat, video, cloth) = item
        clip_rng = random.Random(args.seed * 1_000_003 + i)  # the same frames whatever the order
        gpath = os.path.join(args.out, "garments", CATEGORY[cat], f"{cat}-{cloth}")
        if not os.path.exists(gpath):
            data = archive().read(f"ViViD/{cat}/images/{cloth}")
            with open(gpath + ".part", "wb") as f:
                f.write(data)
            os.replace(gpath + ".part", gpath)
        stem = os.path.join(args.out, "persons", f"{cat}-{os.path.splitext(video)[0]}")
        if not args.garments_only and not os.path.exists(f"{stem}-0.jpg"):
            frames = frames_from_video(archive().read(f"ViViD/{cat}/videos/{video}"), args.frames, clip_rng)
            for j, (_, frame) in enumerate(frames):
                cv2.imwrite(f"{stem}-{j}.jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 92])

    done = 0
    with ThreadPoolExecutor(max(1, args.workers)) as pool:
        for _ in pool.map(fetch_one, enumerate(chosen)):
            done += 1
            if done % 20 == 0:
                print(f"{done}/{len(chosen)}", flush=True)
    print(f"done: {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
