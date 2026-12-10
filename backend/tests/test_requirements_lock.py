"""生产镜像的依赖锁定文件 requirements.lock 与 pyproject.toml、本地 venv 保持一致。"""

import tomllib
from importlib import metadata
from pathlib import Path

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

ROOT = Path(__file__).resolve().parents[1]


def load_lock() -> dict[str, str]:
    pins = {}
    for line in (ROOT / "requirements.lock").read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        name, sep, version = line.partition("==")
        assert sep, f"必须写成 包名==版本：{line}"
        pins[canonicalize_name(name)] = version
    return pins


def runtime_requirements() -> list[Requirement]:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    return [Requirement(r) for r in project["dependencies"]]


def test_every_runtime_dependency_is_pinned_within_range():
    pins = load_lock()
    for req in runtime_requirements():
        name = canonicalize_name(req.name)
        assert name in pins, f"{req.name} 未写入 requirements.lock"
        assert req.specifier.contains(pins[name], prereleases=True), (
            f"{req.name}=={pins[name]} 不满足 pyproject 中的 {req.specifier}"
        )


def test_lock_matches_tested_venv():
    """锁定版本必须是本地跑测试时实际安装的版本。"""
    mismatched = {}
    for name, version in load_lock().items():
        try:
            installed = metadata.version(name)
        except metadata.PackageNotFoundError:
            mismatched[name] = (version, None)
            continue
        if installed != version:
            mismatched[name] = (version, installed)
    assert not mismatched, f"requirements.lock 与 venv 不一致（锁定, 已装）：{mismatched}"


def test_dev_only_packages_not_in_lock():
    pins = load_lock()
    for dev in ("pytest", "ruff", "httpx2"):
        assert dev not in pins
