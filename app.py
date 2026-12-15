import os
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CPP_DIR = ROOT / "cpp_engine"
GRAPH_DIR = ROOT / "data" / "compiled_graph"


def ensure_cpp_engine() -> None:
    if list(CPP_DIR.glob("nexus_engine*.so")):
        return
    build_dir = Path(tempfile.gettempdir()) / "nexus_build"
    print("[nexus] Building C++17 mmap CSR engine...", flush=True)
    subprocess.run(
        ["cmake", "-S", str(ROOT), "-B", str(build_dir), "-DCMAKE_BUILD_TYPE=Release"],
        check=True,
    )
    subprocess.run(
        ["cmake", "--build", str(build_dir), "--target", "nexus_engine", "-j"],
        check=True,
    )


def ensure_graph_snapshot() -> None:
    if (GRAPH_DIR / "fwd_offsets.bin").exists() and (GRAPH_DIR / "as_topology.json").exists():
        return
    url = os.environ.get("GRAPH_TAR_URL", "").strip()
    if not url:
        raise RuntimeError(
            "GRAPH_TAR_URL Space variable is not set and data/compiled_graph/ is empty."
        )

    GRAPH_DIR.mkdir(parents=True, exist_ok=True)
    archive_path = Path(tempfile.gettempdir()) / "nexus_graph.tar.gz"
    print(f"[nexus] Downloading graph snapshot from {url} ...", flush=True)
    urllib.request.urlretrieve(url, archive_path)

    print("[nexus] Extracting CSR binaries & AS topology...", flush=True)
    with tarfile.open(archive_path, "r:gz") as tar:
        tar.extractall(path=GRAPH_DIR)
    archive_path.unlink(missing_ok=True)


ensure_cpp_engine()
ensure_graph_snapshot()

# Import backend only after the C++ .so and CSR binaries exist on disk
import gradio as gr
import uvicorn
from backend.app import app as fastapi_app

# Mount a minimal Gradio page at /gradio for SDK compatibility while keeping / on your Canvas UI
with gr.Blocks(title="Project Nexus Status") as status_blocks:
    gr.Markdown("### Project Nexus API is running. Open `/` for the interactive Canvas UI.")

app = gr.mount_gradio_app(fastapi_app, status_blocks, path="/gradio")

if __name__ == "__main__":
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=int(os.environ.get("PORT", "7860")),
    )