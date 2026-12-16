"""Release archive, split and merge"""
from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

from smoke_support import assemble_and_check, check, fixture, ingest, run, write_fragment


def check_repackaging(root: Path, scans: Path) -> None:
    from PIL import Image

    def package(*args: str, into: Path) -> list[Path]:
        result = run("package.py", *map(str, args), "--into", str(into))
        return [Path(path) for path in json.loads(result.stdout)["outputs"]]

    sources = []
    for number, color in enumerate(("black", "red"), 1):
        project = ingest(root, scans, f"源笔记{number}")
        write_fragment(project, 1, f"正文 {number}[^a]。\n\n![图](figures/shared.png)")
        write_fragment(project, 2, f"[^a]: 注释 {number}[^b]。\n    续行\n\n[^b]: 补充\n\n<!-- 存疑: 检查数字 -->")
        Image.new("RGB", (10, 10), color).save(project / "draft" / "figures" / "shared.png")
        assemble_and_check(project)
        run("finalize.py", "--work", str(project))
        sources.append(project / "final")

    check((sources[0] / "README.md").is_file(), "release entry missing")
    (sources[0] / "README.md").unlink()  # Legacy bundle fixture.
    library = root / "library"
    first, = package("archive", sources[0], into=library)
    second, = package("archive", sources[0], into=library)
    check(second.name == first.name + " (1)", "archive collision was not resolved")
    check(not (sources[0] / "README.md").exists(), "archiving modified the legacy bundle")
    check(first.joinpath("note.md").read_bytes() == sources[0].joinpath("note.md").read_bytes(),
          "archiving changed the transcript")
    moved = first.rename(root / "moved")
    (part, reordered) = package("split", moved, "--part", "1", "单页", "--part", "2,1", "换序", into=library)
    body = part.joinpath("note.md").read_text(encoding="utf-8")
    check("[^a]: 注释 1[^b]。" in body and "    续行" in body and "[^b]: 补充" in body,
          "split lost a cross-page or nested footnote definition")
    check("检查数字" not in part.joinpath("review.md").read_text(encoding="utf-8"),
          "split carried an unrelated review item")
    check("**p1** doubt" in reordered.joinpath("review.md").read_text(encoding="utf-8"),
          "split did not remap review page numbers")
    check(part.joinpath("figures/shared.png").is_file(), "image failed after moving source bundle")

    merged, = package("merge", part, sources[1], "--title", "合并", into=library)
    body = merged.joinpath("note.md").read_text(encoding="utf-8")
    check("正文 1[^source-1-a]" in body and "正文 2[^source-2-a]" in body, "footnote names collided")
    check(merged.joinpath("figures/source-1/shared.png").read_bytes()
          != merged.joinpath("figures/source-2/shared.png").read_bytes(), "same-name images were overwritten")
    meta = json.loads(merged.joinpath("manifest.json").read_text(encoding="utf-8"))
    check([record["origin"]["page"] for record in meta["fragments"]] == [1, 1, 2], "original pages were lost")
    check(meta["fragments"][0]["origin"]["md_sha256"]
          == json.loads(moved.joinpath("manifest.json").read_text(encoding="utf-8"))["md_sha256"],
          "nested reorganization did not preserve the original source")
    check([record["file"] for record in json.loads(part.joinpath("manifest.json").read_text(encoding="utf-8"))["original_inputs"]]
          == ["scan-1.png"], "split included unrelated input scans")

    entries = set(library.iterdir())
    for pages in ("9", "2-1", "1,1"):
        run("package.py", "split", str(moved), "--part", "1", "有效段", "--part", pages,
            "无效段", "--into", str(library), expect=2)
    check(set(library.iterdir()) == entries, "failed split left partial output")
    check(moved.joinpath("figures/shared.png").is_file(), "failed split modified source")
    broken = root / "broken"
    shutil.copytree(moved, broken)
    broken.joinpath("figures/shared.png").unlink()
    run("package.py", "archive", str(broken), "--into", str(library), expect=2)
    check(set(library.iterdir()) == entries, "missing figure left a partial archive")
    shutil.copy2(moved / "figures/shared.png", broken / "figures/shared.png")
    changed = broken / "note.md"
    changed.write_text(changed.read_text(encoding="utf-8").replace("[^b]: 补充", "无定义"),
                       encoding="utf-8", newline="\n")
    manifest = broken / "manifest.json"
    meta = json.loads(manifest.read_text(encoding="utf-8"))
    meta["md_sha256"] = hashlib.sha256(changed.read_bytes()).hexdigest()
    manifest.write_text(json.dumps(meta), encoding="utf-8")
    failure = run("package.py", "merge", str(moved), str(broken), "--title", "失败",
                  "--into", str(library), expect=2)
    check("missing footnote definition" in failure.stderr, "undefined footnote was not diagnosed")
    check(set(library.iterdir()) == entries, "failed merge modified library")


def check_packages() -> None:
    with fixture() as (root, scans):
        check_repackaging(root, scans)


def main() -> None:
    check_packages()
    print("ok: Release archive, split and merge")


if __name__ == "__main__":
    main()
