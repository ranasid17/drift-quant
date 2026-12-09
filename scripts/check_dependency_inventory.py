"""Verify dependency discovery, project pins, and optionally installed versions."""
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
import re
import sys
import tomllib


def canonical(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def check(root, installed=False):
    locked = (root / "requirements.lock").read_bytes()
    if (root / "requirements.txt").read_bytes() != locked:
        raise ValueError("Dependency inventory differs from requirements.lock; review the lock/hashes, then run python scripts/check_dependency_inventory.py --write")
    pins = {}
    for name, pin in re.findall(r"^([\w.-]+)==([^\s\\]+)", locked.decode(), re.M):
        name = canonical(name)
        if name in pins:
            raise ValueError(f"Duplicate locked dependency: {name}")
        pins[name] = pin
    if not pins:
        raise ValueError("Empty dependency lock")
    project = tomllib.loads((root / "pyproject.toml").read_text())
    for requirement in project["build-system"]["requires"] + project["project"]["dependencies"]:
        match = re.fullmatch(r"([\w.-]+)==([^\s;]+)", requirement)
        if not match or pins.get(canonical(match[1])) != match[2]:
            raise ValueError(f"Project pin differs from installation lock: {requirement}")
    if installed:
        for name, pin in pins.items():
            try:
                actual = version(name)
            except PackageNotFoundError:
                raise ValueError(f"Locked dependency is not installed: {name}") from None
            if actual != pin:
                raise ValueError(f"Installed dependency differs from lock: {name} expected {pin}, found {actual}")
    return pins


def main():
    root = Path(__file__).resolve().parents[1]
    if sys.argv[1:] == ["--write"]:
        (root / "requirements.txt").write_bytes((root / "requirements.lock").read_bytes())
    elif sys.argv[1:] not in ([], ["--installed"]):
        raise SystemExit("Usage: python scripts/check_dependency_inventory.py [--write|--installed]")
    try:
        check(root, installed=sys.argv[1:] == ["--installed"])
    except ValueError as error:
        raise SystemExit(str(error)) from None


if __name__ == "__main__":
    main()
