"""G86: autonomous, restart-safe training campaign control.

This module is an orchestration kernel, not a learner. It never fabricates
losses or gate evidence: registered stage runners and production evaluators
must return measured evidence. A worker calls advance() repeatedly; all
schedule, burst/rest, telemetry and checkpoint decisions are durable.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, time, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Mapping
from zoneinfo import ZoneInfo
from .g55_training_contract import GateEvidence, GateStatus, gate_by_id, evaluate_gate
import hashlib
import json
import math
import os
import tempfile


class CampaignError(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class TrainingWindow:
    start_minute: int
    end_minute: int
    weekdays: tuple[int, ...] = (0, 1, 2, 3, 4, 5, 6)

    def __post_init__(self):
        if not (0 <= self.start_minute < 1440 and 0 <= self.end_minute < 1440):
            raise CampaignError("window minutes must be within a local day")
        if self.start_minute == self.end_minute:
            raise CampaignError("zero-length/all-day windows are ambiguous")
        if not self.weekdays or any(day not in range(7) for day in self.weekdays):
            raise CampaignError("window weekdays must be ISO weekday indexes 0..6")


@dataclass(frozen=True, slots=True)
class CampaignPolicy:
    campaign_id: str
    timezone_name: str
    windows: tuple[TrainingWindow, ...]
    burst_seconds: int = 2400
    rest_seconds: int = 1200
    thermal_recovery_seconds: int = 1500
    thermal_burst_seconds: int = 2700
    thermal_rest_seconds: int = 1200
    max_stage_attempts: int = 3
    stop_after_stages: int | None = None

    def __post_init__(self):
        if not self.campaign_id.strip():
            raise CampaignError("campaign_id is required")
        try:
            ZoneInfo(self.timezone_name)
        except Exception as exc:
            raise CampaignError("timezone must be a valid IANA identifier") from exc
        if not self.windows:
            raise CampaignError("at least one allowed training window is required")
        if self.burst_seconds != 2400 or self.rest_seconds != 1200:
            raise CampaignError("the mandatory normal cadence is 40 minutes active / 20 minutes rest")
        if (self.thermal_recovery_seconds, self.thermal_burst_seconds, self.thermal_rest_seconds) != (1500, 2700, 1200):
            raise CampaignError("thermal policy must be 25 minutes recovery followed by 45/20 cycles")
        if self.max_stage_attempts < 1:
            raise CampaignError("max_stage_attempts must be positive")


@dataclass(frozen=True, slots=True)
class StageOutcome:
    stage: str
    candidate_digest: str
    gate_evidence: GateEvidence
    metrics: Mapping[str, float]
    next_state: Mapping[str, Any] = field(default_factory=dict)
    reason: str = ""
    progress_state: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self):
        if len(self.candidate_digest) != 64 or any(c not in "0123456789abcdef" for c in self.candidate_digest):
            raise CampaignError("candidate_digest must be a lowercase SHA-256 digest")
        if not isinstance(self.gate_evidence, GateEvidence):
            raise CampaignError("stage outcome requires typed GateEvidence")
        for key, value in self.metrics.items():
            if not key or isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise CampaignError("stage metrics must be named finite numbers")


def _digest(value: Any) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    return hashlib.sha256(raw).hexdigest()


def _atomic_json(path: Path, payload: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    envelope = {"schema": 1, "payload": payload, "digest": _digest(payload)}
    raw = json.dumps(envelope, sort_keys=True, separators=(",", ":"), allow_nan=False)
    fd, temp = tempfile.mkstemp(prefix="." + path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
        try:
            directory_fd = os.open(path.parent, os.O_RDONLY)
            try:
                os.fsync(directory_fd)
            finally:
                os.close(directory_fd)
        except OSError:
            pass
    except Exception:
        try:
            os.unlink(temp)
        except FileNotFoundError:
            pass
        raise


def _read_checkpoint(path: Path) -> dict[str, Any]:
    try:
        envelope = json.loads(path.read_text(encoding="utf-8"))
        payload = envelope["payload"]
        if envelope.get("schema") != 1 or _digest(payload) != envelope.get("digest"):
            raise CampaignError("campaign checkpoint integrity failure")
        return payload
    except CampaignError:
        raise
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise CampaignError(f"campaign checkpoint is unreadable: {exc}") from exc


def _window_open(policy: CampaignPolicy, instant: datetime) -> bool:
    local = instant.astimezone(ZoneInfo(policy.timezone_name))
    minute = local.hour * 60 + local.minute
    weekday = local.weekday()
    for window in policy.windows:
        if window.start_minute < window.end_minute:
            if weekday in window.weekdays and window.start_minute <= minute < window.end_minute:
                return True
        else:
            if (weekday in window.weekdays and minute >= window.start_minute) or (
                (weekday - 1) % 7 in window.weekdays and minute < window.end_minute
            ):
                return True
    return False


class AutonomousTrainingCampaign:
    """Durable campaign coordinator; one instance owns one checkpoint path."""

    def __init__(self, policy: CampaignPolicy, checkpoint_path: str | os.PathLike[str],
                 stage_order: tuple[str, ...]):
        if not stage_order or len(set(stage_order)) != len(stage_order):
            raise CampaignError("stage_order must contain unique stage IDs")
        self.policy = policy
        self.path = Path(checkpoint_path)
        self.stage_order = tuple(stage_order)
        self._policy_digest = _digest({
            "campaign_id": policy.campaign_id, "timezone": policy.timezone_name,
            "windows": [asdict(x) for x in policy.windows],
            "burst_seconds": policy.burst_seconds, "rest_seconds": policy.rest_seconds,
            "thermal_recovery_seconds": policy.thermal_recovery_seconds,
            "thermal_burst_seconds": policy.thermal_burst_seconds,
            "thermal_rest_seconds": policy.thermal_rest_seconds,
            "stage_order": self.stage_order,
        })
        if self.path.exists():
            self.state = _read_checkpoint(self.path)
            if self.state.get("policy_digest") != self._policy_digest:
                raise CampaignError("campaign policy changed; refusing unsafe resume")
        else:
            self.state = {
                "campaign_id": policy.campaign_id, "policy_digest": self._policy_digest,
                "status": "configured", "stage_index": 0, "stage_attempts": {},
                "phase": "active", "phase_started_utc": None, "rest_until_utc": None,
                "thermal_mode": False, "thermal_events": 0, "stage_progress": {},
                "active_seconds": 0.0, "last_tick_utc": None, "metrics": [],
                "events": [], "candidate_state": {}, "tuning_history": [],
            }
            self._save("campaign_initialized", {"stage_order": list(self.stage_order)})

    def _save(self, event: str, details: Mapping[str, Any]) -> None:
        stamp = datetime.now(timezone.utc).isoformat()
        self.state["events"].append({"event": event, "at_utc": stamp, "details": dict(details)})
        _atomic_json(self.path, self.state)

    @property
    def current_stage(self) -> str | None:
        index = self.state["stage_index"]
        return self.stage_order[index] if index < len(self.stage_order) else None

    def record_metrics(self, metrics: Mapping[str, float], *, kind: str,
                       at: datetime | None = None) -> None:
        if kind not in ("training", "evaluation", "operations"):
            raise CampaignError("metric kind must be training, evaluation or operations")
        clean = {}
        for key, value in metrics.items():
            if not key or isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise CampaignError("metrics must be named finite numbers")
            clean[key] = float(value)
        self.state["metrics"].append({"kind": kind, "at_utc": (at or datetime.now(timezone.utc)).isoformat(),
                                      "stage": self.current_stage, "values": clean})
        self._save("metrics_recorded", {"kind": kind, "names": sorted(clean)})

    def propose_tuning(self, name: str, current: float, proposed: float,
                       minimum: float, maximum: float,
                       evaluate: Callable[[float], bool]) -> bool:
        """Canary one declared numeric parameter; accept only on evaluator approval."""
        values = (current, proposed, minimum, maximum)
        if any(isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x) for x in values):
            raise CampaignError("tuning values must be finite numbers")
        if not name or minimum > maximum or not minimum <= current <= maximum or not minimum <= proposed <= maximum:
            raise CampaignError("tuning proposal is outside its declared bounds")
        accepted = bool(evaluate(float(proposed)))
        row = {"name": name, "before": float(current), "proposed": float(proposed),
               "minimum": float(minimum), "maximum": float(maximum), "accepted": accepted}
        self.state["tuning_history"].append(row)
        self._save("tuning_accepted" if accepted else "tuning_rejected", row)
        return accepted

    def notify_thermal_throttle(self, *, now: datetime | None = None, reason: str = "Android thermal throttling") -> str:
        """Persist an immediate thermal hold; the in-progress stage cursor is retained."""
        instant = now or datetime.now(timezone.utc)
        if instant.tzinfo is None:
            raise CampaignError("now must be timezone-aware")
        self.state["thermal_mode"] = True
        self.state["thermal_events"] = int(self.state.get("thermal_events", 0)) + 1
        self.state["phase"] = "thermal_recovery"
        self.state["rest_until_utc"] = (
            instant + timedelta(seconds=self.policy.thermal_recovery_seconds)
        ).isoformat()
        self.state["active_seconds"] = 0.0
        self.state["status"] = "thermal_recovery"
        self._save("thermal_recovery_started", {
            "seconds": self.policy.thermal_recovery_seconds,
            "reason": reason,
            "thermal_event": self.state["thermal_events"],
            "stage": self.current_stage,
            "stage_progress_preserved": bool(self.state.get("stage_progress")),
        })
        return "thermal_recovery"

    def advance(self, runner: Callable[[str, float, Mapping[str, Any]], StageOutcome],
                production_qualifier: Callable[[Mapping[str, Any]], bool],
                *, now: datetime | None = None) -> str:
        """Perform at most one bounded training quantum/stage callback.

        The runner must enforce the supplied remaining-seconds deadline internally
        and return measured duration as metrics['active_seconds']. No training is
        invoked while outside a window or during mandatory rest.
        """
        instant = now or datetime.now(timezone.utc)
        if instant.tzinfo is None:
            raise CampaignError("now must be timezone-aware")
        if self.state["status"] in ("failed_safe", "production_ready", "stopped"):
            return self.state["status"]
        if self.state["phase"] in ("rest", "thermal_recovery"):
            rest_until = datetime.fromisoformat(self.state["rest_until_utc"])
            if instant < rest_until:
                return "thermal_recovery" if self.state["phase"] == "thermal_recovery" else "resting"
            completed_phase = self.state["phase"]
            self.state["phase"] = "active"
            self.state["phase_started_utc"] = None
            self.state["active_seconds"] = 0.0
            self.state["rest_until_utc"] = None
            self._save("thermal_recovery_completed" if completed_phase == "thermal_recovery"
                       else "mandatory_rest_completed",
                       {"thermal_mode": bool(self.state.get("thermal_mode", False))})
        if not _window_open(self.policy, instant):
            self.state["status"] = "scheduled_pause"
            self._save("outside_training_window", {})
            return "scheduled_pause"
        stage = self.current_stage
        if stage is None:
            if production_qualifier(self.state["candidate_state"]):
                self.state["status"] = "production_ready"
                self._save("production_qualification_passed", {})
                return "production_ready"
            self.state["status"] = "failed_safe"
            self._save("production_qualification_failed", {})
            return "failed_safe"
        burst_seconds = (self.policy.thermal_burst_seconds if self.state.get("thermal_mode")
                         else self.policy.burst_seconds)
        rest_seconds = (self.policy.thermal_rest_seconds if self.state.get("thermal_mode")
                        else self.policy.rest_seconds)
        remaining = burst_seconds - float(self.state["active_seconds"])
        if remaining <= 0:
            self.state["phase"] = "rest"
            self.state["rest_until_utc"] = (instant + timedelta(seconds=rest_seconds)).isoformat()
            self.state["status"] = "resting"
            self._save("mandatory_rest_started", {
                "seconds": rest_seconds, "mode": "thermal_45_20" if self.state.get("thermal_mode") else "normal_40_20"
            })
            return "resting"
        self.state["status"] = "training"
        runner_state = dict(self.state["candidate_state"])
        runner_state["__gaifia_stage_progress__"] = dict(self.state.get("stage_progress", {}))
        outcome = runner(stage, remaining, runner_state)
        if not isinstance(outcome, StageOutcome) or outcome.stage != stage:
            self.state["status"] = "failed_safe"
            self._save("invalid_stage_outcome", {"expected": stage})
            return "failed_safe"
        gate_ids = {
            "D0": "D0_FOUNDATION", "D1": "D1_GUIDED",
            "D2": "D2_PREFERENCE", "D3": "D3_POST",
            "D4": "D4_CONTINUAL", "D5": "D5_QUALIFICATION",
        }
        try:
            gate = gate_by_id(gate_ids.get(stage, stage))
            gate_passed = evaluate_gate(gate, outcome.gate_evidence)
        except Exception:
            self.state["status"] = "failed_safe"
            self._save("invalid_gate_evidence", {"stage": stage})
            return "failed_safe"
        duration = outcome.metrics.get("active_seconds")
        if duration is None or duration <= 0 or duration > remaining:
            self.state["status"] = "failed_safe"
            self._save("invalid_training_duration", {"remaining": remaining, "reported": duration})
            return "failed_safe"
        self.state["active_seconds"] += float(duration)
        if outcome.progress_state:
            self.state["stage_progress"] = dict(outcome.progress_state)
        self.record_metrics(outcome.metrics, kind="training", at=instant)
        if gate_passed:
            # Promote candidate state only after typed evidence satisfies its gate.
            promoted_state = dict(outcome.next_state)
            promoted_state.pop("__gaifia_stage_progress__", None)
            self.state["candidate_state"] = promoted_state
            self.state["stage_progress"] = {}
            self.state["stage_index"] += 1
            self.state["stage_attempts"][stage] = 0
            self._save("stage_gate_passed", {"stage": stage,
                                             "evidence_digest": outcome.gate_evidence.report_digest,
                                             "candidate_digest": outcome.candidate_digest})
        else:
            attempts = self.state["stage_attempts"].get(stage, 0) + 1
            self.state["stage_attempts"][stage] = attempts
            self._save("stage_gate_blocked", {"stage": stage, "attempt": attempts,
                                               "reason": outcome.reason,
                                               "evidence_digest": outcome.gate_evidence.report_digest})
            if attempts >= self.policy.max_stage_attempts:
                self.state["status"] = "failed_safe"
                self._save("stage_retry_limit_reached", {"stage": stage})
                return "failed_safe"
        if self.state["active_seconds"] >= burst_seconds:
            self.state["phase"] = "rest"
            self.state["rest_until_utc"] = (instant + timedelta(seconds=rest_seconds)).isoformat()
            self.state["status"] = "resting"
            self._save("mandatory_rest_started", {
                "seconds": rest_seconds, "mode": "thermal_45_20" if self.state.get("thermal_mode") else "normal_40_20"
            })
        else:
            self.state["status"] = "ready"
            self._save("quantum_committed", {"stage": stage, "active_seconds": duration})
        return self.state["status"]

    def snapshot(self) -> dict[str, Any]:
        return json.loads(json.dumps(self.state, sort_keys=True))
