# Copyright (c) 2026 Kevin J. Rice
"""Check the maturin wheel: its build settings, its contents, its workflow and the module in use."""

from __future__ import annotations

import importlib
import os
import re
import tomllib
import zipfile
from pathlib import Path

import pyrmathconv as rc
from pyrmathconv import _functions

# The compiled module has only a .pyi stub in the source tree, so import it by name at run time.
_native_pyo3 = importlib.import_module("pyrmathconv._native_pyo3")
REPO = Path(__file__).resolve().parents[2]
WHEEL_VAR = "RICEMATH_CONV_WHEEL"
# The platforms of the wheels workflow before the switch to maturin: (runner, architecture).
PLATFORMS = {
    ("ubuntu-24.04", "x86_64"),
    ("ubuntu-24.04-arm", "aarch64"),
    ("macos-15-intel", "x86_64"),
    ("macos-15", "arm64"),
    ("windows-2022", "AMD64"),
}


def test_installed_wheel_uses_compiled_module() -> None:
    """Given the installed wheel, the compiled module is used.

    `import pyrmathconv` loads pyrmathconv._native_pyo3.
    """
    path = Path(_native_pyo3.__file__ or "")
    assert path.parent == Path(rc.__file__ or "").parent, path
    assert path.suffix == ".pyd" or ".abi3." in path.name, path
    assert path.suffix in {".so", ".pyd"}, path
    assert REPO / "python" not in path.parents, f"{path} is the source tree, not the wheel"
    for name in _functions.PUBLIC:
        assert getattr(rc, name) is getattr(_native_pyo3, name), name
    assert rc.ConvError is _native_pyo3.ConvError


def test_wheel_contents_and_abi3_tag() -> None:
    """Given the wheel, it holds the pyo3 module, the ctypes layer and the stubs (cp311-abi3)."""
    given = os.environ.get(WHEEL_VAR)
    assert given, f"{WHEEL_VAR} must name the built wheel"
    wheel = Path(given)
    pattern = r"pyrmathconv-0\.1\.1-cp311-abi3-[A-Za-z0-9_.]+\.whl"
    assert re.fullmatch(pattern, wheel.name), wheel.name
    with zipfile.ZipFile(wheel) as archive:
        names = set(archive.namelist())
        tags = archive.read("pyrmathconv-0.1.1.dist-info/WHEEL").decode()
    assert any(re.fullmatch(r"pyrmathconv/_native_pyo3\.(abi3\.so|pyd)", name) for name in names), (
        names
    )
    for name in (
        "pyrmathconv/__init__.py",
        "pyrmathconv/_native.py",
        "pyrmathconv/_functions.py",
        "pyrmathconv/_errors.py",
        "pyrmathconv/__init__.pyi",
        "pyrmathconv/_native_pyo3.pyi",
        "pyrmathconv/py.typed",
    ):
        assert name in names, name
    assert any(name.startswith("pyrmathconv/_lib/") for name in names), (
        "no C library for the ctypes layer"
    )
    assert "Tag: cp311-abi3-" in tags, tags


def test_pyproject_builds_with_maturin() -> None:
    """Given python/pyproject.toml, the backend is maturin with pyo3 bindings and module name."""
    data = tomllib.loads((REPO / "python" / "pyproject.toml").read_text(encoding="utf-8"))
    assert data["build-system"]["build-backend"] == "maturin"
    assert any(req.startswith("maturin") for req in data["build-system"]["requires"])
    maturin = data["tool"]["maturin"]
    assert maturin["bindings"] == "pyo3"
    assert maturin["module-name"] == "pyrmathconv._native_pyo3"
    assert "setuptools" not in data.get("tool", {})
    manifest = (REPO / "python" / maturin["manifest-path"]).read_text(encoding="utf-8")
    assert 'features = ["abi3-py311", "extension-module"]' in manifest


def test_wheels_workflow_builds_without_publishing() -> None:
    """Given wheels.yml, it uses maturin-action on the same platforms, no publish, no secret."""
    text = (REPO / ".github" / "workflows" / "wheels.yml").read_text(encoding="utf-8")
    assert re.search(r"uses: PyO3/maturin-action@[0-9a-f]{40} ", text)
    assert "cibuildwheel" not in text
    found = set(re.findall(r"- \{ os: ([\w.-]+), arch: (\w+)", text))
    assert found == PLATFORMS, found
    lowered = text.lower()
    for word in ("publish", "secrets.", "upload_url", "twine", "pypi"):
        assert word not in lowered.replace("no publish step", ""), word
    assert "command: build" in text


def test_docs_name_the_compiled_module() -> None:
    """Given docs/python.md, it says the wheel uses the pyo3 module and notes the call overhead."""
    text = (REPO / "docs" / "python.md").read_text(encoding="utf-8")
    assert "pyrmathconv._native_pyo3" in text
    assert "maturin" in text
    assert re.search(r"call overhead", text, re.IGNORECASE)
    assert "ctypes" in text
