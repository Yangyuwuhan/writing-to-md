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
        run("flow.py", "plan", "--work", project, "--workers", "2")
        Image.new("RGB", (900, 1200), color).save(project / "work/pages/page-001.png")
        write_fragment(project, 1, [f"正文 {number}[^a]。", {"image":[10,20,800,900]},
                                    r"示例 `[^a]` 和 \[^a]。"])
        write_fragment(project, 2, [
            {"text": f"[^a]: 注释 {number}[^b]。\n    续行\n\n[^b]: 补充", "doubt":"检查数字"},
            "取 $x=2$。", {"annotation": f"代入 {number}", "target": "$x=2$", "label": ""},
        ])
        assemble_and_check(project)
        run("finalize.py", "--work", str(project))
        sources.append(project / "final")

    check((sources[0] / "README.md").is_file(), "release entry missing")
    crop = next((sources[0]/"figures").glob("*.png")).name
    library = root / "library"
    first, = package("archive", sources[0], into=library)
    second, = package("archive", sources[0], into=library)
    check(second.name == first.name + " (1)", "archive collision was not resolved")
    check((sources[0] / "README.md").exists(), "archiving modified the bundle")
    check(first.joinpath("note.md").read_bytes() == sources[0].joinpath("note.md").read_bytes(),
          "archiving changed the transcript")
    moved = first.rename(root / "moved")
    part, reordered, second_page = package("split", moved, "--part", "1", "单页", "--part", "2,1", "换序",
                                          "--part", "2", "含批注", into=library)
    body = part.joinpath("note.md").read_text(encoding="utf-8")
    check("[^a]: 注释 1[^b]。" in body and "    续行" in body and "[^b]: 补充" in body,
          "split lost a cross-page or nested footnote definition")
    check("[^p2-a1]" not in body, "split copied an unrelated arrow footnote")
    for output in (second_page, reordered):
        text = (output / "note.md").read_text(encoding="utf-8")
        check("$x=2$[^p2-a1]。" in text and text.count("[^p2-a1]:") == 1 and "代入 1" in text,
              "split failed to keep a generated footnote and its definition together")
    check("检查数字" not in part.joinpath("review.md").read_text(encoding="utf-8"),
          "split carried an unrelated review item")
    check("**p1** · `blocks[0]`" in reordered.joinpath("review.md").read_text(encoding="utf-8"),
          "split did not remap review page numbers")
    check(json.loads((reordered / "manifest.json").read_bytes())["boundaries"] == [],
          "reversing the page order kept a stale boundary")
    check(part.joinpath(f"figures/{crop}").is_file(), "image failed after moving source bundle")

    merged, = package("merge", part, sources[1], "--title", "合并", into=library)
    body = merged.joinpath("note.md").read_text(encoding="utf-8")
    check("正文 1[^source-1-a]" in body and "正文 2[^source-2-a]" in body, "footnote names collided")
    check(body.count(r"示例 `[^a]` 和 \[^a]。") == 2, "merge rewrote a literal footnote")
    combined, = package("merge", second_page, sources[1], "--title", "同名脚注", into=library)
    combined_body = (combined / "note.md").read_text(encoding="utf-8")
    for number in (1, 2):
        marker = f"[^source-{number}-p2-a1]"
        check("$x=2$" + marker + "。" in combined_body and combined_body.count(marker + ":") == 1,
              "merge lost or collided generated footnote IDs")
    check(merged.joinpath(f"figures/source-1/{crop}").read_bytes()
          != merged.joinpath(f"figures/source-2/{crop}").read_bytes(), "same-name images were overwritten")
    meta = json.loads(merged.joinpath("manifest.json").read_text(encoding="utf-8"))
    check(meta["boundaries"] == [[2, 3]], "merged handoff order was not preserved")
    check([q["page"] for q in meta["questions"]] == [3], "merged doubt page")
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
    check(moved.joinpath(f"figures/{crop}").is_file(), "failed split modified source")
    broken = root / "broken"
    shutil.copytree(moved, broken)
    broken.joinpath(f"figures/{crop}").unlink()
    run("package.py", "archive", str(broken), "--into", str(library), expect=2)
    check(set(library.iterdir()) == entries, "missing figure left a partial archive")
    broken.joinpath(f"figures/{crop}").write_bytes(b"modified")
    run("package.py", "archive", str(broken), "--into", str(library), expect=2)
    check(set(library.iterdir()) == entries, "modified figure left a partial archive")
    shutil.copy2(moved / f"figures/{crop}", broken / f"figures/{crop}")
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
