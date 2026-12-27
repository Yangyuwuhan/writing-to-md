"""One current document per page. Only superseded revisions need an archive."""
from contextlib import contextmanager
from codecs import BOM_UTF8
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from uuid import uuid4

import hwlib


def now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def encoded(data):
    return (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


ARRAY_PREFIX = b',\n  "blocks": '


def page_bytes(doc, raw):
    """Keep the submitted array verbatim as the last field, without a second copy."""
    blocks = doc.pop("blocks")
    doc["source_sha256"] = sha256(raw).hexdigest()
    doc["sha256"] = sha256(encoded(dict(doc, blocks=blocks))).hexdigest()
    header = encoded(doc).removesuffix(b"\n}\n")
    return header + ARRAY_PREFIX + raw.removeprefix(BOM_UTF8) + b"\n}\n"


def source_array(saved, doc):
    """Recover the current submission, including its original whitespace and BOM."""
    if "source_sha256" not in doc:
        return encoded(doc["blocks"])
    _, sep, body = saved.partition(ARRAY_PREFIX)
    if sep and body.endswith(b"\n}\n"):
        raw = body[:-3]
        for value in (raw, BOM_UTF8 + raw):
            if sha256(value).hexdigest() == doc["source_sha256"]:
                return value
    raise ValueError("原始页数组与校验信息不符，请检查第 %s 页" % doc["page"])


def consume_incoming(work, page, path, raw):
    """Acknowledge only the exact local submission; never delete a newer edit."""
    expected = work.resolve() / "work/incoming" / f"page-{page:03d}.json"
    if path.is_symlink() or path.resolve() != expected or not path.is_file():
        return False
    # Move to an exclusive name first. If a writer replaces the submission
    # during the move, keep both versions instead of unlinking the newer one.
    staged = expected.with_name(f".{expected.name}-{uuid4().hex}")
    if expected.read_bytes() != raw:
        return False
    expected.rename(staged)
    try:
        if not staged.is_symlink() and staged.read_bytes() == raw:
            staged.unlink()
            return True
    finally:
        if staged.exists() and not expected.exists():
            staged.rename(expected)
    if not staged.exists():
        return False
    raise ValueError(f"提交期间有新稿，请检查 {staged} 和 {expected}")


class Journal:
    def __init__(self, work: Path, page: int, *, debug=None):
        self._debug = debug
        self.work = work.resolve()
        self.page = page
        self.stem = f"page-{page:03d}"
        self.root = self.work / "work/history" / self.stem
        self.folder = self.work / hwlib.DIRS["transcripts"]
        self.names = [self.stem + ".doc.json"]
        self.path = self.folder / self.names[0]
        if self.root.resolve() != self.root or self.folder.resolve() != self.folder or self.path.is_symlink():
            raise ValueError("归档与源稿必须位于当前项目内，不能使用链接")

    def debug(self):
        if self._debug is not None:
            return self._debug
        return hwlib.read_json(self.work / hwlib.PROJECT_MARKER, {}).get("debug", False)

    def current(self):
        import document
        return document.read_page(self.path, self.page)["revision"] if self.path.is_file() else None

    def versions(self):
        ids = {int(p.stem[1:]) for p in self.root.glob("v*.json") if re.fullmatch(r"v\d{4,}", p.stem)}
        try:
            current = self.current()
        except ValueError:
            current = None
        if current is not None:
            ids.add(current)
        return sorted(ids)

    def version(self, number):
        path = self.root / f"v{number:04d}.json"
        if number < 1 or path.resolve() != path:
            raise ValueError("无效版本路径")
        return path

    def read(self, number):
        import document
        path = self.version(number)
        raw = (path if path.exists() else self.path).read_bytes()
        doc = document.validate_saved(document.parse(raw.decode("utf8")), self.page, path.name)
        if doc.get("revision") != number:
            raise ValueError(f"第 {self.page} 页缺少版本 {number}")
        meta = {k: doc[k] for k in ("page", "revision", "event", "at", "restored_from") if k in doc}
        meta["files"] = {self.path.name: sha256(raw).hexdigest()}
        return {self.path.name: raw}, meta

    def describe(self):
        rows = []
        for number in self.versions():
            try:
                rows.append(self.read(number)[1])
            except (ValueError, OSError, KeyError) as exc:
                rows.append(dict(revision=number, error=str(exc)))
        rejected = sorted(str(f) for f in (self.root / "rejected").glob("*.json"))
        error = None
        try:
            current = self.current()
        except (ValueError, OSError) as exc:
            error, current = str(exc), None
        return dict(page=self.page, directory=str(self.root), current=current, current_error=error,
                    revisions=rows, rejected=rejected)

    @contextmanager
    def writing(self, force):
        lock = self.folder / (self.stem + ".lock")
        with lock.open("x"):
            pass
        try:
            before = {self.path.name: self.path.read_bytes()} if self.path.exists() else {}
            if before and not force:
                raise ValueError(f"{self.path} already exists; use --force to replace the page")
            yield before
        finally:
            lock.unlink()

    def reject(self, raw, reason):
        if not self.debug():
            return None
        path = self.root / "rejected" / (uuid4().hex + ".json")
        if path.resolve() != path:
            raise ValueError("退回目录不可使用链接")
        hwlib.write_json(path, dict(at=now(), error=str(reason), source=raw.decode("utf8", errors="replace")))
        return path

    def commit(self, before, files, raw, restored_from=None, *, reframe=False):
        previous = before.get(self.path.name)
        try:
            current = self.current()
        except ValueError:
            if not restored_from:
                raise
            current = None
        damaged = previous is not None and current is None
        number = current + 1 if current else max(self.versions(), default=0) + 1 + int(damaged)
        content = json.loads(files[self.path.name])
        if current and not restored_from and not self.debug():
            old = json.loads(previous)
            if (all(old[k] == v for k, v in content.items()) and source_array(previous, old) == raw
                    and self.path.read_bytes() == previous):
                return dict(revision=current, archive=None)
        event = "replace" if previous is not None else "submit"
        if restored_from:
            event = "restore"
        elif reframe:
            event = "reframe"
        doc = dict(content, revision=number, at=now(), event=event)
        if restored_from:
            doc["restored_from"] = restored_from
        saved_page = page_bytes(doc, raw)
        archive = self.version(current) if current else None
        if damaged:
            archive = self.root / f"damaged-{uuid4().hex}.json"
        debug_path = self.root / "raw" / f"v{number:04d}.json" if self.debug() else None
        if debug_path and debug_path.resolve() != debug_path:
            raise ValueError("原稿归档目录不可使用链接")
        with TemporaryDirectory(dir=self.folder) as directory:
            temp = Path(directory) / "next.json"
            temp.write_bytes(saved_page)
            if (self.path.read_bytes() if self.path.exists() else None) != previous:
                raise ValueError("保存时源稿发生变化，请重新核对")
            created = []
            try:
                if archive:
                    archive.parent.mkdir(parents=True, exist_ok=True)
                    if archive.exists():
                        if archive.read_bytes() != previous:
                            raise ValueError(f"有冲突的历史版本 {archive}")
                    else:
                        saved = temp.with_name("prior.json")
                        saved.write_bytes(previous)
                        saved.rename(archive)
                        created.append(archive)
                if debug_path:
                    debug_path.parent.mkdir(parents=True, exist_ok=True)
                    with debug_path.open("xb") as handle:
                        created.append(debug_path)
                        handle.write(raw)
                temp.replace(self.path)
            except BaseException:
                for path in created:
                    path.unlink(missing_ok=True)
                raise
        return dict(revision=number, archive=str(archive) if archive else None)
