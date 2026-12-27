#!/usr/bin/env python3
"""Preview or clear generated review caches, never editable data or delivery backups."""
import argparse
from pathlib import Path
import re

import assemble
from bundle import release_paths, sha256_file, verify_export, visible_markdown
import hwlib
import mdcheck
import project


GENERATED = re.compile(
    r"checks/(?:mdcheck\.json|visual-review\.html|visual/page-\d+\.json|crops/page-\d+(?:-from-\d+)?\.png)"
    r"|draft/(?:note\.md|manifest\.json|review-pages\.md|figures/p\d{3,}-\d{2,}\.png)"
)


def verify_delivery(work):
    state = work / "work"
    for name in ("review.md", "manifest.json"):
        path = state / name
        if path.resolve() != path or not path.is_file():
            raise ValueError(f"缺少交付文件或使用了链接 {path}")
    manifest = project.read(state / "manifest.json")
    if manifest["released"] is not True:
        raise ValueError("交付包未通过校验")
    verify_export(work, manifest)
    _, note = release_paths(work, manifest)
    if not mdcheck.check(note, manifest["pages"])["ok"]:
        raise ValueError("交付正文或图片引用无效")
    text = visible_markdown(hwlib.read_text(note))
    links = {m[1].strip() for m in hwlib.IMAGE_RE.finditer(text)}
    if links != {f"figures/{name}" for name in manifest["figures"]}:
        raise ValueError("交付裁图与清单不符")
    if manifest["source_digest"] != assemble.source_digest(work) or project.pending_inputs(work):
        raise ValueError("存在未交付的更改，请先核对并重新交付")


def candidates(cache):
    if cache.resolve() != cache:
        raise ValueError("缓存目录不可使用链接")
    files, folders = [], []
    # Check each directory before descending, including Windows junctions.
    pending = [cache] if cache.is_dir() else []
    while pending:
        directory = pending.pop()
        folders.append(directory)
        for path in directory.iterdir():
            if path.is_symlink() or path.resolve() != path:
                raise ValueError(f"缓存中存在链接 {path}")
            if path.is_dir():
                pending.append(path)
            elif GENERATED.fullmatch(path.relative_to(cache).as_posix()) and path.is_file():
                files.append(path)
    draft = cache / "draft/note.md"
    if draft in files and sha256_file(draft) != project.read(draft.with_name("manifest.json"))["md_sha256"]:
        raise ValueError("手动修改的草稿需要先另存")
    return files, folders


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", required=True)
    parser.add_argument("--apply", action="store_true", help="remove generated caches after verification")
    args = parser.parse_args()
    work = Path(args.work).expanduser().resolve()
    hwlib.require_project(work)
    try:
        cache = work / "work/.cache"
        files, folders = candidates(cache)
        size = sum(path.stat().st_size for path in files)
        print(f"{cache} · {len(files)} files · {hwlib.human_bytes(size)}")
        if not args.apply:
            print("dry run; --apply only removes generated caches after verifying the current delivery")
            return
        verify_delivery(work)
        for path in files:
            if path.resolve() != path:
                raise ValueError(f"缓存路径已变 {path}")
            path.unlink()
        for path in reversed(folders):
            if path.resolve() == path and not any(path.iterdir()):
                path.rmdir()
    except (OSError, KeyError, TypeError, AttributeError, ValueError) as exc:
        hwlib.fail(str(exc))


if __name__ == "__main__":
    main()
