"""Manage user rules without changing bundled files."""
import argparse
from pathlib import Path
from document import parse
import rulebook as rb


def read(path):
    return parse(Path(path).read_text(encoding="utf-8-sig"))


def run(args):
    if args.command == "delete":
        backup = rb.delete_rule(args.id, args.library)
        return {"id": args.id, "backup": str(backup)}
    data = rb.library(args.library)
    if args.command == "list":
        return {k: {key: item["name"] for key, item in group.items()} for k, group in data.items()}
    changes = {}
    if args.command == "save":
        raw = read(args.file)
        if args.modules:
            changes = read(args.modules)
    else:
        if args.command in ("clone", "show"):
            if args.source not in data["rules"]:
                raise ValueError(f"未找到规则 {args.source}")
            raw = data["rules"][args.source]
            if args.command == "show":
                return raw
            raw = dict(raw, id=args.id, name=args.name or args.id)
        else:
            raw = dict(version=3, id=args.id, name=args.name or args.id, color=args.color,
                       modules=args.modules, overrides={})
        if args.id in data["rules"]:
            raise ValueError("规则已存在，请选择新 ID")
    profile = rb.save_rule(raw, changes, args.library)
    return {"id": profile["id"], "directory": str(rb.user_root(args.library) / "rules" / profile["id"])}


def main():
    parser = argparse.ArgumentParser(description="管理转录规则与模块库")
    parser.add_argument("--library", type=Path, help="独立用户库目录")
    commands = parser.add_subparsers(dest="command", required=True)
    for key, title in (("list", "列出规则及模块"), ("show", "输出原始规则 JSON"),
                       ("clone", "复刻规则"), ("create", "创建新规则"), ("save", "保存规则 JSON，覆盖同 ID 用户项"),
                       ("delete", "将用户规则移至用户库的 trash 目录，保留共享模块")):
        sub = commands.add_parser(key, help=title)
        sub.add_argument("--library", type=Path, default=argparse.SUPPRESS)
        if key in ("clone", "show"):
            sub.add_argument("source")
        if key in ("clone", "create"):
            sub.add_argument("id")
            sub.add_argument("--name")
        if key == "create":
            sub.add_argument("--modules", nargs="+", default=["text"], help="空格分隔，须含 text")
            sub.add_argument("--color", choices=("default", "markers", "none"), default="default")
        if key == "save":
            sub.add_argument("file")
            sub.add_argument("--modules", help="自定义模块 JSON 文件，键为模块 ID，值为模块定义")
        if key == "delete":
            sub.add_argument("id")
            sub.add_argument("--yes", action="store_true", required=True, help="确认删除指定的用户规则")
    args = parser.parse_args()
    try:
        print(rb.dump(run(args)), end="")
    except (ValueError, OSError, KeyError, TypeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
