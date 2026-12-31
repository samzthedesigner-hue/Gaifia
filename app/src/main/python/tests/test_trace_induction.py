import hashlib

from gaifia.core import Provenance
from gaifia.persistent_store import PersistentCognitiveStore
from gaifia.trace_induction import learn_trace_procedure, execute_trace_procedure


def test_safe_trace_procedure_induction_replays_heldout_and_rejects_near_miss(tmp_path):
    groups=[f"g{i}" for i in range(16)]
    ranked=sorted(groups,key=lambda key:hashlib.sha256(key.encode()).hexdigest())
    validation=set(ranked[:4])
    rows=[]
    for index,group in enumerate(groups):
        negative=group in validation and index%2==0
        a=index+2
        b=index+3
        expected=a+b+(1 if negative else 0)
        rows.append({
            "experience_id":f"trace-{index}","group_id":group,
            "input":{"left":a,"right":b},
            "steps":[{"operation_id":"add_int",
                      "inputs":{"left":"$input.left","right":"$input.right"},
                      "observed_output":a+b}],
            "expected_output":expected,"negative":negative,
        })
    # Guarantee at least one held-out positive and negative trace independent
    # of the deterministic group-hash ordering.
    rows_by_group={row["group_id"]:row for row in rows}
    for index,group in enumerate(ranked[:4]):
        rows_by_group[group]["negative"]=(index%2==1)
        row=rows_by_group[group]
        a=row["input"]["left"];b=row["input"]["right"]
        row["expected_output"]=a+b+(1 if row["negative"] else 0)
    store=PersistentCognitiveStore(tmp_path/"state.json")
    result=learn_trace_procedure("addition-procedure",rows,store,
        Provenance("trace-fixture","synthetic",revision="1"))
    assert result["status"]=="learned",result
    assert result["positive_validation"]>=1
    assert result["negative_validation"]>=1
    assert execute_trace_procedure(store,result["procedure_id"],{"left":20,"right":22})==42
