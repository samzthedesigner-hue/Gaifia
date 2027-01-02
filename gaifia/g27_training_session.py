"""G27: restart-safe, bounded continuous training sessions.
The caller supplies the same ordered episode manifest on every resume. Each
episode commits independently; an atomic digest-checked journal records the
next episode. This orchestrates the registered arithmetic, n-ary expression, relational-chain and branching-relational learners.
"""
from __future__ import annotations
from dataclasses import asdict, dataclass
import json, os, tempfile, time, fcntl
from pathlib import Path
from typing import Iterable
from .core import BudgetExceeded, GaifiaError, ResourceBudget, stable_digest
from .persistent_store import PersistentCognitiveStore
from .g26_learning_cohort import LearningEpisode
from .g24_learning_cycle import run_arithmetic_learning_cycle
from .g29_nary_learning_cycle import NaryLearningEpisode, run_nary_learning_cycle
from .g31_relational_learning_cycle import RelationalLearningEpisode, run_relational_learning_cycle
from .g32_branching_learning_cycle import BranchingRelationalLearningEpisode, run_branching_relational_learning_cycle
from .procedure_lifecycle import RelationalRuleAdapter

_SCHEMA = 2

@dataclass(frozen=True, slots=True)
class SessionProgress:
    session_id: str
    total_episodes: int
    next_episode: int
    completed: tuple[str, ...]
    learned: tuple[str, ...]
    not_learned: tuple[str, ...]
    deferred: tuple[str, ...]
    invalid: tuple[str, ...]
    paused: bool
    @property
    def complete(self) -> bool:
        return self.next_episode == self.total_episodes and not self.paused

def _episode_data(row: LearningEpisode | NaryLearningEpisode | RelationalLearningEpisode | BranchingRelationalLearningEpisode) -> dict:
    if isinstance(row, LearningEpisode):
        data = {"domain": "arithmetic", "episode_id": row.episode_id,
                "procedure_id": row.procedure_id,
                "training": [asdict(x) for x in row.training],
                "validation": [asdict(x) for x in row.validation],
                "provenance": asdict(row.provenance),
                "max_operators": row.max_operators,
                "constants": list(row.constants)}
    elif isinstance(row, NaryLearningEpisode):
        data = {"domain": "nary_integer_expression",
                "episode_id": row.episode_id, "procedure_id": row.procedure_id,
                "training": [asdict(x) for x in row.training],
                "validation": [asdict(x) for x in row.validation],
                "provenance": asdict(row.provenance),
                "max_operators": row.max_operators,
                "constants": list(row.constants),
                "max_abs_value": row.max_abs_value}
    elif isinstance(row, RelationalLearningEpisode):
        adapter = RelationalRuleAdapter()
        data = {"domain": row.domain, "episode_id": row.episode_id,
                "procedure_id": row.procedure_id,
                "target_predicate": row.target_predicate,
                "training_facts": [adapter._atom(x) for x in row.training_facts],
                "training_positive": [adapter._atom(x) for x in row.training_positive],
                "training_negative": [adapter._atom(x) for x in row.training_negative],
                "validation_facts": [adapter._atom(x) for x in row.validation_facts],
                "validation_positive": [adapter._atom(x) for x in row.validation_positive],
                "validation_negative": [adapter._atom(x) for x in row.validation_negative],
                "provenance": asdict(row.provenance),
                "min_body_length": row.min_body_length,
                "max_body_length": row.max_body_length}
    elif isinstance(row, BranchingRelationalLearningEpisode):
        adapter = RelationalRuleAdapter()
        data = {"domain": row.domain, "episode_id": row.episode_id,
                "procedure_id": row.procedure_id, "target_predicate": row.target_predicate,
                "training_facts": [adapter._atom(x) for x in row.training_facts],
                "training_positive": [adapter._atom(x) for x in row.training_positive],
                "training_negative": [adapter._atom(x) for x in row.training_negative],
                "validation_facts": [adapter._atom(x) for x in row.validation_facts],
                "validation_positive": [adapter._atom(x) for x in row.validation_positive],
                "validation_negative": [adapter._atom(x) for x in row.validation_negative],
                "provenance": asdict(row.provenance), "body_length": row.body_length,
                "max_variables": row.max_variables}
    else:
        raise GaifiaError("unsupported training episode type")
    return data

def _atomic_write(path: Path, raw: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp",
                                     dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(raw); stream.flush(); os.fsync(stream.fileno())
        os.replace(temporary, path)
    except Exception:
        try: os.unlink(temporary)
        except FileNotFoundError: pass
        raise

def _load(path: Path) -> dict:
    try:
        envelope = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(envelope, dict) or envelope.get("schema") not in (1, _SCHEMA):
            raise GaifiaError("unsupported training-session journal schema")
        payload, digest = envelope.get("payload"), envelope.get("digest")
        if not isinstance(payload, dict) or stable_digest(payload) != digest:
            raise GaifiaError("training-session journal integrity check failed")
        return payload
    except GaifiaError: raise
    except (OSError, ValueError, TypeError) as exc:
        raise GaifiaError(f"invalid training-session journal: {exc}") from exc

def _save(path: Path, payload: dict) -> None:
    envelope = {"schema": _SCHEMA, "payload": payload,
                "digest": stable_digest(payload)}
    _atomic_write(path, json.dumps(envelope, sort_keys=True,
                                   separators=(",", ":"), allow_nan=False))

def _run_training_session_unlocked(store: PersistentCognitiveStore,
                         session_path: str | os.PathLike[str],
                         session_id: str, episodes: Iterable[LearningEpisode | NaryLearningEpisode | RelationalLearningEpisode | BranchingRelationalLearningEpisode], *,
                         max_episodes: int | None = None,
                         budget_per_episode: ResourceBudget | None = None
                         ) -> SessionProgress:
    """Advance a durable session under cumulative, restart-persistent budgets.

    A budget-exhausted episode remains at the cursor. Resume with the same
    manifest and equal-or-higher resource limits to continue safely.
    """
    if not session_id or not session_id.strip():
        raise GaifiaError("session_id must be non-empty")
    if max_episodes is not None and max_episodes < 0:
        raise GaifiaError("max_episodes cannot be negative")
    rows = tuple(episodes)
    if not rows: raise GaifiaError("training session requires at least one episode")
    ids, procedures = [x.episode_id for x in rows], [x.procedure_id for x in rows]
    if (any(not x.strip() for x in ids + procedures)
            or len(set(ids)) != len(ids) or len(set(procedures)) != len(procedures)):
        raise GaifiaError("episode and procedure IDs must be non-empty and unique")
    journal = Path(session_path)
    if journal.resolve() == store.path.resolve():
        raise GaifiaError("session journal and cognitive store must use different paths")
    manifest_digest = stable_digest([_episode_data(x) for x in rows])
    if journal.exists():
        state = _load(journal)
        state.setdefault("budget_limits", None)
        state.setdefault("budget_usage", {"steps": 0, "candidates": 0,
                                          "records": 0, "wall_seconds": 0.0})
        if state.get("session_id") != session_id:
            raise GaifiaError("session_id does not match existing journal")
        if state.get("manifest_digest") != manifest_digest:
            raise GaifiaError("episode manifest changed; refusing unsafe resume")
        if state.get("total_episodes") != len(rows):
            raise GaifiaError("episode count does not match existing journal")
        cursor = state.get("next_episode")
        if isinstance(cursor, bool) or not isinstance(cursor, int) or not 0 <= cursor <= len(rows):
            raise GaifiaError("training-session journal cursor is outside the episode manifest")
        completed = state.get("completed")
        if not isinstance(completed, list) or completed != ids[:cursor]:
            raise GaifiaError("training-session completed episodes do not match its cursor")
        categories = []
        for key in ("learned", "not_learned", "deferred", "invalid"):
            values = state.get(key)
            if (not isinstance(values, list)
                    or any(not isinstance(value, str) for value in values)
                    or len(values) != len(set(values))):
                raise GaifiaError(f"training-session journal {key} category is malformed")
            categories.append(values)
        classified = state["learned"] + state["not_learned"] + state["deferred"]
        if (len(classified) != len(set(classified))
                or set(classified) != set(completed)
                or not set(state["invalid"]).issubset(set(state["not_learned"]))):
            raise GaifiaError("training-session outcome categories do not match committed episodes")
        usage_state = state.get("budget_usage")
        if not isinstance(usage_state, dict):
            raise GaifiaError("training-session budget usage is malformed")
        for key in ("steps", "candidates", "records", "wall_seconds"):
            value = usage_state.get(key)
            if (isinstance(value, bool) or not isinstance(value, (int, float))
                    or not __import__("math").isfinite(value) or value < 0):
                raise GaifiaError(f"training-session budget usage is invalid: {key}")
    else:
        state = {"session_id": session_id, "manifest_digest": manifest_digest,
                 "total_episodes": len(rows), "next_episode": 0,
                 "completed": [], "learned": [], "not_learned": [],
                 "deferred": [], "invalid": [],
                 "budget_limits": None,
                 "budget_usage": {"steps": 0, "candidates": 0,
                                  "records": 0, "wall_seconds": 0.0}}
        _save(journal, state)
    usage = state["budget_usage"]
    if budget_per_episode is None:
        if state["budget_limits"] is not None:
            raise GaifiaError("resuming a budgeted session requires its budget")
    else:
        limits = {"steps": budget_per_episode.max_steps,
                  "candidates": budget_per_episode.max_candidates,
                  "records": budget_per_episode.max_records,
                  "wall_seconds": budget_per_episode.max_wall_seconds}
        previous = state["budget_limits"]
        if previous is not None and any(limits[k] < previous[k] for k in limits):
            raise GaifiaError("session resource limits cannot be reduced on resume")
        state["budget_limits"] = limits
        budget_per_episode.steps_used = usage["steps"]
        budget_per_episode.candidates_used = usage["candidates"]
        budget_per_episode.records_used = usage["records"]
        budget_per_episode._started = time.monotonic() - usage["wall_seconds"]
        _save(journal, state)

    def save_budget_usage():
        if budget_per_episode is None:
            return
        usage["steps"] = budget_per_episode.steps_used
        usage["candidates"] = budget_per_episode.candidates_used
        usage["records"] = budget_per_episode.records_used
        usage["wall_seconds"] = max(usage["wall_seconds"],
                                    time.monotonic() - budget_per_episode._started)
        _save(journal, state)

    processed = 0
    while state["next_episode"] < len(rows):
        if max_episodes is not None and processed >= max_episodes: break
        row = rows[state["next_episode"]]
        try:
            existing = store.get(row.procedure_id)
            if existing is not None:
                if store.get("experience:" + row.procedure_id) is None:
                    raise GaifiaError("procedure exists without its source experience")
                outcome = "learned"
            elif isinstance(row, LearningEpisode):
                result = run_arithmetic_learning_cycle(
                    store, row.procedure_id, row.training, row.validation,
                    row.provenance, max_operators=row.max_operators,
                    constants=row.constants, budget=budget_per_episode)
                outcome = result.status
            elif isinstance(row, NaryLearningEpisode):
                result = run_nary_learning_cycle(
                    store, row.procedure_id, row.training, row.validation,
                    row.provenance, max_operators=row.max_operators,
                    constants=row.constants, max_abs_value=row.max_abs_value,
                    budget=budget_per_episode)
                outcome = result.status
            elif isinstance(row, RelationalLearningEpisode):
                result = run_relational_learning_cycle(store, row,
                    budget=budget_per_episode)
                outcome = result.status
            elif isinstance(row, BranchingRelationalLearningEpisode):
                result = run_branching_relational_learning_cycle(store, row,
                    budget=budget_per_episode)
                outcome = result.status
            else:
                raise GaifiaError("unsupported training episode type")
        except BudgetExceeded:
            save_budget_usage()
            break
        except GaifiaError as exc:
            state["invalid"].append(f"{row.episode_id}:{exc}")
            outcome = "invalid"
        save_budget_usage()
        state["completed"].append(row.episode_id)
        if outcome == "learned": state["learned"].append(row.episode_id)
        elif outcome == "deferred": state["deferred"].append(row.episode_id)
        else: state["not_learned"].append(row.episode_id)
        state["next_episode"] += 1
        processed += 1
        _save(journal, state)
    return SessionProgress(session_id, len(rows), state["next_episode"],
        tuple(state["completed"]), tuple(state["learned"]),
        tuple(state["not_learned"]), tuple(state["deferred"]),
        tuple(state["invalid"]), state["next_episode"] < len(rows))


def run_training_session(store: PersistentCognitiveStore,
                         session_path: str | os.PathLike[str],
                         session_id: str,
                         episodes: Iterable[LearningEpisode | NaryLearningEpisode | RelationalLearningEpisode | BranchingRelationalLearningEpisode], *,
                         max_episodes: int | None = None,
                         budget_per_episode: ResourceBudget | None = None,
                         lock_timeout_seconds: float = 30.0) -> SessionProgress:
    """Run one writer per journal; competing processes wait or fail closed.

    The OS releases the advisory lock after crashes, so stale lock files never
    block recovery. The journal remains the source of truth, not the lock file.
    """
    if (isinstance(lock_timeout_seconds, bool)
            or not isinstance(lock_timeout_seconds, (int, float))
            or lock_timeout_seconds < 0):
        raise GaifiaError("lock_timeout_seconds must be non-negative")
    journal = Path(session_path)
    lock_path = journal.with_name(journal.name + ".lock")
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    if lock_path.is_symlink():
        raise GaifiaError("training session lock cannot be a symbolic link")
    flags = os.O_CREAT | os.O_RDWR
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        descriptor = os.open(lock_path, flags, 0o600)
    except OSError as exc:
        raise GaifiaError("training session lock could not be opened safely") from exc
    try:
        deadline = time.monotonic() + float(lock_timeout_seconds)
        while True:
            try:
                fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    raise GaifiaError("training session is already active; lock wait timed out")
                time.sleep(min(0.05, max(0.0, deadline - time.monotonic())))
        return _run_training_session_unlocked(
            store, journal, session_id, episodes, max_episodes=max_episodes,
            budget_per_episode=budget_per_episode)
    finally:
        try:
            fcntl.flock(descriptor, fcntl.LOCK_UN)
        finally:
            os.close(descriptor)

__all__ = ["SessionProgress", "run_training_session"]
