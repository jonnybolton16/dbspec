"""Discover available Python versions."""

from json import dumps, load
from pathlib import Path
from platform import freedesktop_os_release
from re import fullmatch
from tomllib import loads
from urllib.request import urlopen


def discover_python_versions() -> list[str]:
    """Return a list of stable, available Python versions."""
    os_version = freedesktop_os_release()["VERSION_ID"]

    project_path = Path(__file__).resolve().parents[2] / "pyproject.toml"
    pyproject = loads(project_path.read_text())
    py_req = pyproject["project"]["requires-python"]
    match = fullmatch(r"\s*>=\s*(\d+)\.(\d+)\s*", py_req)
    if match is None:
        msg = f"Unsupported 'requires-python' in 'pyproject.toml': {py_req!r}"
        raise ValueError(msg)
    py_min = tuple(map(int, match.groups()))

    url = (
        "https://raw.githubusercontent.com/actions/"
        "python-versions/main/versions-manifest.json"
    )
    with urlopen(url) as response:
        py_releases = load(response)

    py_versions = set()
    for release in py_releases:
        if not release["stable"]:
            continue

        py_version = tuple(map(int, release["version"].split(".")[:2]))
        if py_version < py_min:
            continue

        if any(
            build["arch"] == "x64"
            and build["platform"] == "linux"
            and build["platform_version"] == os_version
            for build in release["files"]
        ):
            py_versions.add(py_version)

    if py_min not in py_versions:
        msg = (
            f"Minimum Python version {py_min[0]}.{py_min[1]} "
            f"is unavailable for Ubuntu {os_version}; "
        )
        if py_versions:
            min_available = min(py_versions)
            msg += (
                f"lowest available version above this is "
                f"{min_available[0]}.{min_available[1]}"
            )
        else:
            msg += "no versions above this are available"
        raise ValueError(msg)

    return [f"{major}.{minor}" for major, minor in sorted(py_versions)]


if __name__ == "__main__":
    print(dumps(discover_python_versions()))
