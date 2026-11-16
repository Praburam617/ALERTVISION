"""Checks that every required library imports correctly. Run from the project root."""
import importlib
import platform
import sys

print(f"Python   : {sys.version.split()[0]} ({platform.system()} {platform.release()})")

libs = [
    ("numpy", "numpy"),
    ("cv2", "OpenCV"),
    ("PIL", "Pillow"),
    ("torch", "PyTorch"),
    ("torchvision", "torchvision"),
    ("ultralytics", "Ultralytics (YOLOv8)"),
    ("facenet_pytorch", "facenet-pytorch (FaceNet)"),
    ("flask", "Flask"),
    ("cryptography", "cryptography"),
    ("pandas", "pandas"),
    ("sklearn", "scikit-learn"),
    ("matplotlib", "matplotlib"),
    ("pytest", "pytest"),
]

failed = 0
for module, label in libs:
    try:
        mod = importlib.import_module(module)
        print(f"OK {label:<28} {getattr(mod, '__version__', '')}")
    except Exception as err:
        failed += 1
        print(f"FAIL {label:<28} {err}")

try:
    import torch
    print(f"CUDA available: {torch.cuda.is_available()} (expected False on your laptop)")
except Exception:
    pass

print("\nRESULT:", "all libraries import correctly" if failed == 0 else f"{failed} problem(s) found")