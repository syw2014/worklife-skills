#!/usr/bin/env python3
"""
Sync a skill from this repository (e.g. skills/reading/epub-maker) to local
Agent skill directories (~/.agents/skills, ~/.workbuddy/skills) and optionally
package a clean .zip for SkillHub / WorkBuddy marketplace upload.
"""

import argparse
import os
import shutil
import zipfile


def ignore_junk(directory, files):
    return [f for f in files if f in ("__pycache__", ".DS_Store") or f.endswith(".pyc")]


def sync_dir(src: str, dst: str):
    if os.path.exists(dst):
        shutil.rmtree(dst)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.copytree(src, dst, ignore=ignore_junk)
    print(f"Synced -> {dst}")


def build_zip(skill_dir: str, out_dir: str) -> str:
    slug = os.path.basename(os.path.abspath(skill_dir))
    os.makedirs(out_dir, exist_ok=True)
    zip_path = os.path.join(out_dir, f"{slug}.zip")
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for root, dirs, files in os.walk(skill_dir):
            dirs[:] = [d for d in sorted(dirs) if d != "__pycache__"]
            for fn in sorted(files):
                if fn == ".DS_Store" or fn.endswith(".pyc"):
                    continue
                full = os.path.join(root, fn)
                rel = os.path.join(slug, os.path.relpath(full, skill_dir))
                zf.write(full, rel)
    print(f"Packaged -> {zip_path} ({os.path.getsize(zip_path) / 1024:.1f} KB)")
    return zip_path


def main():
    parser = argparse.ArgumentParser(description="Sync and package a skill from worklife-skills.")
    parser.add_argument("skill_path", help="Path to skill folder (e.g. skills/reading/epub-maker)")
    parser.add_argument("--zip-out", default="", help="Optional output folder for <slug>.zip")
    parser.add_argument(
        "--targets",
        nargs="*",
        default=["~/.agents/skills", "~/.workbuddy/skills"],
        help="Local Agent skill root directories to sync into",
    )
    args = parser.parse_args()

    skill_dir = os.path.abspath(args.skill_path)
    if not os.path.isfile(os.path.join(skill_dir, "SKILL.md")):
        raise SystemExit(f"Error: SKILL.md not found in {skill_dir}")

    slug = os.path.basename(skill_dir)
    for root in args.targets:
        root_exp = os.path.expanduser(root)
        if os.path.exists(root_exp):
            sync_dir(skill_dir, os.path.join(root_exp, slug))

    if args.zip_out:
        build_zip(skill_dir, os.path.abspath(args.zip_out))


if __name__ == "__main__":
    main()
