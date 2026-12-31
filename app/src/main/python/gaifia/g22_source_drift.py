"""G22: time/context-specific reliability and correlated-source diagnostics."""
from __future__ import annotations
from dataclasses import dataclass
from typing import Mapping
from .g21_source_reliability import SourceProfile, estimate_source_profiles

@dataclass(frozen=True, slots=True)
class Drift:
    source: str
    early_reliability: float
    recent_reliability: float
    change: float
    drifted: bool
    early_count: int
    recent_count: int

@dataclass(frozen=True, slots=True)
class ErrorLink:
    source_a: str
    source_b: str
    shared_error_rate: float
    comparable_items: int
    linked: bool

@dataclass(frozen=True, slots=True)
class G22Result:
    profiles: tuple[SourceProfile, ...]
    drift: tuple[Drift, ...]
    error_links: tuple[ErrorLink, ...]

def _slice(observations, items):
    return {source: {item: labels[item] for item in items if item in labels}
            for source, labels in observations.items()}

def analyze_source_drift(
    anchor_truth: Mapping[str, bool],
    anchor_observations: Mapping[str, Mapping[str, bool | None]],
    *, early_items: tuple[str, ...], recent_items: tuple[str, ...],
    drift_threshold: float = 0.20,
) -> tuple[Drift, ...]:
    """Compare disjoint earlier and recent labelled anchor windows."""
    if not 0 < drift_threshold <= 1:
        raise ValueError("drift_threshold must be in (0, 1]")
    if set(early_items) & set(recent_items):
        raise ValueError("anchor windows must be disjoint")
    early_truth={k:anchor_truth[k] for k in early_items if k in anchor_truth}
    recent_truth={k:anchor_truth[k] for k in recent_items if k in anchor_truth}
    early=estimate_source_profiles(early_truth,_slice(anchor_observations,early_items))
    recent=estimate_source_profiles(recent_truth,_slice(anchor_observations,recent_items))
    em={p.source:p for p in early}; rm={p.source:p for p in recent}
    out=[]
    for source in sorted(set(em)|set(rm)):
        a=em.get(source); b=rm.get(source)
        ar=a.reliability if a else 0.5
        br=b.reliability if b else 0.5
        out.append(Drift(source,ar,br,br-ar,
            bool(a and b and abs(br-ar)>=drift_threshold),
            a.anchors_seen if a else 0,b.anchors_seen if b else 0))
    return tuple(out)

def detect_correlated_errors(
    anchor_truth: Mapping[str, bool],
    anchor_observations: Mapping[str, Mapping[str, bool | None]],
    *, minimum_shared_errors: int = 3,
    link_rate: float = 0.60,
) -> tuple[ErrorLink, ...]:
    """Find source pairs that make the same wrong claim on the same anchors."""
    if minimum_shared_errors < 1 or not 0 < link_rate <= 1:
        raise ValueError("invalid correlation thresholds")
    sources=sorted(anchor_observations); out=[]
    for i,a in enumerate(sources):
        for b in sources[i+1:]:
            common=[item for item,truth in anchor_truth.items()
                    if anchor_observations[a].get(item) is not None
                    and anchor_observations[b].get(item) is not None]
            shared=0
            either_error=0
            for item in common:
                a_wrong=anchor_observations[a][item] != anchor_truth[item]
                b_wrong=anchor_observations[b][item] != anchor_truth[item]
                shared += int(a_wrong and b_wrong
                              and anchor_observations[a][item] == anchor_observations[b][item])
                either_error += int(a_wrong or b_wrong)
            rate=shared/either_error if either_error else 0.0
            out.append(ErrorLink(a,b,rate,len(common),
                shared>=minimum_shared_errors and rate>=link_rate))
    return tuple(out)

def run_g22_diagnostics(*, seeds: tuple[int,...]=tuple(range(30)),
                        anchor_count:int=40, early_count:int=20,
                        drift_threshold:float=0.20)->G22Result:
    """Deterministic synthetic diagnostic with stable, drifting and correlated sources."""
    if not seeds or anchor_count < 6 or not 2 <= early_count < anchor_count:
        raise ValueError("invalid G22 benchmark dimensions")
    # A fixed benchmark world aggregates independent seed partitions into one
    # larger anchor set; task labels are never used.
    import random
    truth={}; obs={s:{} for s in ("stable","drifter","colluder_a","colluder_b")}
    for seed in seeds:
        rng=random.Random(seed*7919)
        for i in range(anchor_count):
            item=f"{seed}:{i}"; gold=bool(rng.getrandbits(1)); truth[item]=gold
            recent=i>=early_count
            # Draw one shared shock per item, then apply it to both correlated sources.
            shared_flip=rng.random()<0.35
            for s in obs:
                if s=="stable": flip=rng.random()<0.08
                elif s=="drifter": flip=rng.random()<(0.08 if not recent else 0.48)
                else: flip=shared_flip
                obs[s][item]=not gold if flip else gold
    early=tuple(k for k in truth if int(k.split(":")[1])<early_count)
    recent=tuple(k for k in truth if int(k.split(":")[1])>=early_count)
    return G22Result(
        estimate_source_profiles(truth,_slice(obs,recent)),
        analyze_source_drift(truth,obs,early_items=early,recent_items=recent,
                             drift_threshold=drift_threshold),
        detect_correlated_errors(truth,obs,minimum_shared_errors=3,link_rate=0.60),
    )

__all__=["Drift","ErrorLink","G22Result","analyze_source_drift",
         "detect_correlated_errors","run_g22_diagnostics"]
