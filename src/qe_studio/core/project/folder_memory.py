"""User decisions per simulation folder: manual file mappings, typed k-point labels (PRD §3.2) and
the other folders a plot reads (spec 113 R3.2: the Wannier90 plot's bands, PDOS, thermo_pw and bulk SCF).

Stored in the root's settings folder (``folders.json``, spec 48: ``core/project/project_data.py``),
never inside a simulation folder. Folders are keyed by their path relative to ``paths.local_root``
and mapped files, like the paths of ``sources``, by their path relative to the folder (spec 14 R7),
so moving the project, or copying it with its settings to another machine, keeps them. Folders outside the root keep their
absolute path, prefixed ``abs:``. A memory given a path keeps that file whatever the root (the
tests).
"""

from __future__ import annotations

import json
import logging
import os
import threading
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path

from ...i18n import _
from ..appdirs import atomic_write_text, set_aside_corrupt
from .project_data import FOLDERS_FILE, StoreFile

log = logging.getLogger(__name__)

FORMAT_VERSION = 2  # {"version": 2, "folders": {key: entry}}; version 1 was {absolute path: entry}
OUTSIDE = "abs:"  # key prefix of a folder outside the root
Exists = Callable[[Path], bool]  # ``os.path.isdir`` / ``isfile``, injected in the legacy filter


def _resolved(path: Path | None) -> Path | None:
    return Path(path).expanduser().resolve() if path is not None else None


def _empty() -> dict:
    return {"version": FORMAT_VERSION, "folders": {}}


def _mapped_files(folder: Path, entry: dict) -> list[Path] | None:
    """The files ``entry`` maps, resolved as ``FolderMemory._file_path`` does; None when its
    mappings are not ``{kind: {role: [file, …]}}``."""
    mappings = entry.get("mappings", {})
    if not isinstance(mappings, dict):
        return None
    files = []
    for roles in mappings.values():
        if not isinstance(roles, dict):
            return None
        for values in roles.values():
            if not isinstance(values, list) or not all(isinstance(v, str) for v in values):
                return None
            files += [Path(os.path.normpath(folder / value)) for value in values]
    return files


def _ours(root: Path, key: str, entry: dict, is_dir: Exists, is_file: Exists) -> bool:
    """Whether the relative ``key`` of the old shared file is the entry of a folder of ``root``.
    The file was shared by every root, so its folder existing is not enough: the files it maps
    must be there too, and ``"."`` (any root has one) needs at least one of them."""
    folder = root / key
    if not is_dir(folder):
        return False
    files = _mapped_files(folder, entry)
    if files is None or (key == "." and not files):
        return False
    return all(is_file(file) for file in files)


def legacy_folders(data: object, root: Path, is_dir: Exists, is_file: Exists) -> dict:
    """What an old per-user ``folders.json`` holds for ``root`` (resolved), in the current format
    (spec 48 R3): relative keys that are ``_ours`` and ``abs:`` keys inside the root (they name
    their folder without doubt). A version 1 file (absolute keys) keeps the keys inside the root as
    ``abs:`` ones, which ``_rehome`` turns relative like any other. Anything else: nothing."""
    if not isinstance(data, dict):
        return _empty()
    if "version" not in data:
        old = {OUTSIDE + key: entry for key, entry in data.items()}
    elif data.get("version") == FORMAT_VERSION and isinstance(data.get("folders"), dict):
        old = data["folders"]
    else:
        return _empty()
    kept = {}
    for key, entry in old.items():
        if not isinstance(key, str) or not isinstance(entry, dict):
            continue
        if key.startswith(OUTSIDE):
            keep = Path(key.removeprefix(OUTSIDE)).is_relative_to(root)
        else:
            keep = _ours(root, key, entry, is_dir, is_file)
        if keep:
            kept[key] = entry
    return {"version": FORMAT_VERSION, "folders": kept}


class FolderMemory:
    def __init__(self, path: Path | None = None, root: Path | None = None):
        self._file = StoreFile(FOLDERS_FILE, path)
        self._root: Path | None = None
        self._lock = threading.Lock()
        self._folders: dict[str, dict] | None = None
        self._warning: str | None = None
        self._read_only = False  # the file could neither be read nor set aside: never overwrite it
        if root is not None:
            self.set_root(root)

    @property
    def path(self) -> Path:
        return self._file.path

    # -- keys and stored file names ----------------------------------------------------------------
    def _key(self, folder: Path) -> str:
        folder = Path(folder).resolve()
        if self._root is not None and folder.is_relative_to(self._root):
            return folder.relative_to(self._root).as_posix()  # "." for the root itself
        return OUTSIDE + str(folder)

    def _folder(self, key: str) -> Path | None:
        """The folder a key names (None: a relative key while no root is set)."""
        if key.startswith(OUTSIDE):
            return Path(key.removeprefix(OUTSIDE))
        return self._root / key if self._root is not None else None

    def _inside_root(self, path: Path) -> bool:
        return self._root is not None and path.resolve().is_relative_to(self._root)

    def _file_value(self, folder: Path, file: Path) -> str:
        """``file`` as stored for ``folder``: relative to it (POSIX) when inside it or inside the
        root, else absolute."""
        file, folder = Path(os.path.abspath(file)), Path(os.path.abspath(folder))
        if file.is_relative_to(folder):
            return file.relative_to(folder).as_posix()
        real_file, real_folder = file.resolve(), folder.resolve()
        if real_file.is_relative_to(real_folder):  # reached through a symlink
            return real_file.relative_to(real_folder).as_posix()
        if self._inside_root(file):
            return Path(os.path.relpath(real_file, real_folder)).as_posix()
        return str(file)

    @staticmethod
    def _file_path(folder: Path, value: str) -> Path:
        return Path(os.path.normpath(Path(os.path.abspath(folder)) / value))

    def _normalized(self, folder: Path, entry: dict) -> dict:
        """``entry`` with its mapped files stored as ``_file_value`` says (absolute ones from an
        old file or from outside the root, before it was set, become relative)."""
        for roles in entry.get("mappings", {}).values():
            for role, values in roles.items():
                roles[role] = [self._file_value(folder, self._file_path(folder, v)) for v in values]
        sources = entry.get("sources", {})
        for key, value in sources.items():
            sources[key] = self._file_value(folder, self._file_path(folder, value))
        return entry

    # -- file ----------------------------------------------------------------------------------------
    def _load(self) -> dict[str, dict]:
        if self._folders is not None:
            return self._folders
        imported = False
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            data, imported = self._imported(), True
        except (OSError, ValueError) as exc:
            data = self._set_aside(exc)
        if not isinstance(data, dict):
            data = self._set_aside(_("o conteúdo não é um objeto JSON"))
        migrated = False
        if "version" not in data:  # version 1: absolute folder paths as keys
            folders = self._migrate(data)
            migrated = True
        elif data.get("version") == FORMAT_VERSION and isinstance(data.get("folders"), dict):
            folders = data["folders"]
        else:
            self._set_aside(
                _("versão de formato desconhecida: {data!r}").format(data=data.get("version"))
            )
            folders = {}
        self._folders = folders
        rehomed = self._rehome()
        if (migrated or rehomed) and not imported:  # an import is written by the first change
            self._save()
        return folders

    def _imported(self) -> dict:
        """The entries of this root in the old per-user file (spec 48 R3); nothing is written."""
        legacy = self._file.read_legacy()
        if legacy is None or self._root is None:
            return _empty()
        data = legacy_folders(legacy, self._root, os.path.isdir, os.path.isfile)
        self._file.log_import(len(data["folders"]))
        return data

    def _migrate(self, data: dict) -> dict[str, dict]:
        folders: dict[str, dict] = {}
        for key, entry in data.items():
            if isinstance(entry, dict):
                folder = Path(key)
                folders.setdefault(self._key(folder), self._normalized(folder, entry))
        log.info("folders.json: %d folders migrated to relative keys", len(folders))
        return folders

    def _rehome(self) -> bool:
        """Re-key ``abs:`` folders that are inside the root (set after they were stored); an entry
        already under the relative key wins."""
        folders = self._folders
        if self._root is None or not folders:
            return False
        changed = False
        for key in [k for k in folders if k.startswith(OUTSIDE)]:
            folder = Path(key.removeprefix(OUTSIDE))
            if folder.is_relative_to(self._root):
                entry = folders.pop(key)
                folders.setdefault(self._key(folder), self._normalized(folder, entry))
                changed = True
        return changed

    def _set_aside(self, problem: object) -> dict:
        """Keep an unreadable ``folders.json`` as ``<name>.corrompido-<date>`` and start empty."""
        try:
            copy = set_aside_corrupt(self.path)
        except OSError as exc:
            self._read_only = True
            self._warning = _(
                "{name} ilegível e não pôde ser copiado ({value}): mapeamentos e rótulos desta sessão não serão salvos"
            ).format(name=self.path.name, value=exc.strerror or exc)
        else:
            self._warning = _("{name} estava corrompido; cópia salva em {copy}").format(
                name=self.path.name, copy=copy
            )
        log.warning("%s (%s)", self._warning, problem)
        return {"version": FORMAT_VERSION, "folders": {}}

    def _save(self) -> None:
        if self._read_only:
            return
        data = {"version": FORMAT_VERSION, "folders": self._load()}
        atomic_write_text(self.path, json.dumps(data, indent=1, ensure_ascii=False))

    # -- public --------------------------------------------------------------------------------------
    def set_root(self, root: Path | None) -> None:
        """The project root (``paths.local_root``) keys are relative to; set again on a config
        reload. Relative keys stay as they are, so a copy of the project keeps its entries. Without
        a fixed path the file is the root's (spec 48): another root reads its own file next."""
        with self._lock:
            moved = self._file.follow(root)
            self._root = _resolved(root)
            if moved:
                self._folders, self._warning, self._read_only = None, None, False
                if self._file.notice:
                    log.warning(self._file.notice)
            elif self._folders is not None and self._rehome():
                self._save()

    def load_warning(self) -> str | None:
        """Read the file now; the message to show if it was corrupt (and set aside), else why the
        settings are not in the root's own folder (spec 48 R4)."""
        with self._lock:
            self._load()
            return self._warning or self._file.notice

    def mappings(self, folder: Path) -> dict[str, dict[str, list[Path]]]:
        """The mapping of every kind for ``folder`` (one lookup: detection asks for all kinds)."""
        with self._lock:
            kinds = self._load().get(self._key(folder), {}).get("mappings", {})
            return {
                kind: {
                    role: [self._file_path(folder, v) for v in values]
                    for role, values in roles.items()
                }
                for kind, roles in kinds.items()
                if roles
            }

    def mapping(self, folder: Path, kind: str) -> dict[str, list[Path]] | None:
        return self.mappings(folder).get(kind)

    def set_mapping(self, folder: Path, kind: str, mapping: dict[str, list[Path]]) -> None:
        with self._lock:
            mappings = self._entry(folder).setdefault("mappings", {})
            mappings[kind] = {
                role: [self._file_value(folder, p) for p in paths]
                for role, paths in mapping.items()
            }
            self._save()

    def clear_mapping(self, folder: Path, kind: str) -> None:
        with self._lock:
            self._entry(folder).get("mappings", {}).pop(kind, None)
            self._save()

    def labels(self, folder: Path) -> list[str] | None:
        with self._lock:
            return self._load().get(self._key(folder), {}).get("labels")

    def set_labels(self, folder: Path, labels: list[str] | None) -> None:
        with self._lock:
            entry = self._entry(folder)
            if labels:
                entry["labels"] = list(labels)
            else:
                entry.pop("labels", None)
            self._save()

    def sources(self, folder: Path) -> dict[str, Path]:
        """The other folders (or files) the user chose for ``folder``'s plot, by key (spec 113)."""
        with self._lock:
            stored = self._load().get(self._key(folder), {}).get("sources", {})
            return {key: self._file_path(folder, value) for key, value in stored.items()}

    def declined_sources(self, folder: Path) -> frozenset[str]:
        """The keys of the sources the user left empty for ``folder``'s plot (spec 114): not asked
        for again."""
        with self._lock:
            stored = self._load().get(self._key(folder), {}).get("sources_declined", [])
            return frozenset(key for key in stored if isinstance(key, str))

    def set_sources(
        self, folder: Path, sources: Mapping[str, Path], declined: Iterable[str] = ()
    ) -> None:
        """Keep ``sources`` (key → path) for ``folder`` and the keys the user left empty
        (``declined``); empty ones forget them."""
        declined = sorted(set(declined) - set(sources))
        with self._lock:
            entry = self._entry(folder)
            if sources:
                entry["sources"] = {
                    key: self._file_value(folder, Path(path)) for key, path in sources.items()
                }
            else:
                entry.pop("sources", None)
            if declined:
                entry["sources_declined"] = declined
            else:
                entry.pop("sources_declined", None)
            self._save()

    def use_2d(self, folder: Path) -> bool | None:
        """ "Usar aproximação 2D" of ``folder``'s κ_L (spec 149); None: never answered."""
        with self._lock:
            value = self._load().get(self._key(folder), {}).get("use_2d")
            return value if isinstance(value, bool) else None

    def set_use_2d(self, folder: Path, use: bool) -> None:
        with self._lock:
            self._entry(folder)["use_2d"] = bool(use)
            self._save()

    def last_figure(self, folder: Path) -> str | None:
        """The figure last seen of ``folder``, a calculation with several (a Wannier90 run, spec
        134): its kind, or None."""
        with self._lock:
            chosen = self._load().get(self._key(folder), {}).get("figure")
            return chosen if isinstance(chosen, str) and chosen else None

    def set_last_figure(self, folder: Path, kind: str | None) -> None:
        """Keep the figure seen of ``folder`` (``None`` forgets it)."""
        with self._lock:
            entry = self._entry(folder)
            if kind:
                entry["figure"] = kind
            else:
                entry.pop("figure", None)
            self._save()

    def rename(self, old: Path, new: Path) -> None:
        """Follow a renamed file or folder (call after the move): the entries of ``old`` and its
        subfolders, and mapped files and sources inside it, move to ``new``."""
        old, new = Path(os.path.abspath(old)), Path(os.path.abspath(new))
        pairs = [(old, new), (old.resolve(), new.resolve())]

        def moved(path: Path) -> Path:
            for before, after in pairs:
                if path.is_relative_to(before):
                    return after / path.relative_to(before)
            return path

        with self._lock:
            folders = self._load()
            changed = False
            for key, entry in list(folders.items()):
                folder = self._folder(key)
                if folder is None:
                    continue
                target = moved(folder)
                for roles in entry.get("mappings", {}).values():
                    for role, values in roles.items():
                        files = [moved(self._file_path(folder, v)) for v in values]
                        updated = [self._file_value(target, f) for f in files]
                        changed |= updated != values
                        roles[role] = updated
                sources = entry.get("sources", {})
                for name, value in sources.items():
                    updated_value = self._file_value(target, moved(self._file_path(folder, value)))
                    changed |= updated_value != value
                    sources[name] = updated_value
                if target != folder:
                    folders[self._key(target)] = folders.pop(key)
                    changed = True
            if changed:
                self._save()

    def _entry(self, folder: Path) -> dict:
        return self._load().setdefault(self._key(folder), {})
