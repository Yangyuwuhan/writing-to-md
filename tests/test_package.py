"""Release archive, split and merge."""
from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path
from urllib.parse import quote

from smoke_support import assemble_and_check, check, check_delivery, fixture, ingest, run, write_fragment


def note(folder: Path) -> Path:
    return folder / (folder.name + ".md")


def state(folder: Path) -> Path:
    return folder.parent / "work" / folder.name


def metadata(folder: Path) -> dict:
    return json.loads((state(folder) / "manifest.json").read_bytes())


def review(folder: Path) -> str:
    return (state(folder) / "review.md").read_text(encoding="utf-8")


def package(*args: str | Path, into: Path) -> list[Path]:
    result = run("package.py", *args, "--into", into)
    outputs = [Path(path) for path in json.loads(result.stdout)["outputs"]]
    for folder in outputs:
        expected = {note(folder).name, "figures"}
        if "--keep-json" in args:
            expected.add("json")
        check(folder.parent == into.resolve() and {p.name for p in folder.iterdir()} == expected,
              f"unexpected output layout: {folder}")
        check({p.name for p in state(folder).iterdir()} == {"manifest.json", "review.md"}, "audit files missing")
        data = metadata(folder)
        check(data["output_name"] == data["title"] == folder.name and data["source_note"] == note(folder).name,
              "name mismatch")
        check(quote(f"../../{folder.name}/{note(folder).name}") in review(folder), "broken review link")
        check({p.name for p in (folder / "figures").iterdir()} == set(data["figures"]), "wrong figure list")
        if "--keep-json" in args:
            files = {f"page-{page:03d}.json" for page in range(1, data["pages"] + 1)}
            check({p.name for p in (folder / "json").iterdir()} == files == set(data["json_files"]), "wrong JSON list")
        else:
            check(data["json_files"] == {}, "archive still expects JSON files")
    return outputs


def check_repackaging(root: Path, scans: Path) -> None:
    from PIL import Image

    sources, arrays = [], []
    for number, color in enumerate(("black", "red"), 1):
        project = ingest(root, scans, f"源笔记{number}")
        run("flow.py", "plan", "--work", project, "--workers", "2", "--target-pages", "1")
        Image.new("RGB", (900, 1200), color).save(project / "work/pages/page-001.png")
        pages = [
            [f"正文 {number}[^a]。", {"image": [10, 20, 800, 900]}, {"image": [10, 20, 800, 900]},
             {"image": [15, 30, 360, 470]}, r"示例 `[^a]` 和 \[^a]。"],
            [{"text": f"[^a]: 注释 {number}[^b]。\n    续行\n\n[^b]: 补充", "doubt": "检查数字"},
             "取 $x=2$。", {"annotation": f"代入 {number}", "target": "$x=2$", "label": ""}],
        ]
        for page, blocks in enumerate(pages, 1):
            write_fragment(project, page, blocks)
        arrays.append([json.dumps(blocks).encode() for blocks in pages])
        assemble_and_check(project)
        options = ["--keep-json"] if number == 2 else []
        result = json.loads(run("finalize.py", "--work", project, *options).stdout)
        sources.append(check_delivery(project, result, keep_json=bool(options)).parent)

    crop = "p001-01.png"
    library = root / "library"
    first, = package("archive", sources[0], into=library)
    second, = package("archive", sources[0].parent, "--keep-json", into=library)
    check(second.name == first.name + " (2)", "archive collision was not resolved")
    check(note(first).read_bytes() == note(second).read_bytes() == note(sources[0]).read_bytes(),
          "archiving modified the bundle or changed the transcript")
    check((second / "json/page-001.json").read_bytes() == arrays[0][0], "workspace JSON was reserialized")
    check(not (sources[0] / "json").exists(), "archiving added JSON to the source")
    moved = first.rename(root / "moved")
    detached, = package("split", moved, "--part", "1", "已移动", into=library)
    check((detached / f"figures/{crop}").is_file() and "[^b]: 补充" in note(detached).read_text(encoding="utf8"),
          "moving only the exported folder lost images or cross-page footnotes")
    check(metadata(detached)["visual_review"]["mode"] == "unknown", "invented review records for detached note")
    part, reordered, second_page = package("split", second, "--part", "1", "单页", "--part", "2,1", "换序",
                                          "--part", "2", "含批注", "--keep-json", into=library)
    body = note(part).read_text(encoding="utf-8")
    check("[^a]: 注释 1[^b]。" in body and "    续行" in body and "[^b]: 补充" in body,
          "split lost a cross-page or nested footnote definition")
    check("[^p2-a1]" not in body, "split copied an unrelated arrow footnote")
    for output in (second_page, reordered):
        text = note(output).read_text(encoding="utf-8")
        check("$x=2$[^p2-a1]。" in text and text.count("[^p2-a1]:") == 1 and "代入 1" in text,
              "split failed to keep a generated footnote and its definition together")
    check("检查数字" not in review(part), "split carried an unrelated review item")
    check("**p1** · `blocks[0]`" in review(reordered), "split did not remap review page numbers")
    check(metadata(reordered)["boundaries"] == [], "reversing the page order kept a stale boundary")
    check(metadata(second_page)["figures"] == {}, "a page without images acquired a crop")
    check(set(metadata(reordered)["figures"]) == {"p002-01.png", "p002-02.png"}
          and note(reordered).read_text(encoding="utf8").count("figures/p002-01.png") == 2,
          "reordering failed to remap and deduplicate images")
    check([p.read_bytes() for p in sorted((reordered / "json").iterdir())] == arrays[0][::-1],
          "split did not preserve the selected page arrays in order")

    merged, = package("merge", part, sources[1], "--title", "合并", "--keep-json", into=library)
    body = note(merged).read_text(encoding="utf-8")
    check("正文 1[^source-1-a]" in body and "正文 2[^source-2-a]" in body, "footnote names collided")
    check(body.count(r"示例 `[^a]` 和 \[^a]。") == 2, "merge rewrote a literal footnote")
    combined, = package("merge", second_page, sources[1], "--title", "同名脚注", into=library)
    combined_body = note(combined).read_text(encoding="utf-8")
    for number in (1, 2):
        marker = f"[^source-{number}-p2-a1]"
        check("$x=2$" + marker + "。" in combined_body and combined_body.count(marker + ":") == 1,
              "merge lost or collided generated footnote IDs")
    check(merged.joinpath("figures/p001-01.png").read_bytes()
          != merged.joinpath("figures/p002-01.png").read_bytes(), "same-name images were overwritten")
    check([p.read_bytes() for p in sorted((merged / "json").iterdir())] == arrays[0][:1] + arrays[1],
          "merge dropped or changed source arrays")
    meta = metadata(merged)
    check(meta["boundaries"] == [[2, 3]], "merged handoff order was not preserved")
    check([q["page"] for q in meta["questions"]] == [3], "merged doubt page")
    check([record["origin"]["page"] for record in meta["fragments"]] == [1, 1, 2], "original pages were lost")
    check(meta["fragments"][0]["origin"]["md_sha256"] == metadata(second)["md_sha256"],
          "nested reorganization did not preserve the original source")
    check([record["file"] for record in metadata(part)["original_inputs"]]
          == ["scan-1.png"], "split included unrelated input scans")

    with_arrays = shutil.copytree(second, root / "with_arrays")
    detached_copy, = package("archive", with_arrays, "--keep-json", into=library)
    check([p.read_bytes() for p in sorted((detached_copy / "json").iterdir())] == arrays[0],
          "detached archive lost the original page arrays")
    check_legacy_archive(library, second, root / "final")

    entries = set(library.rglob("*"))
    for pages in ("9", "2-1", "1,1"):
        run("package.py", "split", moved, "--part", "1", "有效段", "--part", pages,
            "无效段", "--into", library, expect=2)
    check(set(library.rglob("*")) == entries, "failed split left partial output")
    check(moved.joinpath(f"figures/{crop}").is_file(), "failed split modified source")

    run("package.py", "archive", moved, "--keep-json", "--into", library, expect=2)
    (with_arrays / "json/page-001.json").write_bytes(b'{"blocks":[]}')
    run("package.py", "archive", with_arrays, "--keep-json", "--into", library, expect=2)
    (second / "json/page-001.json").write_bytes(b"[]")
    run("package.py", "archive", second, "--keep-json", "--into", library, expect=2)
    project = sources[0].parent
    updated = project / "work/incoming/page-001.json"
    updated.write_bytes(b'["new version"]')
    run("flow.py", "page", "--work", project, "--page", "1", "--file", updated, "--force")
    run("package.py", "archive", project, "--keep-json", "--into", library, expect=2)
    check(set(library.rglob("*")) == entries, "missing, changed or stale JSON left a partial archive")

    broken = root / "broken" / second.name
    shutil.copytree(second, broken)
    shutil.copytree(state(second), state(broken))
    (broken / f"figures/{crop}").unlink()
    run("package.py", "archive", broken, "--into", library, expect=2)
    check(set(library.rglob("*")) == entries, "missing figure left a partial archive")
    shutil.copy2(sources[1] / f"figures/{crop}", broken / f"figures/{crop}")
    run("package.py", "archive", broken, "--into", library, expect=2)
    check(set(library.rglob("*")) == entries, "modified figure left a partial archive")
    shutil.copy2(moved / f"figures/{crop}", broken / f"figures/{crop}")
    changed = note(broken)
    changed.write_text(changed.read_text(encoding="utf-8").replace("[^b]: 补充", "无定义"),
                       encoding="utf-8", newline="\n")
    run("package.py", "archive", broken, "--into", library, expect=2)
    meta = metadata(broken)
    meta["md_sha256"] = hashlib.sha256(changed.read_bytes()).hexdigest()
    (state(broken) / "manifest.json").write_text(json.dumps(meta), encoding="utf-8")
    failure = run("package.py", "merge", moved, broken, "--title", "失败", "--into", library, expect=2)
    check("missing footnote definition" in failure.stderr, "undefined footnote was not diagnosed")
    check(set(library.rglob("*")) == entries, "failed merge modified library")


def check_legacy_archive(library: Path, source: Path, legacy: Path) -> None:
    """Old note.md releases used crop hashes, with audit files beside the note."""
    shutil.copytree(source / "figures", legacy / "figures")
    old = "page-001-crop-d34db33faabb.png"
    (legacy / "figures/p001-01.png").rename(legacy / "figures" / old)
    raw = note(source).read_bytes().replace(b"p001-01.png", old.encode())
    (legacy / "note.md").write_bytes(raw)
    shutil.copy2(state(source) / "review.md", legacy / "review.md")
    data = metadata(source)
    data.pop("output_name")
    data.pop("json_files")
    data["figures"][old] = data["figures"].pop("p001-01.png")
    data.update(title="旧稿.md", source_note="note.md", md_sha256=hashlib.sha256(raw).hexdigest())
    (legacy / "manifest.json").write_text(json.dumps(data), encoding="utf8")
    archived, = package("archive", legacy, into=library)
    check(archived.name == "旧稿" and note(archived).read_bytes() == note(source).read_bytes(),
          "legacy archive did not normalize the title and image references")
    check(metadata(archived)["figures"] == metadata(source)["figures"], "legacy image content changed")


def check_packages() -> None:
    with fixture() as (root, scans):
        check_repackaging(root, scans)


def main() -> None:
    check_packages()
    print("ok: Release archive, split and merge")


if __name__ == "__main__":
    main()
