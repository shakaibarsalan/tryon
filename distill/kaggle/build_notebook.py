"""Builds a Kaggle notebook (.ipynb) that runs distill/kaggle/run.py with this checkout's code inside it.

    python distill/kaggle/build_notebook.py smoke -o /tmp/tryon-smoke.ipynb
    python distill/kaggle/build_notebook.py pairs --run-args "--clips 400 --pairs 1200" -o tryon-pairs.ipynb

Then on kaggle.com: New Notebook > File > Import Notebook, set Accelerator "GPU T4 x2" and Internet
on, and Save Version > Save & Run All. The code travels inside the notebook (a base64 tar of distill/
and vton-server/), so nothing needs uploading separately and the notebook stays private.
"""

from __future__ import annotations

import argparse
import base64
import glob
import io
import json
import os
import shlex
import subprocess
import sys
import tarfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FILES = ["distill/*.py", "distill/kaggle/run.py", "vton-server/*.py", "extension/dev/samples/model.jpg", "extension/dev/samples/shirt.jpg", "extension/dev/samples/kurti.jpg"]  # samples: AI-generated, for bench
CODE_DIR = "/tmp/tryon/code"
CPU_MODES = ("score", "review", "export")  # no GPU quota spent


def bundle(root: str = ROOT) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as t:
        for pattern in FILES:
            for path in sorted(glob.glob(os.path.join(root, pattern))):
                info = t.gettarinfo(path, arcname=os.path.relpath(path, root))
                info.mtime, info.uid, info.gid, info.uname, info.gname = 0, 0, 0, "", ""
                with open(path, "rb") as f:
                    t.addfile(info, f)
    return buf.getvalue()


def commit(root: str = ROOT) -> str:
    try:
        out = subprocess.run(["git", "-C", root, "rev-parse", "--short", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
        dirty = subprocess.run(["git", "-C", root, "status", "--porcelain", "--", "distill", "vton-server"], capture_output=True, text=True).stdout.strip()
        return out + ("+changes" if dirty else "")
    except Exception:
        return "unknown"


def cell(kind: str, text: str) -> dict:
    c = {"cell_type": kind, "metadata": {}, "source": text.splitlines(keepends=True)}
    if kind == "code":
        c.update(execution_count=None, outputs=[])
    return c


def notebook(mode: str, run_args: str, root: str = ROOT) -> dict:
    data = base64.b64encode(bundle(root)).decode()
    lines = "\n".join(data[i : i + 100] for i in range(0, len(data), 100))
    unpack = (
        "import base64, io, os, tarfile\n"
        f'BUNDLE = """\n{lines}\n"""\n'
        f'os.makedirs("{CODE_DIR}", exist_ok=True)\n'
        'with tarfile.open(fileobj=io.BytesIO(base64.b64decode("".join(BUNDLE.split()))), mode="r:gz") as t:\n'
        "    try:\n"
        f'        t.extractall("{CODE_DIR}", filter="data")\n'
        "    except TypeError:  # Python before 3.11.4\n"
        f'        t.extractall("{CODE_DIR}")\n'
        f'print(sorted(os.path.relpath(os.path.join(d, f), "{CODE_DIR}") for d, _, fs in os.walk("{CODE_DIR}") for f in fs))\n'
    )
    args = " ".join(shlex.quote(a) for a in [mode, *shlex.split(run_args)])
    run = f"!python -u {CODE_DIR}/distill/kaggle/run.py {args} 2>&1\n"
    check = (
        "import json, os\n"
        f'path = "/kaggle/working/DONE-{mode}.json"\n'
        'assert os.path.exists(path), "run.py did not finish: read the log above"\n'
        "print(json.dumps(json.load(open(path)), indent=1))\n"
    )
    intro = (
        f"# Try-On: distil FASHN VTON 1.5 ({mode})\n\n"
        f"Built by `distill/kaggle/build_notebook.py` from commit `{commit(root)}`. "
        f"Needs **{'CPU (no accelerator)' if mode in CPU_MODES else 'GPU T4 x2'}** and **Internet on**. Runs `distill/kaggle/run.py "
        f"{args}`; see its docstring for what it does and where it writes.\n"
    )
    return {
        "cells": [cell("markdown", intro), cell("code", unpack), cell("code", run), cell("code", check)],
        "metadata": {
            "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
            "language_info": {"name": "python"},
            "kaggle": {"accelerator": "none" if mode in CPU_MODES else "nvidiaTeslaT4", "isInternetEnabled": True, "isGpuEnabled": mode not in CPU_MODES, "language": "python", "sourceType": "notebook"},
        },
        "nbformat": 4,
        "nbformat_minor": 4,
    }


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("mode", choices=["smoke", "pairs", "people", "train", "score", "review", "export", "bench"])
    p.add_argument("--run-args", default="", help="more run.py arguments, as one string")
    p.add_argument("-o", "--out", required=True)
    args = p.parse_args()
    nb = notebook(args.mode, args.run_args)
    with open(args.out, "w") as f:
        json.dump(nb, f, indent=1)
    print(f"{args.out}: {os.path.getsize(args.out) // 1024} KB, commit {commit()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
