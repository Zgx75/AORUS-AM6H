import os
import re
import socket
import subprocess
import time
from contextlib import contextmanager
from urllib.request import urlopen
from assistant import ENDPOINT


@contextmanager
def server():
    exe = os.getenv("LLAMA_SERVER", ".tools/vk/llama-server.exe")
    model = os.getenv("MODEL", ".tools/model.gguf")
    device = os.getenv("DEVICE")
    if not device:
        found = subprocess.run([exe, "--list-devices"], capture_output=True, timeout=30)
        devices = (found.stdout + found.stderr).decode(errors="replace")
        match = re.search(r"(Vulkan\d+|CUDA\d+):[^\n]*NVIDIA", devices)
        device = match.group(1) if match else "none"
    with socket.socket() as check:
        check.bind(("127.0.0.1", 18081))
    args = [exe, "-m", model, "--host", "127.0.0.1", "--port", "18081",
            "-lv", "4", "-c", "2048", "-np", "1", "-b", "128", "-ub", "128",
            "-ngl", "99" if device != "none" else "0", "--device", device]
    with open("server.log", "w") as f:
        proc = subprocess.Popen(args, stdout=f, stderr=f)
        try:
            for _ in range(180):
                if proc.poll() is not None:
                    raise RuntimeError("Server stopped. See server.log")
                try:
                    with urlopen(ENDPOINT+"/health", timeout=1):
                        break
                except OSError:
                    time.sleep(.5)
            else:
                raise TimeoutError("Check server.log")
            yield proc
        finally:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=15)


if __name__ == "__main__":
    with server() as process:
        print("Ready", ENDPOINT, flush=True)
        process.wait()
