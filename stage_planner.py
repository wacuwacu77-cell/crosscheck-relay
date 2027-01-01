"""Select the minimum workflow before making any model calls."""

ORDER = ("research", "plan", "challenge", "implement", "test",
         "verify", "audit1", "audit2")
INTENTS = {"read", "research", "verify", "change", "diagnose", "plan"}


def plan(intents, *, risk=0, required=(), behavior_change=True):
    """Inputs are facts classified by the coordinator, not guessed from keywords."""
    intents, required = set(intents), set(required)
    if not intents or intents - INTENTS or required - set(ORDER):
        raise ValueError("Unknown or missing task intent or required stage")
    if type(risk) is not int or not 0 <= risk <= 3:
        raise ValueError("Risk must be 0 through 3")
    if type(behavior_change) is not bool:
        raise ValueError("behavior_change must be boolean")
    chosen = set(required)
    if "research" in intents or "diagnose" in intents:
        chosen.add("research")
    if "verify" in intents:
        chosen.add("verify")
    if "plan" in intents:
        chosen.add("plan")
    if "change" in intents:
        chosen.update(("implement", "test"))
        if risk >= 1 or behavior_change:
            chosen.add("plan")
        if risk >= 2:
            chosen.update(("challenge", "verify"))
        if risk == 3:
            chosen.add("audit2")
    if "audit2" in chosen:
        chosen.add("audit1")
    return tuple(stage for stage in ORDER if stage in chosen)
