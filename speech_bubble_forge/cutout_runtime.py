import importlib
import importlib.util
import shutil
import subprocess
import sys
import threading

_install_lock = threading.Lock()


def can_install():
    return not getattr(sys, "frozen", False) and importlib.util.find_spec("onnxruntime") is None


def ensure_runtime(runtime_status):
    with _install_lock:
        available, _, reason = runtime_status()
        if available:
            return
        if not can_install():
            raise RuntimeError(reason or "The installed ONNX Runtime could not be loaded.")
        if importlib.util.find_spec("pip") is not None:
            command = [sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "--no-input"]
        elif uv := shutil.which("uv"):
            command = [uv, "pip", "install", "--python", sys.executable]
        else:
            raise RuntimeError("No pip or uv installer is available for this Python environment.")
        command.extend(["--only-binary", ":all:", "onnxruntime>=1.20,<2"])
        try:
            subprocess.run(command, check=True, stdin=subprocess.DEVNULL,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except (OSError, subprocess.CalledProcessError) as exc:
            raise RuntimeError("ONNX Runtime setup failed. Check the app log and retry.") from exc
        importlib.invalidate_caches()
        available, _, reason = runtime_status()
        if not available:
            raise RuntimeError(reason or "Restart the app to load ONNX Runtime.")
