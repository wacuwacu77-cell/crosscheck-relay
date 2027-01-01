"""Local handoff policy. The caller supplies trusted status, execution and state adapters."""

from dataclasses import dataclass, replace
from typing import Literal

PROVIDERS = {"codex", "claude", "copilot"}
# Automatic cross-provider dispatch is limited to advisory work.
ADVISORY = {"research", "plan", "challenge"}


@dataclass(frozen=True)
class Stage:
    id: str
    providers: tuple[str, ...]

    def __post_init__(self):
        if (self.id not in ADVISORY or not self.providers
                or set(self.providers) - PROVIDERS
                or len(set(self.providers)) != len(self.providers)):
            raise ValueError("An advisory stage needs distinct approved providers")


@dataclass(frozen=True)
class ProviderStatus:
    state: Literal["available", "exhausted", "unknown"]
    recovery_at: int | None = None
    observed_at: int | None = None


@dataclass(frozen=True)
class Checkpoint:
    index: int = 0
    phase: str = "ready"
    provider: str | None = None
    attempted: tuple[str, ...] = ()
    retry_at: int | None = None
    recovery_floors: tuple[tuple[str, int], ...] = ()
    unresolved_quota: tuple[tuple[str, int], ...] = ()
    detail: str = ""
    stage_boundary_at: int | None = None


class QuotaFailure(Exception):
    """Trusted adapter confirmed quota exhaustion before any side effects."""

    def __init__(self, recovery_at=None, observed_at=None):
        super().__init__("Confirmed provider quota failure")
        self.recovery_at = recovery_at
        self.observed_at = observed_at


class ResultSavedError(Exception):
    """A valid result was saved before a later adapter failure."""


def run_next(stages, checkpoint, now, status, execute, save, *, clock=None):
    """Run at most one successful stage; execute returns its trusted completion time."""
    def store(cp):
        save(cp)
        return cp

    if type(checkpoint.index) is not int or not 0 <= checkpoint.index <= len(stages):
        raise ValueError("Invalid checkpoint index")
    if checkpoint.phase in {"done", "blocked", "cancelled"}:
        return checkpoint
    if checkpoint.phase == "running":
        return store(replace(checkpoint, phase="blocked",
                             detail="Previous invocation requires reconciliation"))
    previous_wait = checkpoint if checkpoint.phase == "deferred" else None
    earlier_attempts = checkpoint.attempted if checkpoint.phase in {"quota", "deferred"} else ()
    if previous_wait is not None:
        checkpoint = replace(checkpoint, phase="ready", attempted=(), retry_at=None)
    if checkpoint.phase not in {"ready", "quota"}:
        raise ValueError("Invalid checkpoint phase")
    if checkpoint.index == len(stages):
        return store(replace(checkpoint, phase="done"))

    stage = stages[checkpoint.index]
    if (set(checkpoint.attempted) | set(earlier_attempts)) - set(stage.providers):
        raise ValueError("Checkpoint has an unapproved attempt")
    floors = dict(checkpoint.recovery_floors)
    unresolved = dict(checkpoint.unresolved_quota)
    boundary = checkpoint.stage_boundary_at
    exhausted = {}

    def mark_current_unresolved(provider):
        if boundary is None:
            confirmed = checkpoint.index == 0 or provider in earlier_attempts
        else:
            confirmed = boundary < unresolved[provider] <= now
        if confirmed or provider in earlier_attempts:
            exhausted[provider] = None

    completed = None
    try:
        for provider in stage.providers:
            current = status(provider)
            if clock is not None:
                now = clock()
            if not isinstance(current, ProviderStatus) or current.state not in {
                "available", "exhausted", "unknown"
            }:
                raise ValueError("Invalid provider status")
            if current.state == "exhausted":
                known = floors.get(provider)
                reset = current.recovery_at
                observed = current.observed_at
                if type(reset) is int and type(observed) is int and reset <= observed:
                    reset = None
                # An observation from a closed window cannot confirm fresh exhaustion.
                if (known is not None and now >= known
                        and (type(observed) is not int or observed < known)
                        and (type(reset) is not int or reset <= known)):
                    continue
                if type(reset) is int and (
                    provider not in unresolved or (
                        type(observed) is int and unresolved[provider] < observed < reset
                    )
                ):
                    known = max(known or 0, reset)
                    floors[provider] = known
                    unresolved.pop(provider, None)
                elif type(reset) is not int:
                    # An undated denial cannot prove it was observed in a later stage.
                    seen = observed if type(observed) is int else (
                        now if boundary is None else boundary
                    )
                    if known is None or seen >= known:
                        unresolved[provider] = max(unresolved.get(provider, 0), seen)
                if provider in unresolved:
                    mark_current_unresolved(provider)
                    continue
                if known is not None and now >= known and (
                    type(current.observed_at) is not int
                    or not known <= current.observed_at <= now
                ):
                    continue
                exhausted[provider] = floors.get(provider)
                continue
            floor = floors.get(provider)
            if provider in unresolved:
                mark_current_unresolved(provider)
                continue
            if floor is not None and now < floor:
                exhausted[provider] = floor
                continue
            if floor is not None and (type(current.observed_at) is not int
                                      or not floor <= current.observed_at <= now):
                continue
            recovered_attempt = (
                provider in earlier_attempts and floor is not None and now >= floor
                and type(current.observed_at) is int and floor <= current.observed_at <= now
            )
            if current.state != "available" or (
                provider in checkpoint.attempted and not recovered_attempt
            ):
                continue
            if provider != stage.providers[0] and stage.providers[0] not in exhausted:
                continue
            checkpoint = store(replace(checkpoint, phase="running", provider=provider,
                                       recovery_floors=tuple(sorted(floors.items())),
                                       unresolved_quota=tuple(sorted(unresolved.items())),
                                       retry_at=None, detail=""))
            try:
                completed_at = execute(stage, provider)
            except QuotaFailure as exc:
                observed = exc.observed_at
                seen = observed if type(observed) is int and observed >= now else now
                if type(exc.recovery_at) is int and exc.recovery_at > seen:
                    floors[provider] = max(floors.get(provider, 0), exc.recovery_at)
                else:
                    unresolved[provider] = seen
                exhausted[provider] = floors.get(provider)
                checkpoint = store(replace(
                    checkpoint, phase="quota", attempted=checkpoint.attempted + (provider,),
                    recovery_floors=tuple(sorted(floors.items())),
                    unresolved_quota=tuple(sorted(unresolved.items())),
                    detail="Confirmed quota exhaustion",
                ))
            else:
                index = checkpoint.index + 1
                boundary = completed_at if type(completed_at) is int and completed_at >= now else None
                completed = Checkpoint(index=index,
                                       stage_boundary_at=boundary,
                                       recovery_floors=tuple(sorted(floors.items())),
                                       unresolved_quota=tuple(sorted(unresolved.items())),
                                       phase="done" if index == len(stages) else "ready")
                break
    except ResultSavedError:
        raise
    except Exception as exc:
        return store(replace(checkpoint, phase="blocked",
                             detail=f"Adapter error: {type(exc).__name__}"))
    if completed is not None:
        return store(completed)
    all_waiting = all(type(exhausted.get(p)) is int and exhausted[p] > now
                      for p in stage.providers)
    recoveries = [t for t in exhausted.values() if type(t) is int and t > now]
    if previous_wait is not None and not checkpoint.attempted and not all_waiting:
        pending_at = [
            floors[p] for p in stage.providers
            if p in floors and floors[p] <= now and p not in unresolved
            and p not in exhausted
        ]
        retry_at = min(recoveries + pending_at, default=previous_wait.retry_at)
        waiting = replace(previous_wait, retry_at=retry_at,
                          recovery_floors=tuple(sorted(floors.items())),
                          unresolved_quota=tuple(sorted(unresolved.items())))
        return waiting if waiting == previous_wait else store(waiting)
    if recoveries:
        return store(replace(checkpoint, phase="deferred", provider=None,
                             attempted=tuple(dict.fromkeys((*earlier_attempts, *checkpoint.attempted))),
                             retry_at=min(recoveries), recovery_floors=tuple(sorted(floors.items())),
                             unresolved_quota=tuple(sorted(unresolved.items())),
                             detail="Await provider recovery"))
    return store(replace(checkpoint, phase="blocked", provider=None,
                         recovery_floors=tuple(sorted(floors.items())),
                         unresolved_quota=tuple(sorted(unresolved.items())),
                         detail="No confirmed eligible provider and recovery time"))
