"""Compose, inspect and preview project rules from a terminal or Agent."""
import argparse
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True

import hwlib
import rulebook as rb
import styles


def read(path):
    if path == "-":
        return sys.stdin.buffer.read().decode("utf-8-sig")
    return Path(path).read_text(encoding="utf-8-sig")


def show(data):
    print(json.dumps(data, ensure_ascii=False, indent=2))


def compose(rule, args):
    """Patch a snapshot. A removed parent never silently reappears."""
    if args.patch:
        changes = rb.mapping(json.loads(read(args.patch)), "patch")
        for field, value in changes.items():
            if field in ("options", "modules", "templates", "overrides", "labels"):
                for k, v in rb.mapping(value, field).items():
                    if v is None:
                        rule[field].pop(k, None)
                    elif field in ("modules", "overrides", "labels") and isinstance(v, dict):
                        rule[field][k] = {**rule[field].get(k, {}), **v}
                    else:
                        rule[field][k] = v
            else:
                rule[field] = value
    if args.name is not None:
        rule["name"] = args.name
    for pair in args.set:
        k, sep, v = pair.partition("=")
        if not sep:
            raise ValueError("请使用 --set key=value")
        rule["options"][k] = int(v) if k in ("level", "font", "headingLevel") else v
    for k in args.remove:
        if k not in rule["modules"]:
            raise ValueError(f"只能删除自定义模块 {k}。内置模块请使用 --disable")
        for field in ("modules", "templates", "options", "labels"):
            rule[field].pop(k, None)
        rule["enabled"] = [item for item in rule["enabled"] if item != k]
    if rule["options"].get("table") == "grid":
        raise ValueError("请使用数学数组 table=array")
    if rule["options"].get("color") == "text":
        raise ValueError("请选择 color=block、full 或 none")
    rule = rb.profile(rule)
    items = rb.catalog(rule)
    for k in args.disable + args.enable:
        if k not in items:
            raise ValueError(f"未知模块 {k}")
    disabled = set(args.disable)
    if any(disabled.intersection(rb.ancestors(items, k)) for k in args.enable):
        raise ValueError("不能同时启用子项和禁用其父项")
    rule["enabled"] = [k for k in rule["enabled"] if not disabled.intersection(rb.ancestors(items, k))]
    rule["enabled"].extend(args.enable)
    return rb.profile(rule)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="cmd", required=True)
    commands.add_parser("list", help="available rules and module identifiers")
    for name in ["guide", "preview", "save", "check", "schema"]:
        cmd = commands.add_parser(name)
        base = cmd.add_mutually_exclusive_group()
        base.add_argument("--preset", choices=rb.SCENES)
        base.add_argument("--style", type=Path, help="existing rule JSON")
        base.add_argument("--work", type=Path, help="use a project rule or default")
        if name in ("guide", "preview"):
            cmd.add_argument("--module", help="single module with example")
        if name == "schema":
            cmd.add_argument("--module", action="append", default=[])
            cmd.add_argument("--table-kind", choices=("pipe","array","mermaid","html","image","linear"),
                             help="show one table syntax without loading other modules")
            cmd.add_argument("--full", action="store_true", help="emit JSON Schema for selected modules")
        if name == "preview":
            cmd.add_argument("--json", action="store_true", help="read a JSON page")
            cmd.add_argument("--file", help="semantic Markdown file, or - for stdin")
        if name == "save":
            cmd.add_argument("--out", type=Path, required=True)
            cmd.add_argument("--name")
            cmd.add_argument("--patch", help="partial JSON file, or - for stdin")
            for op in ("enable", "disable", "set", "remove"):
                cmd.add_argument("--" + op, action="append", default=[])
            cmd.add_argument("--force", action="store_true")
    args = parser.parse_args()
    if args.cmd == "list":
        return show({"presets": list(rb.SCENES), "base": rb.BASE,
                     "modules": {k: v["title"] for k, v in rb.CATALOG.items()}})
    if args.work:
        hwlib.require_project(args.work)
        path = args.work / "style.json"
        rule = rb.load(path if path.exists() else None)
    elif args.style:
        rule = rb.load(args.style)
    else:
        rule = rb.preset(args.preset or "学术")
    if args.cmd == "schema":
        from page_schema import guide, schema
        if args.table_kind:
            from page_schema import table_guide
            if args.full or args.module not in ([], ["table"]):
                raise ValueError("--table-kind 仅用于查询单个表格示例")
            info = table_guide(args.table_kind)
        else:
            info = (schema if args.full else guide)(rule, args.module)
        print(json.dumps(info, ensure_ascii=False, separators=(",", ":")))
        return
    if args.cmd == "save":
        rule = compose(rule, args)
        if args.out.exists() and not args.force:
            raise ValueError(f"{args.out} 已存在，确认替换时加 --force")
    items = rb.catalog(rule)
    if args.cmd in ("guide", "preview") and args.module and args.module not in items:
        raise ValueError(f"没有模块 {args.module}")
    if args.cmd == "guide":
        if args.module:
            return show(dict(id=args.module, enabled=args.module in rule["enabled"], **items[args.module]))
        return show({"rule": rule["name"], "modules": {k: [items[k]["title"], items[k]["cue"]]
                     for k in rule["enabled"]}})
    if args.cmd == "preview":
        if bool(args.module) == bool(args.file):
            raise ValueError("请选择 --module 或 --file 之一")
        source = items[args.module]["example"] if args.module else read(args.file)
        if args.json or (args.file or "").lower().endswith(".json"):
            from document import preview
            text, hints = preview(source, rule)
        else:
            text, hints = styles.render(source, rule)
        for hint in hints:
            print(hint, file=sys.stderr)
        print(text.rstrip("\n"))
        return
    styles.checked_profile(rule)
    if args.cmd == "save":
        hwlib.write_json(args.out, rule)
    show({"name": rule["name"], "enabled": rule["enabled"], "checked_examples": len(items),
          "saved": str(args.out) if args.cmd == "save" else None})


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, RecursionError) as error:
        hwlib.fail(str(error))
