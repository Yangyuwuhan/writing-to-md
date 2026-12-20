"""Per-page journals shared by single submissions, batches and restores."""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory, mkdtemp

import hwlib


def now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def encoded(data):
    return (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def digests(files):
    return {name: sha256(raw).hexdigest() for name, raw in files.items()}


class Journal:
    def __init__(self, work: Path, page: int):
        work = work.resolve()
        self.page = page
        self.stem = f"page-{page:03d}"
        self.root = work / "history" / self.stem
        self.folder = work / "transcripts"
        self.names = [self.stem + ".doc.json"]
        self.source = "source.json"
        self.path = self.folder / self.names[0]
        if self.root.resolve() != self.root or self.folder.resolve() != self.folder:
            raise ValueError("归档与源稿目录必须位于当前项目内，不能使用链接")

    def versions(self):
        return sorted(int(d.name[1:]) for d in self.root.glob("v*")
                      if re.fullmatch(r"v[0-9]{4,}", d.name) and d.is_dir())

    def version(self, number):
        folder = self.root / f"v{number:04d}"
        if number < 1 or folder.resolve() != folder:
            raise ValueError("无效版本路径")
        return folder

    def _files(self, folder):
        files = {}
        for name in self.names:
            path = folder / name
            if path.is_symlink():
                raise ValueError(f"不能使用源稿链接 {path}")
            if path.exists():
                files[name] = path.read_bytes()
        return files

    def read(self, number):
        folder = self.version(number)
        meta = json.loads((folder / "meta.json").read_bytes())
        files = self._files(folder)
        if (not isinstance(meta, dict) or meta.get("page") != self.page
                or meta.get("revision") != number or meta.get("files") != digests(files)):
            raise ValueError(f"归档缺失或校验不符 {folder}")
        if "source_sha256" in meta and sha256((folder / self.source).read_bytes()).hexdigest() != meta["source_sha256"]:
            raise ValueError(f"原始提交校验不符 {folder}")
        return files, meta

    def describe(self):
        current = digests(self._files(self.folder))
        active = None
        rows = []
        for number in self.versions():
            try:
                _, meta = self.read(number)
                rows.append(meta)
                if meta["files"] == current:
                    active = number
            except (ValueError, OSError) as exc:
                rows.append(dict(revision=number, error=str(exc)))
        rejected = sorted(str(d) for d in (self.root / "rejected").glob("*") if d.is_dir())
        return dict(page=self.page, directory=str(self.root), current=active,
                    revisions=rows, rejected=rejected)

    @contextmanager
    def writing(self, force):
        lock = self.folder / (self.stem + ".lock")
        with lock.open("x"):
            pass
        try:
            before = self._files(self.folder)
            if before and not force:
                raise ValueError(f"{self.path} already exists; use --force to replace the page")
            self.root.mkdir(parents=True, exist_ok=True)
            yield before
        finally:
            lock.unlink()

    def reject(self, raw, reason):
        folder = self.root / "rejected"
        if folder.resolve() != folder:
            raise ValueError("无效的退回记录目录")
        folder.mkdir(exist_ok=True)
        target = Path(mkdtemp(dir=folder, prefix=datetime.now().strftime("%Y%m%d-%H%M%S-")))
        (target / self.source).write_bytes(raw)
        hwlib.write_json(target / "meta.json", dict(page=self.page, at=now(), error=str(reason)))
        return target

    def _snapshot(self, number, files, event, raw=None, restored_from=None):
        target = self.version(number)
        meta = dict(page=self.page, revision=number, event=event, at=now(), files=digests(files))
        if restored_from is not None:
            meta["restored_from"] = restored_from
        with TemporaryDirectory(dir=self.root) as directory:
            stage = Path(directory) / "snapshot"
            stage.mkdir()
            for name, data in files.items():
                (stage / name).write_bytes(data)
            if raw is not None:
                (stage / self.source).write_bytes(raw)
                meta["source_sha256"] = sha256(raw).hexdigest()
            hwlib.write_json(stage / "meta.json", meta)
            stage.rename(target)
        return target

    def commit(self, before, files, raw, restored_from=None, *, reframe=False):
        """Publish the archive first. Never replace a page without saving its prior bytes."""
        latest = max(self.versions(), default=0)
        if before and (not latest or before != self.read(latest)[0]):
            latest += 1
            self._snapshot(latest, before, "import")
        event = "replace" if before else "submit"
        if restored_from:
            event = "restore"
        elif reframe:
            event = "reframe"
        number = latest + 1
        with TemporaryDirectory(dir=self.folder) as directory:
            stage = Path(directory)
            for name, data in files.items():
                (stage / name).write_bytes(data)
            for name, data in before.items():
                (stage / ("old-" + name)).write_bytes(data)
            target = self._snapshot(number, files, event, raw, restored_from)
            installed = []
            try:
                for name in files:
                    (stage / name).replace(self.folder / name)
                    installed.append(name)
            except OSError:
                for name in reversed(installed):
                    if name in before:
                        (stage / ("old-" + name)).replace(self.folder / name)
                    else:
                        (self.folder / name).unlink()
                target.rename(self.root / (".uninstalled-" + stage.name))
                raise
        return dict(revision=number, archive=str(target))
