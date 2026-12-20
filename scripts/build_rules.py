"""Compile or verify rule packages. No third-party dependencies."""
import argparse
from pathlib import Path
import rulebook as rb


def build(rule=None, check=False, root=None):
    data = rb.library(root)
    builtins, _ = rb.builtin_ids()
    outputs = {}
    for key in ([rule] if rule else data["rules"]):
        if key not in data["rules"]:
            raise ValueError(f"未找到规则 {key}")
        profile = rb.resolve(data["rules"][key], data["modules"])
        base = rb.BASE if key in builtins else rb.user_root(root)
        for name, value in rb.artifacts(profile).items():
            path = base / "rules" / key / name
            if not path.resolve().is_relative_to(base):
                raise ValueError(f"目标超出规则库 {path}")
            outputs[path] = value
    stale = [p for p, v in outputs.items() if not p.is_file() or p.read_text(encoding="utf8") != v]
    if check and stale:
        raise ValueError("缺少或过期的文件 " + ", ".join(map(str, stale)))
    for p in stale:
        rb.write_file(p, outputs[p])
    return len(outputs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="生成或校验 V3 规则")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--rule")
    group.add_argument("--all", action="store_true")
    parser.add_argument("--library", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    try:
        print("已校验" if args.check else "已构建", build(args.rule, args.check, args.library), "个文件")
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
