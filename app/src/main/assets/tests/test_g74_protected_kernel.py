import pytest

from gaifia.core import GaifiaError
from gaifia.g35_operation_runtime import CognitiveValue, OperationEffect, OperationRegistry, OperationSpec
from gaifia.g74_protected_kernel import ProtectedOperationKernel, verify_audit_entries


def make_kernel():
    registry = OperationRegistry()
    registry.register(OperationSpec("pure.read", "1", "read", {}, "text"),
                      lambda values: CognitiveValue("text", "ok"))
    registry.register(OperationSpec("file.write", "1", "write", {"data": "text"},
                                    "result", effect=OperationEffect.EXTERNAL),
                      lambda values: CognitiveValue("result", "written"))
    return ProtectedOperationKernel(registry)


def test_pure_operation_authorizes_without_grant():
    kernel = make_kernel()
    assert kernel.authorize(task_id="t", operation_id="pure.read")


def test_effectful_operation_requires_explicit_task_bound_grant():
    kernel = make_kernel()
    with pytest.raises(GaifiaError):
        kernel.validate_execution(task_id="t", operation_id="file.write",
                                  input_payload={"data": "x"}, now=10)
    grant = kernel.issue_grant(task_id="t", operation_id="file.write",
                               user_confirmed=True, now=10)
    assert kernel.validate_execution(task_id="t", operation_id="file.write",
                                     input_payload={"data": "x"}, grant=grant, now=11)
    assert not kernel.authorize(task_id="other", operation_id="file.write",
                                grant=grant, now=11)


def test_grant_expiry_and_missing_confirmation_are_enforced():
    kernel = make_kernel()
    with pytest.raises(GaifiaError):
        kernel.issue_grant(task_id="t", operation_id="file.write",
                           user_confirmed=False, now=10)
    grant = kernel.issue_grant(task_id="t", operation_id="file.write",
                               user_confirmed=True, ttl_seconds=1, now=10)
    assert not kernel.authorize(task_id="t", operation_id="file.write",
                                grant=grant, now=12)


def test_input_size_is_bounded_before_handler_and_audit_chain_verifies():
    kernel = make_kernel()
    kernel.max_input_bytes = 128
    with pytest.raises(GaifiaError):
        kernel.validate_execution(task_id="t", operation_id="pure.read",
                                  input_payload={"large": "x" * 200})
    assert kernel.verify_audit_chain()
    assert kernel.audit_entries[-1].outcome == "blocked:input-limit"


def test_serialized_audit_chain_verifies_and_tampering_is_detected():
    kernel = make_kernel()
    kernel.validate_execution(task_id="t", operation_id="pure.read",
                              input_payload={"query": "status"})
    payload = [
        {
            "sequence": row.sequence, "task_id": row.task_id,
            "operation_id": row.operation_id, "effect": row.effect,
            "input_digest": row.input_digest, "outcome": row.outcome,
            "previous_digest": row.previous_digest, "digest": row.digest,
        }
        for row in kernel.audit_entries
    ]
    assert verify_audit_entries(payload)
    payload[0]["outcome"] = "forged"
    assert not verify_audit_entries(payload)
    payload[0]["sequence"] = True
    assert not verify_audit_entries(payload)


def test_unregistered_operation_is_denied_and_audited():
    kernel = make_kernel()
    with pytest.raises(GaifiaError):
        kernel.validate_execution(task_id="t", operation_id="evil.exec",
                                  input_payload={})
    assert kernel.audit_entries[-1].outcome == "blocked:unregistered"
    assert kernel.verify_audit_chain()
