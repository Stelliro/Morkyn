"""Check an engine pack zip before it is published: its shape, its accelerator library, and that it loads.

    python packaging/check_pack.py dist/packs/morkyn-pack-llama-cpp-vulkan-linux-x64-cp312.zip [--model file.gguf]

Unpacks the zip to a temporary folder, puts its ``site/`` on the path the way
app/runtime_packs.py does, imports ``llama_cpp`` and starts the backend. With
``--model`` it also loads that GGUF with every layer offloaded and writes a
few tokens. The interpreter needs what the app build ships and the pack leaves
out (numpy, typing_extensions). Exit code 0 means every check passed.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("zip")
    ap.add_argument("--model", default="")
    ap.add_argument("--gpu-layers", type=int, default=-1)
    args = ap.parse_args(argv)

    work = Path(tempfile.mkdtemp(prefix="morkyn-pack-check-"))
    try:
        with zipfile.ZipFile(args.zip) as zf:
            names = zf.namelist()
            if "pack.json" not in names or not any(n.startswith("site/llama_cpp/") for n in names):
                print("FAIL: pack.json and site/llama_cpp/ expected")
                return 1
            zf.extractall(work)
        meta = json.loads((work / "pack.json").read_text(encoding="utf-8"))
        print("pack:", {k: meta.get(k) for k in ("id", "version", "accelerator", "os", "arch", "python_tag")})
        site = work / "site"
        libs = sorted(p.name for p in (site / "llama_cpp" / "lib").glob("*") if p.is_file())
        print("libraries:", libs)
        acc = str(meta.get("accelerator") or "")
        if acc in {"vulkan", "cuda"} and not any(acc in name.lower() for name in libs):
            print(f"FAIL: no {acc} library in the pack: it would run on the processor only")
            return 1
        licenses = sorted(p.parent.name for p in site.glob("*.dist-info/METADATA"))
        print("packages:", licenses)

        sys.path.insert(0, str(site))
        if os.name == "nt":
            for lib in list(site.glob("*/lib")) + list(site.glob("*/*/lib")):
                os.add_dll_directory(str(lib))
        import llama_cpp

        print("llama_cpp:", llama_cpp.__version__, "from", Path(llama_cpp.__file__).parent)
        llama_cpp.llama_backend_init()
        print("gpu offload:", bool(llama_cpp.llama_supports_gpu_offload()))
        print("system:", llama_cpp.llama_print_system_info().decode("utf-8", "replace").strip())
        if args.model:
            model = llama_cpp.Llama(model_path=args.model, n_ctx=2048, n_gpu_layers=args.gpu_layers, verbose=True)
            out = model("The river ran", max_tokens=12, temperature=0.0)
            text = out["choices"][0]["text"]
            print("generated:", repr(text))
            del model
            if not text.strip():
                print("FAIL: the model wrote nothing")
                return 1
        print("OK")
        return 0
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
