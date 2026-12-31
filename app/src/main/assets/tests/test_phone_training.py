import hashlib, json
from pathlib import Path
from gaifia.dacs import DemandActivatedSubsystems, ResourceDescriptor
from gaifia.g25_curriculum import fingerprint_text
from phone_training import train_staged_dataset, add_user_dataset, save_recovery_checkpoint, recover_latest_checkpoint
from gaifia.core import CognitiveRecord, Provenance
from gaifia.persistent_store import PersistentCognitiveStore

def _stage_rows(tmp_path, dataset_id, rows):
    state=tmp_path/"state"
    staged=state/"datasets"/"staged"
    staged.mkdir(parents=True)
    filename="sample.jsonl"
    path=staged/filename
    raw=b"".join((json.dumps(row,sort_keys=True,separators=(",",":"))+"\n").encode() for row in rows)
    path.write_bytes(raw)
    (staged/"sample.metadata.json").write_text(json.dumps({
        "dataset_id":dataset_id,"revision":"test-revision","status":"eligible_staged_not_learned"
    }))
    dacs=DemandActivatedSubsystems(state)
    dacs.register(ResourceDescriptor("staged:"+dataset_id+":"+filename,
        "datasets/staged/"+filename,"test-revision",hashlib.sha256(raw).hexdigest(),
        len(raw),"application/jsonl","mathematics"))
    return state,filename

def test_staged_arithmetic_examples_train_through_registered_local_adapter(tmp_path):
    dataset="local/test-arithmetic"
    rows=[]
    for i,(x,y) in enumerate([(2,3),(4,5),(7,2),(11,9)],1):
        task={"task_type":"arithmetic","task_id":"addition-v1","x":x,"y":y,"output":x+y}
        rows.append({"experience_id":f"e{i}","dataset_id":dataset,"domain":"mathematics",
            "group_id":f"source-group-{i}","content":json.dumps(task,sort_keys=True),
            "content_fingerprint":fingerprint_text(json.dumps(task,sort_keys=True)),
            "source_locator":f"sample.jsonl#L{i}"})
    state,filename=_stage_rows(tmp_path,dataset,rows)
    result=json.loads(train_staged_dataset(str(state),dataset,filename,1))
    assert result["status"] in {"complete","paused_or_in_progress"}
    assert result["episodes_total"]==1
    assert result["execution"]=="on_device_only"

def test_unregistered_dataset_rows_are_not_claimed_as_training(tmp_path):
    dataset="local/unregistered"
    row={"experience_id":"e1","dataset_id":dataset,"domain":"programming","group_id":"g1",
        "content":json.dumps({"task_type":"unknown_task","task_id":"t1"}),
        "content_fingerprint":"0"*64,"source_locator":"x#1"}
    state,filename=_stage_rows(tmp_path,dataset,[row])
    result=json.loads(train_staged_dataset(str(state),dataset,filename,1))
    assert result["status"]=="no_trainable_records"
    assert "no_registered_adapter_for_task_type" in result["rejected"][0]


def test_user_pasted_text_is_staged_as_observation_without_false_competence_claim(tmp_path):
    state=tmp_path/'state'; state.mkdir()
    source=tmp_path/'pasted.txt'
    source.write_text('Water contains hydrogen.\\nThe Earth orbits the Sun.\\n',encoding='utf-8')
    result=json.loads(add_user_dataset(str(source),str(state),'my science notes','natural_sciences',
        'User supplied','CC0-1.0','https://creativecommons.org/publicdomain/zero/1.0/',
        0.9,'User supplied text; rights and safety checked',True,'text'))
    assert result['status']=='eligible_staged_not_learned'
    assert result['accepted_records']==2
    trained=json.loads(train_staged_dataset(str(state),result['dataset_id'],
        result['staged_resource_id'].split(':',2)[2]))
    assert trained['status']=='no_trainable_records'
    assert 'observations only' in trained['message'].lower()

def test_recovery_restores_corrupt_cognitive_store_from_verified_archive(tmp_path):
    state=tmp_path/'state'; state.mkdir()
    store=PersistentCognitiveStore(state/'cognitive-state.json')
    store.add(CognitiveRecord('known-fact','proposition',{'value':'preserve'},
        Provenance('test','human',revision='1')))
    saved=json.loads(save_recovery_checkpoint(str(state)))
    assert saved['status']=='saved'
    (state/'cognitive-state.json').write_text('{broken',encoding='utf-8')
    recovered=json.loads(recover_latest_checkpoint(str(state)))
    assert recovered['restored'] is True
    restored=PersistentCognitiveStore(state/'cognitive-state.json')
    assert restored.get('known-fact') is not None

def test_valid_newer_cognitive_store_is_not_rolled_back_to_old_checkpoint(tmp_path):
    state=tmp_path/'state'; state.mkdir()
    store=PersistentCognitiveStore(state/'cognitive-state.json')
    store.add(CognitiveRecord('first','proposition',{'value':1},Provenance('test','human',revision='1')))
    save_recovery_checkpoint(str(state))
    store=PersistentCognitiveStore(state/'cognitive-state.json')
    store.add(CognitiveRecord('second','proposition',{'value':2},Provenance('test','human',revision='1')))
    result=json.loads(recover_latest_checkpoint(str(state)))
    assert result['restored'] is False
    current=PersistentCognitiveStore(state/'cognitive-state.json')
    assert current.get('second') is not None


def test_user_jsonl_language_dataset_learns_group_disjoint_construction(tmp_path):
    state=tmp_path/'state'; state.mkdir()
    source=tmp_path/'language.jsonl'
    examples=[
        ('e1','g1','Birds eat seeds.',{'subject':[0,5],'relation':[6,9],'object':[10,15]}),
        ('e2','g2','Plants absorb sunlight.',{'subject':[0,6],'relation':[7,13],'object':[14,22]}),
        ('e3','g3','Children read books.',{'subject':[0,8],'relation':[9,13],'object':[14,19]}),
        ('e4','g4','Robots move objects.',{'subject':[0,6],'relation':[7,11],'object':[12,19]}),
    ]
    rows=[]
    for eid,group,text,spans in examples:
        rows.append(json.dumps({'task_type':'language_construction','task_id':'simple-transitive',
            'text':text,'spans':spans,'speech_act':'statement','polarity':True,
            'experience_id':eid,'group_id':group},sort_keys=True))
    source.write_text('\\n'.join(rows)+'\\n',encoding='utf-8')
    result=json.loads(add_user_dataset(str(source),str(state),'language corpus','languages',
        'User supplied','CC0-1.0','https://creativecommons.org/publicdomain/zero/1.0/',
        0.95,'Annotated language construction examples; rights and safety reviewed',True,'jsonl'))
    assert result['status']=='eligible_staged_not_learned'
    report=json.loads(train_staged_dataset(str(state),result['dataset_id'],
        result['staged_resource_id'].split(':',2)[2]))
    assert report['status']=='complete',report
    assert 'simple-transitive' in report['learned']
    store=PersistentCognitiveStore(state/'cognitive-state.json')
    assert any(row.kind=='language_construction' for row in store.records())


def test_staged_procedure_trace_dataset_learns_only_allowlisted_replayable_steps(tmp_path):
    dataset='local/procedure-traces'
    rows=[]
    groups=[f'g{i}' for i in range(16)]
    ranked=sorted(groups,key=lambda key:hashlib.sha256(key.encode()).hexdigest())
    validation=set(ranked[:4])
    for index,group in enumerate(groups):
        negative=group in validation and index%2==0
        a=index+2; b=index+3; actual=a+b
        rows.append({'experience_id':f'trace-{index}','dataset_id':dataset,
            'domain':'programming','group_id':group,
            'content':json.dumps({'task_type':'procedure_trace','task_id':'add-two',
                'input':{'left':a,'right':b},
                'steps':[{'operation_id':'add_int','inputs':{'left':'$input.left','right':'$input.right'},
                    'observed_output':actual}],
                'expected_output':actual+(1 if negative else 0),'negative':negative},sort_keys=True),
            'content_fingerprint':'0'*64,'source_locator':f'traces.jsonl#L{index+1}'})
    # Set the held-out partition to contain both positive and negative examples.
    for index,group in enumerate(ranked[:4]):
        row=next(x for x in rows if x['group_id']==group)
        obj=json.loads(row['content']); obj['negative']=(index%2==1)
        obj['expected_output']=obj['input']['left']+obj['input']['right']+(1 if obj['negative'] else 0)
        row['content']=json.dumps(obj,sort_keys=True)
    for row in rows:
        row['content_fingerprint']=hashlib.sha256(row['content'].encode()).hexdigest()
    state,filename=_stage_rows(tmp_path,dataset,rows)
    report=json.loads(train_staged_dataset(str(state),dataset,filename,1))
    assert report['status']=='complete',report
    assert 'add-two' in report['learned']
    store=PersistentCognitiveStore(state/'cognitive-state.json')
    assert any(row.kind=='trace_induced_procedure' for row in store.records())


def test_plain_text_dataset_learns_lexical_distributions_with_heldout_transfer(tmp_path):
    dataset='local/plain-language'
    texts=['Birds eat seeds','Birds eat fruit','Plants eat seeds','Plants eat fruit',
           'Children read books','Students read books','Robots read books','Teachers read books']
    rows=[]
    for index,text in enumerate(texts):
        rows.append({'experience_id':f'lex-{index}','dataset_id':dataset,'domain':'languages',
            'group_id':f'g{index}','content':text,'content_fingerprint':fingerprint_text(text),
            'source_locator':f'corpus.txt#L{index+1}'})
    state,filename=_stage_rows(tmp_path,dataset,rows)
    report=json.loads(train_staged_dataset(str(state),dataset,filename,1))
    assert report['status']=='complete',report
    assert 'plain-text-corpus:languages' in report['learned']
    from gaifia.lexical_learning import lexical_profile
    store=PersistentCognitiveStore(state/'cognitive-state.json')
    profile=lexical_profile('Teachers read seeds',store)
    assert profile['known_token_count']==3


def test_user_csv_dataset_is_stream_normalized_as_structured_records(tmp_path):
    state=tmp_path/'state'; state.mkdir()
    source=tmp_path/'arithmetic.csv'
    source.write_text(
        "task_type,task_id,x,y,output"+chr(10)+
        "arithmetic,add-v1,2,3,5"+chr(10)+
        "arithmetic,add-v1,4,5,9"+chr(10),encoding='utf-8')
    result=json.loads(add_user_dataset(str(source),str(state),'csv arithmetic','mathematics',
        'User supplied','CC0-1.0','https://creativecommons.org/publicdomain/zero/1.0/',
        0.9,'CSV arithmetic examples; rights and safety reviewed',True,'csv'))
    assert result['status']=='eligible_staged_not_learned'
    staged=state/'datasets'/'staged'
    staged_file=next(staged.glob('*.jsonl'))
    first=json.loads(staged_file.read_text(encoding='utf-8').splitlines()[0])
    assert json.loads(first['content'])['task_type']=='arithmetic'
    assert result['accepted_records']==2


def test_user_tsv_dataset_is_stream_normalized_as_structured_records(tmp_path):
    state=tmp_path/'state'; state.mkdir()
    source=tmp_path/'facts.tsv'
    source.write_text(
        "task_type"+chr(9)+"task_id"+chr(9)+"predicate"+chr(10)+
        "knowledge_fact"+chr(9)+"facts-v1"+chr(9)+"contains"+chr(10),encoding='utf-8')
    result=json.loads(add_user_dataset(str(source),str(state),'tsv facts','natural_sciences',
        'User supplied','CC0-1.0','https://creativecommons.org/publicdomain/zero/1.0/',
        0.9,'TSV knowledge facts; rights and safety reviewed',True,'tsv'))
    assert result['status']=='eligible_staged_not_learned'
    assert result['accepted_records']==1


def test_user_intervention_pair_dataset_reaches_g53_heldout_evaluation(tmp_path):
    from gaifia.developmental_curriculum import _run_user_intervention_curriculum
    dataset='local/g53-intervention'
    rows=[]
    partitions=(('training',8),('validation',4),('final_test',4))
    for partition,count in partitions:
        for index in range(count):
            changed=(index%2==0)
            pair_id=partition+'-'+str(index)
            task={'task_type':'intervention_pair','task_id':'intervention-sensitivity-v1',
                'partition':partition,'pair_id':pair_id,'intervention_id':'treatment-A',
                'randomized':True,
                'control':{'label':False,'events':[
                    {'event_id':pair_id+'-c0','occurred_at':0,'actor':'a','action':'start'},
                    {'event_id':pair_id+'-c1','occurred_at':1,'actor':'b','action':'middle'},
                    {'event_id':pair_id+'-c2','occurred_at':2,'actor':'c','action':'end'}]},
                'treated':{'label':changed,'events':[
                    {'event_id':pair_id+'-t0','occurred_at':0,'actor':'x','action':'start'},
                    {'event_id':pair_id+'-t1','occurred_at':1,'actor':'y','action':'middle'},
                    {'event_id':pair_id+'-t2','occurred_at':2,'actor':'x' if changed else 'z','action':'end'}]}}
            content=json.dumps(task,sort_keys=True)
            rows.append({'experience_id':pair_id,'dataset_id':dataset,'domain':'natural_sciences',
                'group_id':partition+'-group-'+str(index),'content':content,
                'content_fingerprint':hashlib.sha256(content.encode()).hexdigest(),
                'source_locator':'interventions.jsonl#'+pair_id})
    state,filename=_stage_rows(tmp_path,dataset,rows)
    imported=json.loads(train_staged_dataset(str(state),dataset,filename,1))
    assert imported['intervention_pair_observations']==16
    assert 'intervention_pair_observations_pending_G53' in imported['not_learned'][0]
    store=PersistentCognitiveStore(state/'cognitive-state.json')
    results,rejected=_run_user_intervention_curriculum(store)
    assert not rejected,rejected
    assert len(results)==1
    assert results[0]['status']=='passed',results[0]


def test_adusc_bootstrap_name_covers_full_stack_and_tokenizes_requested_prompt_losslessly(tmp_path):
    from phone_training import install_bootstrap_persona
    report=json.loads(install_bootstrap_persona(str(tmp_path)))
    assert report["name"]=="ADUSC"
    assert report["acronym_expansion"]=="Autonomous Developmental Unified Symbolic Cognition"
    assert report["display_name_template"]=="ADUSC-{successful_deployment_trial}-350M"
    assert report["parameter_designation"]=="350M CCU"
    assert report["training_started"] is False
    store=PersistentCognitiveStore(tmp_path/"cognitive-state.json")
    record=store.get("bootstrap-persona:adusc:v2")
    assert record is not None
    payload=record.payload
    assert payload["successful_deployment_trial"] is None
    assert payload["capacity_equivalent"]["is_neural_parameter_count"] is False
    assert len(payload["tokens"])==payload["token_count"]
    assert len(payload["lossless_token_spans"])==payload["lossless_token_count"]
    source=payload["source_prompt"]
    covered={position for token in payload["lossless_token_spans"]
             for position in range(token["start"],token["end"])}
    assert all(char.isspace() or position in covered
               for position,char in enumerate(source))
    assert "LuminaLabs founder" in source
    assert "Address the user as Sir" in source
    assert "human companion" in source
    assert "well-being" in source
    assert payload["tokenization_status"]=="tokenized_not_trained"


def test_runtime_inspection_reports_adusc_stack_without_neural_weight_claims():
    from phone_training import inspect_runtime
    runtime=json.loads(inspect_runtime())
    assert runtime["architecture_name"]=="ADUSC"
    assert runtime["architecture_acronym_expansion"]=="Autonomous Developmental Unified Symbolic Cognition"
    assert runtime["neural_weights"] is False
    assert runtime["parameter_count_is_intelligence_metric"] is False
    assert runtime["nominal_parameter_target"]==350000000


def test_exported_package_uses_adusc_identity_and_pending_trial_until_deployment(tmp_path):
    import zipfile
    from phone_training import install_bootstrap_persona, export_cognitive_package
    state=tmp_path/"state"
    state.mkdir()
    install_bootstrap_persona(str(state))
    plan=tmp_path/"plan.json"
    plan.write_text(json.dumps({
        "schema":1,"status":"approved","session_id":"identity-export-test",
        "source":{"source_id":"synthetic","source_kind":"synthetic_generated",
                  "revision":"1","license":"CC0-1.0"},
        "episodes":[]
    }),encoding="utf-8")
    output=tmp_path/"ADUSC-PENDING-TRIAL-350M.gaifia"
    result=json.loads(export_cognitive_package(str(state),str(output),str(plan)))
    assert result["deployment_name"]=="ADUSC-PENDING-TRIAL-350M"
    with zipfile.ZipFile(output,"r") as archive:
        manifest=json.loads(archive.read("package-manifest.json"))
    assert manifest["architecture_name"]=="ADUSC"
    assert manifest["architecture_acronym_expansion"]=="Autonomous Developmental Unified Symbolic Cognition"
    assert manifest["successful_deployment_trial"] is None
    assert manifest["parameter_designation"]=="350M CCU"
    assert manifest["capacity_equivalent"]["unit"]=="CCU"
    assert manifest["bootstrap_prompt_tokenization"]=="tokenized_not_trained"
    assert manifest["fully_qualified_final_ai"] is False
