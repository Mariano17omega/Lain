"""Pure planning of a push (spec 27 R2): rsync's dry run from the local folder to the cluster →
what goes up. Only new files are sent; a file the cluster already has (different or not) is
listed as "exists" and never touched, so there is nothing to resolve (PRD §7 data integrity). A
push of some files (spec 117) plans with ``replace``: a file the cluster has that differs is
"replace", its cluster version moved to the trash before the transfer (``push_files``)."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path, PurePosixPath

from .. import cancel
from .planner import CHECK_EVERY_FILES, LARGE_FILE_BYTES
from .rsync import DryRunItem


class PushAction(StrEnum):
    NEW = "enviar"
    REPLACE = "substituir"  # differs on the cluster: that version goes to the trash, then this one
    EXISTS = "já existe"  # on the cluster already: informative, never sent


@dataclass(frozen=True)
class PushItem:
    path: str  # relative to the pushed folder
    action: PushAction
    size: int
    mtime: float  # of the local file

    @property
    def folder(self) -> str:
        return str(PurePosixPath(self.path).parent)

    @property
    def name(self) -> str:
        return PurePosixPath(self.path).name

    @property
    def is_large(self) -> bool:
        return self.size > LARGE_FILE_BYTES


@dataclass
class PushPlan:
    items: list[PushItem] = field(default_factory=list)
    trash: str = ""  # where the replaced versions go (``trash_of``), for the preview's note
    not_read: list[str] = field(default_factory=list)  # the local file could not be read: left out

    def _with(self, action: PushAction) -> list[PushItem]:
        return [item for item in self.items if item.action is action]

    @property
    def new(self) -> list[PushItem]:
        return self._with(PushAction.NEW)

    @property
    def replaced(self) -> list[PushItem]:
        return self._with(PushAction.REPLACE)

    @property
    def sent(self) -> list[PushItem]:
        """What the transfer sends: the new files and the replaced ones."""
        return [item for item in self.items if item.action in (PushAction.NEW, PushAction.REPLACE)]

    @property
    def exists(self) -> list[PushItem]:
        return self._with(PushAction.EXISTS)

    @property
    def large(self) -> list[PushItem]:
        """Items above ``LARGE_FILE_BYTES``, whatever their action."""
        return [item for item in self.items if item.is_large]

    @property
    def total_bytes(self) -> int:
        """What the push sends."""
        return sum(item.size for item in self.sent)


def is_new(code: str) -> bool:
    """``<f+++++++++``: the cluster has nothing at that path."""
    return len(code) > 2 and set(code[2:]) == {"+"}


def build_push_plan(
    records: Iterable[DryRunItem], local_dir: Path, replace: bool = False
) -> PushPlan:
    """Sizes and dates come from the local files (one stat each, in a worker); a file gone since
    the dry run is left out, one that cannot be read goes to ``not_read``. ``replace``: a file the cluster has is "replace", not "exists" (spec
    117); the push of a folder never asks for it."""
    kept = PushAction.REPLACE if replace else PushAction.EXISTS
    plan = PushPlan()
    for record in cancel.checked(records, CHECK_EVERY_FILES):
        if not record.is_file:
            continue
        try:
            local = (Path(local_dir) / record.path).stat()
        except FileNotFoundError:
            continue
        except OSError:
            plan.not_read.append(record.path)
            continue
        action = PushAction.NEW if is_new(record.code) else kept
        plan.items.append(PushItem(record.path, action, local.st_size, local.st_mtime))
    return plan
