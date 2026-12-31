"""Safe static structure extraction for programming examples.
Source is parsed as syntax data only; it is never executed.
"""
from __future__ import annotations
import ast, hashlib
from dataclasses import dataclass
from .core import GaifiaError

MAX_SOURCE_BYTES=256*1024
MAX_AST_NODES=20000
MAX_AST_DEPTH=128

@dataclass(frozen=True, slots=True)
class ProgrammingAnalysis:
    source_sha256: str
    language: str
    node_count: int
    function_count: int
    class_count: int
    call_count: int
    loop_count: int
    conditional_count: int
    facts: tuple[dict,...]

def analyze_python_source(source: str, *, max_bytes: int=MAX_SOURCE_BYTES,
                          max_nodes: int=MAX_AST_NODES,
                          max_depth: int=MAX_AST_DEPTH) -> ProgrammingAnalysis:
    if not isinstance(source,str): raise GaifiaError("program source must be text")
    raw=source.encode("utf-8")
    if not raw or len(raw)>max_bytes: raise GaifiaError("program source is empty or exceeds byte budget")
    if min(max_nodes,max_depth)<1: raise GaifiaError("AST budgets must be positive")
    try: tree=ast.parse(source,mode="exec",type_comments=True)
    except (SyntaxError,ValueError,MemoryError) as exc: raise GaifiaError("source is not valid supported Python syntax") from exc
    digest=hashlib.sha256(raw).hexdigest()
    facts=[]
    stack=[(tree,"module",0)]
    node_count=functions=classes=calls=loops=conditionals=0
    while stack:
        node,parent,depth=stack.pop()
        node_count+=1
        if node_count>max_nodes: raise GaifiaError("AST node budget exhausted")
        if depth>max_depth: raise GaifiaError("AST depth budget exhausted")
        kind=type(node).__name__
        node_id=f"{digest[:16]}:{node_count}"
        facts.append({"predicate":"node_type","arguments":[node_id,kind,parent]})
        if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)):
            functions+=1
            facts.append({"predicate":"defines_function","arguments":[parent,node.name]})
            for arg in node.args.posonlyargs+node.args.args+node.args.kwonlyargs:
                facts.append({"predicate":"function_parameter","arguments":[node.name,arg.arg]})
                if arg.annotation is not None:
                    facts.append({"predicate":"parameter_annotation","arguments":[arg.arg,ast.dump(arg.annotation,include_attributes=False)]})
            if node.returns is not None:
                facts.append({"predicate":"function_return_annotation","arguments":[node.name,ast.dump(node.returns,include_attributes=False)]})
        elif isinstance(node,ast.ClassDef):
            classes+=1
            facts.append({"predicate":"defines_class","arguments":[parent,node.name]})
        elif isinstance(node,ast.Call):
            calls+=1
            callee=(node.func.id if isinstance(node.func,ast.Name) else
                    node.func.attr if isinstance(node.func,ast.Attribute) else kind)
            facts.append({"predicate":"calls","arguments":[parent,callee]})
        elif isinstance(node,(ast.For,ast.AsyncFor,ast.While)):
            loops+=1; facts.append({"predicate":"contains_loop","arguments":[parent,kind]})
        elif isinstance(node,(ast.If,ast.IfExp,ast.Match)):
            conditionals+=1; facts.append({"predicate":"contains_condition","arguments":[parent,kind]})
        for child in reversed(list(ast.iter_child_nodes(node))):
            stack.append((child,node_id,depth+1))
    return ProgrammingAnalysis(digest,"python",node_count,functions,classes,calls,loops,conditionals,tuple(facts))

__all__=["ProgrammingAnalysis","analyze_python_source","MAX_SOURCE_BYTES","MAX_AST_NODES","MAX_AST_DEPTH"]
