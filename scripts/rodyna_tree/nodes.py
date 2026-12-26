"""Data model for the unified family tree engine.

These classes are deliberately *thin*: they describe topology and
person-data, not visual layout. Layout (CSS classes, positioning) is
computed by ``renderer`` based on this structure.

Vocabulary:
  • Card   – a single person node (real person from declarations OR
             a placeholder defined by a schema).
  • Couple – a pair of Cards linked by marriage (current or ex).
  • Row    – a horizontal row at one generation level. Contains Cards
             and/or Couples.
  • Tree   – an ordered list of Rows from oldest generation to youngest.

Every Card carries:
  • ``role`` – one of ``start`` (the main person / declarant),
    ``target`` (the relation this schema explains), or
    ``intermediate`` (a bridging link).
  • ``person`` – actual data when present (real-tree mode) or a
    placeholder label (schema mode).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Person:
    """Minimal person data – what the card displays."""

    name: str = ""
    first_name: str = ""
    patronymic: str = ""
    current_surname: str = ""
    gender: str = "unknown"           # male / female / unknown
    relation_label: str = ""          # «батько», «дочка», «основна особа»…
    placeholder: bool = True          # True for schema cards and inferred ones
    provenance: str = ""
    provenance_short: str = ""
    gender_dispute: bool = False
    extra: dict = field(default_factory=dict)


@dataclass
class Card:
    role: str = "intermediate"        # start | target | intermediate
    person: Person = field(default_factory=Person)
    # Free-form CSS hint used by the renderer to add classes like "self".
    css_role: str = ""
    # Stable topology metadata. DB-backed schemes use this to render from
    # relationship edges instead of row-specific visual heuristics.
    node_id: str = ""
    generation: int = 0
    x_order: int = 0

    @property
    def is_start(self) -> bool:
        return self.role == "start"

    @property
    def is_target(self) -> bool:
        return self.role == "target"


@dataclass
class Couple:
    """Two cards joined by a marriage link."""

    left: Card
    right: Card
    link_type: str = "current"        # current | ex
    # If this couple has its own parents shown above (compact ancestor
    # overlay), they appear here. Each entry is a ParentPair.
    ancestor_left: Optional["ParentPair"] = None
    ancestor_right: Optional["ParentPair"] = None
    # When a couple is rendered as a child row under parents, this says
    # which card is the child of the parents. The other card is the spouse.
    child_side: str = "left"          # left | right

    @property
    def has_ancestors(self) -> bool:
        return self.ancestor_left is not None or self.ancestor_right is not None


@dataclass
class ParentPair:
    left: Card
    right: Card


@dataclass
class GraphEdge:
    """A relationship edge between cards.

    ``parent_child`` edges may only connect adjacent generation rows.
    ``spouse`` edges may only connect cards inside the same generation row.
    """

    from_id: str
    to_id: str
    edge_type: str                     # parent_child | spouse
    link_type: str = "current"         # current | ex


@dataclass
class Row:
    """One horizontal row at a generation level.

    A row is either a single Card, a single Couple, or a list of Cards
    (siblings). Mixed rows (e.g. siblings + a couple) are represented as
    a children-bar where some entries are Cards and others are Couples.
    """

    kind: str                         # card | couple | couple_child | children | ex_partner_child
    items: list = field(default_factory=list)
    has_uplink: bool = False          # vertical line to previous generation
    single_child: bool = False
    # When this row is the «main row» containing the start card, mark it
    # so the renderer can attach gender-resolution hints, etc.
    contains_start: bool = False
    # Used only for kind="couple_child": which side of the couple is the
    # child connected to the parents on the row above.
    child_side: str = "left"

    @classmethod
    def single_card(cls, card: Card, *, has_uplink: bool = False) -> "Row":
        return cls(
            kind="card",
            items=[card],
            has_uplink=has_uplink,
            contains_start=card.is_start,
        )

    @classmethod
    def couple(cls, couple: Couple, *, has_uplink: bool = False) -> "Row":
        return cls(
            kind="couple",
            items=[couple],
            has_uplink=has_uplink,
            contains_start=couple.left.is_start or couple.right.is_start,
        )

    @classmethod
    def couple_child(
        cls,
        couple: Couple,
        *,
        child_side: str = "left",
        has_uplink: bool = True,
    ) -> "Row":
        couple.child_side = child_side
        return cls(
            kind="couple_child",
            items=[couple],
            has_uplink=has_uplink,
            child_side=child_side,
            contains_start=couple.left.is_start or couple.right.is_start,
        )

    @classmethod
    def children(cls, items: list, *, has_uplink: bool = True) -> "Row":
        return cls(
            kind="children",
            items=list(items),
            has_uplink=has_uplink,
            single_child=len(items) == 1,
            contains_start=any(
                (isinstance(it, Card) and it.is_start)
                or (isinstance(it, Couple)
                    and (it.left.is_start or it.right.is_start))
                for it in items
            ),
        )

    @classmethod
    def ex_partner_child(
        cls,
        *,
        ex_partner: Card,
        current_partner: Card,
        start: Card,
        child: Card,
    ) -> "Row":
        return cls(
            kind="ex_partner_child",
            items=[ex_partner, current_partner, start, child],
            has_uplink=False,
            contains_start=start.is_start,
        )


@dataclass
class Tree:
    """Top-level container: ordered rows + optional title."""

    rows: list[Row] = field(default_factory=list)
    title: str = ""
    # ``layout_mode="graph"`` means renderer should use ``graph_cards`` and
    # ``graph_edges`` as the source of truth. ``rows`` may still be present as
    # a compatibility fallback for older exports/tests while the migration is
    # in progress.
    layout_mode: str = ""
    graph_cards: list[Card] = field(default_factory=list)
    graph_edges: list[GraphEdge] = field(default_factory=list)

    def append(self, row: Row) -> None:
        self.rows.append(row)
