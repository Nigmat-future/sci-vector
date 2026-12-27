"""Check panel ownership and splice a clean replacement into an immutable plate."""

from __future__ import annotations

from collections.abc import Sequence

from harness.graph import Graph, Identifier, ObjectLayer, Record

from .history import Journal
from .state import EditError, Sheet

UNKNOWN = (
    "Panel ownership is unclear. Use an earlier plate or recompose the whole page."
)
CARRIED = "Only one panel was replaced. Full recomposition will rebuild all panels from their sources."


class Membership(Record):
    members: dict[Identifier, str]
    edited: tuple[str, ...]


def _legacy(base: Sheet, letters: str, legend: str) -> dict[str, str]:
    """Older releases always wrote a folio followed by its complete panel block."""
    if CARRIED in base.warnings:
        raise EditError(UNKNOWN)
    layers = iter(base.graph.layers)
    block = next(layers, None)
    members = {}
    for letter in letters:
        if (
            not block
            or block.id != f"folio-{letter}"
            or len(block.marks) != 1
            or block.marks[0].text != letter
        ):
            raise EditError(UNKNOWN)
        block = next(layers, None)
        if not block or not block.id.startswith(letter + "-"):
            raise EditError(UNKNOWN)
        while block and block.id.startswith(letter + "-"):
            members[block.id] = letter
            block = next(layers, None)
    if legend:
        if (
            not block
            or block.id != "shared-key"
            or len(block.marks) != 1
            or block.marks[0].text != legend
        ):
            raise EditError(UNKNOWN)
        block = next(layers, None)
    if block:
        raise EditError(UNKNOWN)
    return members


def check_links(layers: Sequence[ObjectLayer], owners: dict[str, str]) -> None:
    """Marks can keep a consumed member's ID after grouping. Endpoints must exist."""
    live = {layer.id for layer in layers}
    for layer in layers:
        if layer.id not in owners:
            raise EditError(f"Unassigned layer {layer.id}. " + UNKNOWN)
        for end in (layer.source, layer.target):
            if end and (end not in live or owners.get(end) != owners[layer.id]):
                raise EditError(
                    f"Missing or cross-panel connection at {layer.id} ({end})."
                )
        refs = {layer.owner, *(mark.owner for mark in layer.marks)} - {""}
        for key in sorted(refs):
            if owners.get(key) != owners[layer.id]:
                raise EditError(
                    f"Unknown or cross-panel owner {key[:160]} in {layer.id}."
                )


def _trace(journal: Journal, owners: dict[str, str], sheet: Sheet) -> set[str]:
    """Follow parents, never discarded redo branches or convenient ID prefixes."""
    branch = []
    number = journal.head
    while number:
        entry = journal.items[number - 1]
        if (
            entry.native_hash
            or entry.options.native
            or (not entry.steps and entry.title == "PowerPoint")
        ):
            raise EditError(
                "This plate contains PowerPoint edits. Use a Studio revision before the Office import."
            )
        branch.append(entry)
        number = entry.parent
    if branch[-1] is not journal.items[0]:
        raise EditError(UNKNOWN)

    changed = set()
    connections = {}
    for entry in reversed(branch):
        if (
            entry.parent
            and not entry.steps
            and entry.graph_hash != journal.items[entry.parent - 1].graph_hash
        ):
            changed.update(entry.changed)
        for step in entry.steps:
            if step.op in {"group", "connect"}:
                slots = {owners.get(key) for key in step.ids}
                if None in slots or len(slots) != 1:
                    kind = "group" if step.op == "group" else "connection"
                    raise EditError(
                        f"Cross-panel or unassigned {kind} involving {', '.join(step.ids[:4])}. Undo it before replacing a panel."
                    )
                if step.op == "connect":
                    connections[frozenset(step.ids)] = owners[step.ids[0]]
            elif step.op == "duplicate":
                # Corroborate Studio copy IDs with the creating step and its diff.
                copies = {key[:140]: owners[key] for key in step.ids if key in owners}
                for new in entry.changed:
                    prefix, _, suffix = new.rpartition("-copy-")
                    if new not in owners and suffix.isdigit() and prefix in copies:
                        owners[new] = copies[prefix]
            elif step.op in {"front", "back"}:
                changed.update(set(step.ids).intersection(entry.changed))
    for obj in sheet.graph.layers:
        if obj.id not in owners and obj.source and obj.target:
            pair = frozenset((obj.source, obj.target))
            if pair in connections:
                owners[obj.id] = connections[pair]
    return changed


def inspect_panel(
    journal: Journal,
    base: Sheet,
    sheet: Sheet,
    inventory: Membership | None,
    *,
    letter: str,
    letters: str,
    legend: str,
) -> tuple[set[str], dict[str, str], tuple[str, ...]]:
    if inventory is None:
        members = _legacy(base, letters, legend)
        edited = set()
    else:
        members = inventory.members
        edited = set(inventory.edited)
    anchors = {f"folio-{k}": k for k in letters}
    if legend:
        anchors["shared-key"] = "page"
    if anchors.keys() & members.keys() or (set(members.values()) | edited) - set(
        letters
    ):
        raise EditError(UNKNOWN)
    owners = members | anchors
    changed = _trace(journal, owners, sheet)
    check_links(sheet.graph.layers, owners)
    before = base.objects
    now = before if base is sheet else sheet.objects
    if before.keys() - owners.keys():
        raise EditError(UNKNOWN)
    # Compare immutable layers as well as journal steps. Proof corrections, deletions
    # and structural edits need not have a replayable instruction.
    if before is not now:
        changed.update(
            k for k in before.keys() | now.keys() if before.get(k) != now.get(k)
        )
        for slot in letters:
            if [k for k in before if owners[k] == slot] != [
                k for k in now if owners[k] == slot
            ]:
                edited.add(slot)
    edited.update(owners[k] for k in changed if k in owners and owners[k] in letters)
    target = {k for k, owner in owners.items() if owner == letter}
    conflicts = []
    for label, keys in (
        ("locked", sheet.locked),
        ("hidden", sheet.invisible),
        ("aliases", sheet.aliases),
    ):
        if hits := target.intersection(keys):
            conflicts.append(f"{label} ({', '.join(sorted(hits)[:3])})")
    touched = sorted(target.intersection(changed | sheet.review | sheet.revised))
    if letter in edited or touched:
        names = f" ({', '.join(touched[:3])})" if touched else ""
        conflicts.append("local edits" + names)
    if conflicts:
        raise EditError(
            f"Panel {letter} has "
            + ", ".join(conflicts)
            + ". Undo these changes or use an earlier plate."
        )
    # Retain IDs of consumed group members when a mark still refers to them.
    required = set(now)
    for layer in sheet.graph.layers:
        required.add(layer.owner)
        required.update(mark.owner for mark in layer.marks)
    kept = {
        key: slot
        for key, slot in owners.items()
        if slot != letter and key not in anchors and key in required
    }
    return target - anchors.keys(), kept, tuple(sorted(edited))


def splice(
    sheet: Sheet, letter: str, target: set[str], placed: tuple[ObjectLayer, ...]
) -> Sheet:
    """Keep the exact object order on both sides, including hidden layers."""
    layers = sheet.graph.layers
    positions = [i for i, obj in enumerate(layers) if obj.id in target]
    if (
        not positions
        or len(positions) != len(target)
        or positions[-1] - positions[0] + 1 != len(positions)
    ):
        raise EditError(
            f"Panel {letter} no longer forms one layer block. Undo the stacking change first."
        )
    page = Graph(
        w=sheet.graph.w,
        h=sheet.graph.h,
        title=sheet.graph.title,
        poster=sheet.graph.poster,
        layers=(*layers[: positions[0]], *placed, *layers[positions[-1] + 1 :]),
    )
    return sheet.model_copy(update={"graph": page})
