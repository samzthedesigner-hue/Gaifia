import pytest
from gaifia.programming_analysis import analyze_python_source
from gaifia.core import GaifiaError

def test_static_python_analysis_extracts_functions_calls_and_control_flow():
    source = "def add(x: int, y: int) -> int:\n    if x:\n        return sum([x, y])\n    return y\n"
    result=analyze_python_source(source)
    assert result.language=="python"
    assert result.function_count==1
    assert result.call_count==1
    assert result.conditional_count>=1
    predicates={x["predicate"] for x in result.facts}
    assert {"defines_function","function_parameter","parameter_annotation","calls","contains_condition"} <= predicates

def test_static_python_analysis_never_executes_source():
    result=analyze_python_source("raise RuntimeError('must not execute')")
    assert result.node_count>0

def test_static_python_analysis_rejects_syntax_errors_and_resource_excess():
    with pytest.raises(GaifiaError): analyze_python_source("def broken(:")
    with pytest.raises(GaifiaError): analyze_python_source("x=1",max_bytes=1)
