"""G4 lexical/constructional acquisition from plain text with held-out checks.

This learns lexical distributions and co-occurrence, not word meaning by
frequency alone. Semantic beliefs still require validated structured evidence.
"""
from __future__ import annotations

from collections import Counter
import hashlib
import re
from typing import Any, Iterable, Mapping

from .core import CognitiveRecord, Provenance
from .g25_curriculum import Experience, fingerprint_text, split_experiences
from .persistent_store import PersistentCognitiveStore

_WORD=re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)?",re.UNICODE)


def lexical_tokens(text:str)->tuple[str,...]:
    return tuple(x.casefold() for x in _WORD.findall(text))


def learn_lexical_corpus(task_id:str,examples:Iterable[Mapping[str,Any]],
                         store:PersistentCognitiveStore,provenance:Provenance,
                         *,minimum_token_coverage:float=0.20,
                         minimum_bigram_coverage:float=0.05)->dict:
    rows=tuple(dict(x) for x in examples)
    if len(rows)<4:
        return {"status":"rejected","reason":"at least four independent text examples are required"}
    experiences=[]; by_id={}
    for row in rows:
        eid=str(row.get("experience_id","")).strip()
        group=str(row.get("group_id","")).strip()
        text=row.get("text")
        if not eid or not group or not isinstance(text,str) or not text.strip():
            raise ValueError("lexical examples require identity, group and non-empty text")
        experiences.append(Experience(eid,provenance.source_id,"languages",group,
            text,fingerprint_text(text),str(row.get("source_locator",""))))
        by_id[eid]=row
    split=split_experiences(experiences,validation_fraction=0.25,max_records=100000)
    if len(split.training)<2 or not split.validation:
        return {"status":"rejected","reason":"group-disjoint lexical split is too small"}
    train_tokens=Counter()
    train_bigrams=Counter()
    for item in split.training:
        tokens=lexical_tokens(by_id[item.experience_id]["text"])
        train_tokens.update(tokens)
        train_bigrams.update(zip(tokens,tokens[1:]))
    validation_tokens=[]
    validation_bigrams=[]
    for item in split.validation:
        tokens=lexical_tokens(by_id[item.experience_id]["text"])
        validation_tokens.extend(tokens)
        validation_bigrams.extend(zip(tokens,tokens[1:]))
    if not train_tokens or not validation_tokens:
        return {"status":"not_learned","reason":"training or held-out corpus contains no lexical tokens"}
    token_coverage=sum(1 for token in validation_tokens if token in train_tokens)/len(validation_tokens)
    bigram_coverage=(sum(1 for pair in validation_bigrams if pair in train_bigrams)/len(validation_bigrams)
        if validation_bigrams else 0.0)
    if token_coverage<minimum_token_coverage or (validation_bigrams and bigram_coverage<minimum_bigram_coverage):
        return {"status":"not_learned","reason":"held-out lexical transfer coverage is below threshold",
            "token_coverage":token_coverage,"bigram_coverage":bigram_coverage}
    top_tokens=dict(train_tokens.most_common(20000))
    top_bigrams={" ".join(pair):count for pair,count in train_bigrams.most_common(50000)}
    model_id="lexical-model:"+provenance.source_id+":"+provenance.revision+":"+task_id
    payload={"schema":1,"task_id":task_id,"domain":"lexical_distributional",
        "token_counts":top_tokens,"bigram_counts":top_bigrams,
        "training_documents":len(split.training),"validation_documents":len(split.validation),
        "training_token_count":sum(train_tokens.values()),
        "validation_token_coverage":token_coverage,"validation_bigram_coverage":bigram_coverage,
        "heldout_transfer_passed":True,"semantic_meanings_inferred":False}
    if store.get(model_id) is None:
        store.add(CognitiveRecord(model_id,"lexical_construction",payload,provenance))
    return {"status":"learned","model_id":model_id,"training_documents":len(split.training),
        "validation_documents":len(split.validation),"token_coverage":token_coverage,
        "bigram_coverage":bigram_coverage,"vocabulary_size":len(top_tokens)}


def lexical_profile(text:str,store:PersistentCognitiveStore)->dict:
    tokens=lexical_tokens(text)
    counts=Counter()
    for record in store.records():
        if record.kind=="lexical_construction" and record.payload.get("heldout_transfer_passed") is True:
            counts.update(record.payload.get("token_counts",{}))
    known=[token for token in tokens if token in counts]
    return {"tokens":list(tokens),"known_tokens":known,
        "unknown_tokens":[token for token in tokens if token not in counts],
        "known_token_count":len(known),"token_count":len(tokens)}
