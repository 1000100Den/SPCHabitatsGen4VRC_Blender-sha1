"""Build from a clean staging directory, without the room generator."""
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

base = Path(__file__).resolve().parents[1]
out = base / "out"
out.mkdir(exist_ok=True)
with TemporaryDirectory() as tmp:
    stage = Path(tmp) / "extension"
    shutil.copytree(base / "extension", stage, ignore=shutil.ignore_patterns("__pycache__"))
    for package in ("colony_core", "blender_shell"):
        shutil.copytree(base / "src" / package, stage / "src" / package,
                        ignore=shutil.ignore_patterns("__pycache__"))
    (stage / "src/__init__.py").touch()
    shutil.copytree(base / "schema", stage / "schema")
    shutil.copy(base / "LICENSE", stage)
    # Last pre-rpds jsonschema line. pyrsistent supports a pure Python fallback.
    deps = Path(tmp) / "deps"
    subprocess.run([sys.executable, "-m", "pip", "install", "--target", str(deps),
                    "--no-compile", "--only-binary=:all:", "jsonschema==4.17.3",
                    "pyrsistent==0.20.0", "attrs==25.3.0"], check=True)
    shutil.copytree(deps, stage / "vendor", ignore=shutil.ignore_patterns(
        "bin", "Scripts", "*.so", "*.pyd", "tests", "__pycache__"))
    subprocess.run(["blender", "--command", "extension", "build",
                    "--output-dir", str(out)], cwd=stage, check=True)
