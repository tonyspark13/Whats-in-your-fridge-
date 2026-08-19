#!/usr/bin/env python3
"""Build a redistributable, network-independent release archive."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
from datetime import date
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend" / "next-app"
DIST = ROOT / "dist"


def copy_runtime_modules(destination: Path) -> None:
    app_source = ROOT / "backend" / "app"
    app_destination = destination / "backend" / "app"
    services_destination = app_destination / "services"
    services_destination.mkdir(parents=True)
    shutil.copy2(app_source / "__init__.py", app_destination / "__init__.py")
    shutil.copy2(app_source / "repository.py", app_destination / "repository.py")
    for name in ("__init__.py", "ingredient_normalizer.py", "normalization.py", "scoring.py", "seafood.py"):
        shutil.copy2(app_source / "services" / name, services_destination / name)


def package_database(source: Path, destination: Path, include_user_data: bool) -> dict[str, int]:
    shutil.copy2(source, destination)
    with sqlite3.connect(destination) as conn:
        if not include_user_data:
            conn.execute("DELETE FROM cooking_sessions")
            conn.commit()
        counts = {
            "recipes": conn.execute("SELECT COUNT(*) FROM recipes").fetchone()[0],
            "ingredients": conn.execute("SELECT COUNT(*) FROM ingredients").fetchone()[0],
            "sessions": conn.execute("SELECT COUNT(*) FROM cooking_sessions").fetchone()[0],
        }
        integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
        if integrity != "ok":
            raise RuntimeError(f"SQLite integrity check failed: {integrity}")
        if not include_user_data:
            conn.execute("VACUUM")
    return counts


def file_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_release(version: str, skip_frontend_build: bool, include_user_data: bool = False) -> tuple[Path, Path]:
    if not skip_frontend_build:
        subprocess.run(["pnpm", "run", "build"], cwd=FRONTEND, check=True)
    web_output = FRONTEND / "out"
    if not web_output.joinpath("index.html").is_file():
        raise RuntimeError("前端静态产物不存在，请先运行前端生产构建")

    data_suffix = "-testdata" if include_user_data else ""
    package_name = f"kitchen-intelligence-toolbox-offline-{version}{data_suffix}"
    package_dir = DIST / package_name
    if package_dir.exists():
        shutil.rmtree(package_dir)
    package_dir.mkdir(parents=True)

    shutil.copy2(ROOT / "offline_server.py", package_dir / "offline_server.py")
    shutil.copy2(ROOT / "start.command", package_dir / "start.command")
    shutil.copy2(ROOT / "start.bat", package_dir / "start.bat")
    os.chmod(package_dir / "start.command", 0o755)
    copy_runtime_modules(package_dir)
    shutil.copytree(web_output, package_dir / "web")
    (package_dir / "data").mkdir()
    shutil.copy2(ROOT / "data" / "recipes.seed.json", package_dir / "data" / "recipes.seed.json")
    counts = package_database(
        ROOT / "backend" / "kitchen.db",
        package_dir / "data" / "kitchen.db",
        include_user_data,
    )
    shutil.copy2(ROOT / "OFFLINE_README.md", package_dir / "README.md")
    if include_user_data:
        (package_dir / "TEST_DATA_NOTICE.md").write_text(
            "# 测试数据说明\n\n"
            "此版本包含打包者提供的 SQLite 测试数据，包括既有烹饪记录。\n"
            "启动后会复制到 `user-data/kitchen.db`，测试者的后续操作不会修改内置原始数据库。\n\n"
            f"- 菜谱：{counts['recipes']}\n"
            f"- 食材：{counts['ingredients']}\n"
            f"- 既有烹饪记录：{counts['sessions']}\n",
            encoding="utf-8",
        )

    manifest_files = sorted(
        path.relative_to(package_dir).as_posix()
        for path in package_dir.rglob("*")
        if path.is_file() and path.name != "manifest.json"
    )
    manifest = {
        "name": "Kitchen Intelligence Toolbox Offline",
        "version": version,
        "built_on": date.today().isoformat(),
        "minimum_python": "3.9",
        "includes_user_test_data": include_user_data,
        "database": counts,
        "files": {name: file_hash(package_dir / name) for name in manifest_files},
    }
    (package_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    archive = Path(shutil.make_archive(str(DIST / package_name), "zip", DIST, package_name))
    return package_dir, archive


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", default="1.0.0")
    parser.add_argument("--skip-frontend-build", action="store_true")
    parser.add_argument(
        "--include-user-data",
        action="store_true",
        help="保留当前 SQLite 中的烹饪记录，并生成带 -testdata 后缀的测试包",
    )
    args = parser.parse_args()
    package_dir, archive = build_release(args.version, args.skip_frontend_build, args.include_user_data)
    print(f"Release directory: {package_dir}")
    print(f"Release archive: {archive}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
