import os
import re
import socket
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path
from urllib.request import urlopen


def pick_device(exe):
    found = subprocess.run([exe, "--list-devices"], capture_output=True, timeout=30)
    match = re.search(r"(Vulkan\d+|CUDA\d+):[^\n]*NVIDIA", (found.stdout + found.stderr).decode(errors="replace"))
    return match.group(1) if match else "none"


@contextmanager
def launch(model, device, port, log, *extra):
    # CreateProcess rejects relative paths written with forward slashes.
    exe = str(Path(os.getenv("LLAMA_SERVER", ".tools/vk/llama-server.exe")).resolve())
    if not device:
        device = pick_device(exe)
    with socket.socket() as check:
        check.bind(("127.0.0.1", port))
    args = [exe, "-m", model, "--host", "127.0.0.1", "--port", str(port), "-lv", "4",
            "-ngl", "99" if device != "none" else "0", "--device", device, *extra]
    with open(log, "w") as f:
        proc = subprocess.Popen(args, stdout=f, stderr=f)
        try:
            for _ in range(360):
                if proc.poll() is not None:
                    raise RuntimeError(f"Server stopped. See {log}")
                try:
                    with urlopen(f"http://127.0.0.1:{port}/health", timeout=1):
                        break
                except OSError:
                    time.sleep(.25)
            else:
                raise TimeoutError(f"Check {log}")
            yield proc
        finally:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=15)


def embed_server():
    """Intent classifier. Set EMBED_DEVICE=none to keep it on the CPU."""
    return launch(os.getenv("EMBED_MODEL", ".tools/embed.gguf"), os.getenv("EMBED_DEVICE") or os.getenv("DEVICE"),
                  18082, "embed.log", "--embedding", "--pooling", "last", "-c", "1024", "-np", "1",
                  "-b", "1024", "-ub", "1024")


def chat_server():
    return launch(os.getenv("MODEL", ".tools/model.gguf"), os.getenv("DEVICE"),
                  18081, "server.log", "-c", "2048", "-np", "1", "-b", "128", "-ub", "128")


@contextmanager
def server():
    with embed_server(), chat_server() as proc:
        yield proc


if __name__ == "__main__":
    with server() as process:
        print("Ready. Chat 18081, intent classifier 18082", flush=True)
        process.wait()
