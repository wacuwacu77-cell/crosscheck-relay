"""Deterministic selection only; no model invocation or quota inference."""

_CODEX = "codex"
_CLAUDE = "claude"
_COPILOT = "copilot"
_LUNA = "gpt-6-luna"
_SOL = "gpt-6.2-sol"
_ASTRA62 = "gpt-6.2-astra"
_ASTRA63 = "gpt-6.3-astra"

_PROFILES = {
    "research": [
        [(_CODEX, _LUNA, "low")],
        [(_CODEX, _SOL, "medium")],
        [(_CODEX, _ASTRA62, "high")],
        [(_CODEX, _ASTRA63, "xhigh")],
    ],
    "test": [
        [(_CODEX, _SOL, "low")],
        [(_CODEX, _SOL, "medium")],
        [(_CODEX, _ASTRA62, "high")],
        [(_CODEX, _ASTRA63, "xhigh")],
    ],
    "challenge": [
        [(_CODEX, _SOL, "medium")],
        [(_CODEX, _SOL, "medium")],
        [(_CODEX, _ASTRA62, "high")],
        [(_CODEX, _ASTRA63, "xhigh")],
    ],
    "audit1": [
        [(_CODEX, _SOL, "medium"), (_CODEX, _ASTRA62, "medium")],
        [(_CODEX, _SOL, "medium"), (_CODEX, _ASTRA62, "medium")],
        [(_CODEX, _ASTRA62, "high"), (_CODEX, _ASTRA63, "high")],
        [(_CODEX, _ASTRA62, "xhigh"), (_CODEX, _ASTRA63, "xhigh")],
    ],
    "audit2": [
        [(_CODEX, _ASTRA62, "medium"), (_CODEX, _SOL, "medium")],
        [(_CODEX, _ASTRA62, "medium"), (_CODEX, _SOL, "medium")],
        [(_CODEX, _ASTRA63, "high"), (_CODEX, _ASTRA62, "high")],
        [(_CODEX, _ASTRA63, "xhigh"), (_CODEX, _ASTRA62, "xhigh")],
    ],
    "plan": [
        [(_CLAUDE, "sonnet", "medium")],
        [(_CLAUDE, "sonnet", "medium")],
        [(_CLAUDE, "sonnet", "high"), (_CLAUDE, "opus", "high")],
        [(_CLAUDE, "opus", "high")],
    ],
    "verify": [
        [(_CLAUDE, "sonnet", "medium")],
        [(_CLAUDE, "sonnet", "medium")],
        [(_CLAUDE, "sonnet", "high"), (_CLAUDE, "opus", "high")],
        [(_CLAUDE, "opus", "high")],
    ],
    "implement": [[], [], [], []],
}


def _level(value):
    if type(value) is not int or not 0 <= value <= 3:
        raise ValueError("level must be an integer from 0 to 3")
    return value


def _inventory(inventory):
    if not isinstance(inventory, list):
        raise ValueError("inventory must be a list")
    identities = {}
    for item in inventory:
        if not isinstance(item, dict):
            raise ValueError("inventory entries must be dictionaries")
        for key in ("provider", "model", "canonical_id", "effort"):
            if not isinstance(item.get(key), str) or not item[key].strip():
                raise ValueError(f"inventory entry requires nonempty {key}")
        for key in ("available", "approved"):
            if type(item.get(key)) is not bool:
                raise ValueError(f"inventory entry requires boolean {key}")
        key = (item["provider"], item["model"])
        canonical = item["canonical_id"]
        if key in identities and identities[key] != canonical:
            raise ValueError("Conflicting canonical IDs for the same model")
        identities[key] = canonical
        if item["provider"] == _COPILOT:
            if item["model"] != "auto":
                _level(item.get("capability_level"))
            elif type(item.get("opaque_approved")) is not bool:
                raise ValueError("Copilot auto requires explicit opaque_approved")
    return inventory


def _candidates(role, level, inventory, excluded):
    if role == "implement":
        effort = ("low", "medium", "high", "xhigh")[level]
        eligible = [
            item for item in inventory
            if item["provider"] == _COPILOT
            and item["available"] and item["approved"]
            and item["canonical_id"] not in excluded
        ]
        explicit = [
            item for item in eligible
            if item["model"] != "auto"
            and item["effort"] == effort
            and item["capability_level"] >= level
        ]
        yield from sorted(explicit, key=lambda item: (
            item["capability_level"], item["canonical_id"], item["model"]))
        yield from (
            item for item in eligible
            if item["model"] == "auto" and item["effort"] == "auto"
            and item["opaque_approved"] and level <= 1
        )
        return
    for provider, model, effort in _PROFILES[role][level]:
        for item in inventory:
            if (
                item["provider"] == provider
                and item["model"] == model
                and item["effort"] == effort
                and item["available"] is True
                and item["approved"] is True
                and item["canonical_id"] not in excluded
            ):
                yield item


def _selected(item):
    opaque = item["provider"] == _COPILOT and item["model"] == "auto"
    return {
        "status": "OK",
        "provider": item["provider"],
        "model": item["model"],
        "canonical_id": item["canonical_id"],
        "effort": item["effort"],
        "reason": (
            "Approved opaque auto routing; actual model and effort are unspecified."
            if opaque
            else "First eligible profile candidate."
        ),
    }


def select(role, level, inventory, *, exclude=()):
    if not isinstance(role, str) or role not in _PROFILES:
        raise ValueError("unknown role")
    _level(level)
    _inventory(inventory)
    if isinstance(exclude, (str, bytes)):
        raise ValueError("exclude must be an iterable of canonical IDs")
    try:
        excluded = set(exclude)
    except TypeError as exc:
        raise ValueError("exclude must be an iterable of canonical IDs") from exc
    if any(not isinstance(value, str) or not value.strip() for value in excluded):
        raise ValueError("excluded canonical IDs must be nonempty strings")
    item = next(_candidates(role, level, inventory, excluded), None)
    if item is not None:
        return _selected(item)
    return {
        "status": "BLOCKED",
        "provider": None,
        "model": None,
        "canonical_id": None,
        "effort": None,
        "reason": "No eligible profile candidate.",
    }


def pair(level1, level2, inventory, *, audit2_inventory=None):
    """Select both audits together, independently of any prior verdict."""
    _level(level1)
    _level(level2)
    _inventory(inventory)
    second_inventory = inventory if audit2_inventory is None else _inventory(audit2_inventory)
    # Enforce consistent alias resolution across the two role-specific inventories.
    _inventory(inventory + second_inventory)
    for first in _candidates("audit1", level1, inventory, set()):
        for second in _candidates("audit2", level2, second_inventory, {first["canonical_id"]}):
            return {
                "status": "OK",
                "audit1": _selected(first),
                "audit2": _selected(second),
            }
    return {
        "status": "BLOCKED",
        "audit1": None,
        "audit2": None,
        "reason": "No eligible pair with distinct canonical IDs.",
    }


def assess(difficulty, uncertainty, risk, capability):
    values = (difficulty, uncertainty, risk, capability)
    return max(2 if value is None else _level(value) for value in values)
