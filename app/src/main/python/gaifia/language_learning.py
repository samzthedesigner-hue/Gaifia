"""G4: evidence-gated learning of compositional lexical constructions.

The learner uses explicitly annotated spans, group-disjoint held-out examples,
and literal templates with open semantic slots. It does not claim broad English
mastery from raw text or execute an external language model.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import re
from typing import Any, Iterable, Mapping

from .core import CognitiveRecord, GaifiaError, Provenance
from .g25_curriculum import Experience, fingerprint_text, split_experiences
from .persistent_store import PersistentCognitiveStore

SLOTS=("subject","relation","object")
_PLACEHOLDER=re.compile(r"\{(SUBJECT|RELATION|OBJECT)\}")


@dataclass(frozen=True,slots=True)
class LanguageConstructionResult:
    status:str
    construction_id:str
    template:str|None
    training_examples:tuple[str,...]
    validation_examples:tuple[str,...]
    reason:str


def _template(text:str,spans:Mapping[str,Any])->str:
    if not isinstance(text,str) or not text.strip() or not isinstance(spans,Mapping):
        raise GaifiaError("language example requires text and annotated spans")
    ranges=[]
    for slot in SLOTS:
        span=spans.get(slot)
        if not isinstance(span,(list,tuple)) or len(span)!=2:
            raise GaifiaError("every language example requires subject/relation/object spans")
        start,end=span
        if not isinstance(start,int) or not isinstance(end,int) or start<0 or end<=start or end>len(text):
            raise GaifiaError("language span is outside the source text")
        if not text[start:end].strip():
            raise GaifiaError("language span cannot be empty")
        ranges.append((start,end,slot))
    ranges.sort()
    if any(ranges[i][1]>ranges[i+1][0] for i in range(len(ranges)-1)):
        raise GaifiaError("semantic slot spans cannot overlap")
    parts=[]; cursor=0
    for start,end,slot in ranges:
        parts.append(text[cursor:start].casefold())
        parts.append("{"+slot.upper()+"}")
        cursor=end
    parts.append(text[cursor:].casefold())
    return "".join(parts)


def learn_language_construction(construction_id:str,examples:Iterable[Mapping[str,Any]],
                                store:PersistentCognitiveStore,provenance:Provenance,
                                *,validation_fraction:float=0.25)->LanguageConstructionResult:
    rows=tuple(examples)
    if not construction_id.strip() or len(rows)<4:
        return LanguageConstructionResult("rejected",construction_id,None,(),(),
            "at least four examples are required for group-disjoint learning")
    experiences=[]
    by_id={}
    for row in rows:
        eid=str(row.get("experience_id","")).strip()
        group=str(row.get("group_id","")).strip()
        text=row.get("text")
        if type(row.get("polarity",True)) is not bool:
            raise GaifiaError("language polarity must be boolean")
        if not eid or not group or not isinstance(text,str):
            raise GaifiaError("language experience identity, group and text are required")
        canonical=json.dumps(dict(row),sort_keys=True,ensure_ascii=False,separators=(",",":"))
        experiences.append(Experience(eid,provenance.source_id,"languages",group,
            canonical,fingerprint_text(canonical),str(row.get("source_locator",""))))
        by_id[eid]=dict(row)
    split=split_experiences(experiences,validation_fraction=validation_fraction,max_records=5000)
    if len(split.training)<2 or not split.validation:
        return LanguageConstructionResult("rejected",construction_id,None,
            tuple(x.experience_id for x in split.training),
            tuple(x.experience_id for x in split.validation),
            "group-disjoint split did not produce enough training and validation examples")
    train_templates={_template(by_id[x.experience_id]["text"],by_id[x.experience_id]["spans"])
        for x in split.training}
    if len(train_templates)!=1:
        return LanguageConstructionResult("rejected",construction_id,None,
            tuple(x.experience_id for x in split.training),
            tuple(x.experience_id for x in split.validation),
            "training examples do not share one compositional construction")
    template=next(iter(train_templates))
    acts={str(by_id[x.experience_id].get("speech_act","statement")) for x in split.training}
    if len(acts)!=1:
        return LanguageConstructionResult("rejected",construction_id,template,
            tuple(x.experience_id for x in split.training),
            tuple(x.experience_id for x in split.validation),
            "training speech acts conflict")
    act=next(iter(acts))
    polarity={bool(by_id[x.experience_id].get("polarity",True)) for x in split.training}
    if len(polarity)!=1:
        return LanguageConstructionResult("rejected",construction_id,template,
            tuple(x.experience_id for x in split.training),
            tuple(x.experience_id for x in split.validation),
            "training polarity conflicts; use separate construction IDs")
    polarity_value=next(iter(polarity))
    failed=[]
    for item in split.validation:
        row=by_id[item.experience_id]
        if _template(row["text"],row["spans"])!=template:
            failed.append(item.experience_id)
        if str(row.get("speech_act","statement"))!=act or bool(row.get("polarity",True))!=polarity_value:
            failed.append(item.experience_id)
    if failed:
        return LanguageConstructionResult("not_learned",construction_id,template,
            tuple(x.experience_id for x in split.training),
            tuple(x.experience_id for x in split.validation),
            "held-out construction transfer failed: "+",".join(sorted(set(failed))))
    record_id="language-construction:"+provenance.source_id+":"+provenance.revision+":"+construction_id
    payload={
        "schema":1,"construction_id":construction_id,"template":template,
        "slots":list(SLOTS),"speech_act":act,"polarity":polarity_value,
        "training_example_ids":[x.experience_id for x in split.training],
        "validation_example_ids":[x.experience_id for x in split.validation],
        "independent_training_groups":sorted({x.group_id for x in split.training}),
        "heldout_transfer_passed":True,"status":"validated_provisional",
    }
    if store.get(record_id) is None:
        store.add(CognitiveRecord(record_id,"language_construction",payload,provenance))
    return LanguageConstructionResult("learned",construction_id,template,
        tuple(payload["training_example_ids"]),tuple(payload["validation_example_ids"]),
        "group-disjoint held-out construction transfer passed")


def parse_with_learned_constructions(text:str,store:PersistentCognitiveStore)->dict:
    if not isinstance(text,str) or not text.strip():
        return {"status":"abstained","reason":"empty input"}
    matches=[]
    seen_constructions=set()
    for record in store.records():
        if record.kind!="language_construction" or record.status.value!="active":
            continue
        payload=record.payload
        identity=(payload.get("construction_id"),payload.get("template"))
        if identity in seen_constructions: continue
        seen_constructions.add(identity)
        template=payload.get("template")
        if not isinstance(template,str) or payload.get("heldout_transfer_passed") is not True:
            continue
        pieces=[]; cursor=0
        for match in _PLACEHOLDER.finditer(template):
            pieces.append(re.escape(template[cursor:match.start()]))
            slot=match.group(1).lower()
            pieces.append("(?P<"+slot+">.+?)")
            cursor=match.end()
        pieces.append(re.escape(template[cursor:]))
        pattern=re.compile("^"+"".join(pieces)+"$",re.IGNORECASE)
        found=pattern.match(text.casefold())
        if found:
            matches.append({"construction_id":payload["construction_id"],
                "slots":{slot:found.group(slot).strip() for slot in SLOTS},
                "speech_act":payload["speech_act"],"polarity":payload["polarity"],
                "record_id":record.record_id})
    if len(matches)==1:
        return {"status":"parsed","meaning":matches[0]}
    if len(matches)>1:
        return {"status":"ambiguous","candidate_count":len(matches)}
    return {"status":"abstained","reason":"no validated learned construction matched"}
