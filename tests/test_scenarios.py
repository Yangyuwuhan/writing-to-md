"""Render the entire catalog plus mixed-scene cases, without image recognition."""
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import rulebook as rb
import styles

# All fixtures are synthetic. Expected labels and facts come from the source.
CASES = {
    "question": ("题 6", "若 $x=-3$，求 $x^2$。"),
    "decision": ("议定", "周五 14:30 再议，预算 1.2 万元。"),
    "mood": ("天气", "多云，傍晚转小雨。"),
    "excerpt": ("节选", "沿河走到第三座桥。"),
    "checklist": ("明日", "- [x] 还书\n- [ ] 取件"),
}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--scene", choices=rb.SCENES)
    args = parser.parse_args()
    source = "\n\n".join(f"<!-- wtm:{k} {label} -->\n{body}\n<!-- /wtm:{k} -->"
                         for k, (label, body) in CASES.items())
    seen = set()
    count = 0
    for name in [args.scene] if args.scene else rb.SCENES:
        rule = rb.preset(name)
        seen.update(rule["enabled"])
        for key, item in rb.catalog(rule).items():
            src = item["example"]
            assert f"<!-- wtm:{key}" in src, key
            out, hints = styles.render(src, rule)
            assert out.strip() and "<!-- wtm:" not in out and "<!-- /wtm:" not in out, (key, name)
            assert (out, hints) == styles.render(src, rb.profile(rule)), (key, name)
            count += 1
        out, hints = styles.render(source, rule)
        pos = -1
        for key, (label, body) in CASES.items():
            assert out.count(label) == 1 and out.index(label) > pos, (key, name)
            for line in body.splitlines():
                assert out.count(line) == 1 and out.index(line) > out.index(label), (key, name)
                pos = out.index(line)
            assert any(w.startswith(key + " ") for w in hints) == (key not in rule["enabled"])
        print(name, "ok")
    if not args.scene:
        assert seen == set(rb.CATALOG), set(rb.CATALOG) - seen
    print(f"ok: {count} module/scene pairs, {len(seen)} active module types")


if __name__ == "__main__":
    main()
