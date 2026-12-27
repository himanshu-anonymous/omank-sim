from __future__ import annotations

import re
import shutil
import subprocess  # nosec B404 - only used below via list-form, shell=False, pinned args
import tempfile
from pathlib import Path

from robots.catalog.assets import get_builtin_robot_assets_root

SO101_REPO_URL = "https://github.com/TheRobotStudio/SO-ARM100.git"
SO101_REPO_REVISION = "fda892cba81032c46c40976a48c9ceadbf40a9ca"
WIDOWX_REPO_URL = "https://github.com/TrossenRobotics/trossen_arm_description.git"
WIDOWX_REPO_REVISION = "21d8b360c211c2ad8a065d8f462cbec0207626e7"
UNITREE_REPO_URL = "https://github.com/unitreerobotics/unitree_ros.git"
UNITREE_REPO_REVISION = "be7cab11443e37044c0b548a1073b0012f411133"
# Target directory -> (upstream package, mesh directory, model files). The packages
# also carry meshes for robot variants Omank does not use, so only the meshes
# these models reference are downloaded.
UNITREE_ASSETS = {
    "unitree_h1": ("h1_description", "meshes", ("urdf/h1.urdf", "mjcf/h1.xml")),
    "unitree_g1": ("g1_description", "meshes", ("g1_29dof.urdf", "g1_29dof.xml")),
    "unitree_go2": ("go2_description", "dae", ("urdf/go2_description.urdf",)),
}
_MESH_REFERENCE_RE = re.compile(r'\bfile(?:name)?="(?:[^"]*/)?([^"/]+\.(?:stl|dae))"', re.IGNORECASE)


def sync_robot_assets(target_dir: Path | None = None) -> None:
    """Sync SO101, WidowX and Unitree assets into backend static storage."""
    target_root = target_dir or get_builtin_robot_assets_root()
    target_root.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_root = Path(tmp_dir)

        so101_repo_path = tmp_root / "so101-repo"
        _clone_pinned_revision(SO101_REPO_URL, SO101_REPO_REVISION, so101_repo_path, sparse=True)
        _run_git(["sparse-checkout", "set", "--no-cone", "Simulation/SO101"], cwd=so101_repo_path)

        so101_target = target_root / "SO101"
        if so101_target.exists():
            shutil.rmtree(so101_target)
        shutil.copytree(so101_repo_path / "Simulation" / "SO101", so101_target)

        widowx_repo_path = tmp_root / "widowx-repo"
        _clone_pinned_revision(WIDOWX_REPO_URL, WIDOWX_REPO_REVISION, widowx_repo_path)

        widowx_target = target_root / "widowx"
        if widowx_target.exists():
            shutil.rmtree(widowx_target)
        shutil.copytree(widowx_repo_path, widowx_target, ignore=shutil.ignore_patterns(".git"))

        _sync_unitree_assets(tmp_root / "unitree-repo", target_root)


def _sync_unitree_assets(repo_path: Path, target_root: Path) -> None:
    _clone_pinned_revision(UNITREE_REPO_URL, UNITREE_REPO_REVISION, repo_path, sparse=True)
    models = [f"/robots/{package}/{model}" for package, _, names in UNITREE_ASSETS.values() for model in names]
    _run_git(["sparse-checkout", "set", "--no-cone", "/LICENSE", *models], cwd=repo_path)

    files = {
        target_name: [*names, *_referenced_meshes(repo_path / "robots" / package, mesh_dir, names)]
        for target_name, (package, mesh_dir, names) in UNITREE_ASSETS.items()
    }
    meshes = [
        f"/robots/{UNITREE_ASSETS[target_name][0]}/{file}" for target_name in files for file in files[target_name]
    ]
    _run_git(["sparse-checkout", "set", "--no-cone", "/LICENSE", *meshes], cwd=repo_path)

    for target_name, relative_paths in files.items():
        target = target_root / target_name
        if target.exists():
            shutil.rmtree(target)
        target.mkdir(parents=True)
        # BSD-3-Clause requires the licence to travel with the files.
        shutil.copy2(repo_path / "LICENSE", target / "LICENSE")
        for relative_path in relative_paths:
            destination = target / relative_path
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(repo_path / "robots" / UNITREE_ASSETS[target_name][0] / relative_path, destination)


def _referenced_meshes(package_dir: Path, mesh_dir: str, model_files: tuple[str, ...]) -> list[str]:
    names = {
        name
        for model in model_files
        for name in _MESH_REFERENCE_RE.findall((package_dir / model).read_text(encoding="utf-8"))
    }
    return [f"{mesh_dir}/{name}" for name in sorted(names)]


def _clone_pinned_revision(repo_url: str, revision: str, target_path: Path, sparse: bool = False) -> None:
    args = ["clone", "--depth", "1", "--filter=blob:none", "--no-checkout"]
    if sparse:
        args.append("--sparse")
    args.extend([repo_url, str(target_path)])
    _run_git(args)
    _run_git(["fetch", "--depth", "1", "origin", revision], cwd=target_path)
    _run_git(["checkout", "--detach", revision], cwd=target_path)


def _run_git(args: list[str], cwd: Path | None = None) -> None:
    git = shutil.which("git")
    if git is None:
        raise FileNotFoundError("git executable was not found")
    subprocess.run([git, *args], cwd=cwd, check=True)  # noqa: S603  # nosec B603 - list form, shell=False
