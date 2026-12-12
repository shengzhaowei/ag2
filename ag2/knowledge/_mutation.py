# Copyright (c) 2026, AG2ai, Inc., AG2ai open-source projects maintainers and core contributors
#
# SPDX-License-Identifier: Apache-2.0

from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from .base import KnowledgeStore, _normalize


@dataclass(frozen=True, slots=True)
class KnowledgeMutationScope:
    """Keep a virtual directory read-only during a store mutation."""

    protected_path: str

    def __post_init__(self) -> None:
        if {".", ".."}.intersection(self.protected_path.split("/")):
            raise ValueError("The protected path cannot contain '.' or '..' segments.")

    def check_path(self, path: str, *, recursive: bool = False) -> str:
        """Return a normalized virtual path, or raise PermissionError if denied."""
        normalized = _normalize(path)
        if {".", ".."}.intersection(normalized.split("/")):
            raise PermissionError("Use a path without '.' or '..' segments.")
        if recursive and normalized == "/":
            raise PermissionError("The knowledge store root cannot be deleted through this tool.")
        protected = _normalize(self.protected_path).casefold()
        target = normalized.casefold()
        prefix = protected.rstrip("/") + "/"
        if target == protected or target.startswith(prefix) or (recursive and prefix.startswith(target + "/")):
            raise PermissionError(self._denial_message())
        return normalized

    def _denial_message(self) -> str:
        directory = _normalize(self.protected_path).rstrip("/") + "/"
        return f"The {directory} directory is read-only through this tool."


@runtime_checkable
class ScopedKnowledgeStore(Protocol):
    """Optional mutation capability for a KnowledgeStore exposed to model tools.

    The tool requires both scoped methods to be declared on the concrete store class.
    Inheriting them alone does not grant mutation access: a subclass may change how
    the store maps paths or applies policy.

    Implementations must enforce the scope on the actual mutation target, including
    backend-specific aliases. They must raise PermissionError rather than mutate
    a protected entry or recursively delete one of its ancestors.
    """

    async def write_scoped(self, path: str, content: str, *, scope: KnowledgeMutationScope) -> None:
        """Write content if the target is inside the permitted scope."""
        ...

    async def delete_scoped(self, path: str, *, scope: KnowledgeMutationScope) -> None:
        """Delete an entry and its descendants if permitted by the scope."""
        ...


def _require_scoped_store(store: KnowledgeStore) -> ScopedKnowledgeStore:
    # Inspect the concrete class, not its MRO: inherited methods are not an opt-in.
    declared = vars(type(store))
    if "write_scoped" in declared and "delete_scoped" in declared and isinstance(store, ScopedKnowledgeStore):
        return store
    raise PermissionError("This knowledge store does not support writes or deletes through this tool.")
