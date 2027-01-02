"""Bounded, non-executing defensive security review for imported source artifacts.

This module performs local static checks only. It never runs source code,
contacts targets, exploits vulnerabilities, or modifies the reviewed artifact.
"""
from __future__ import annotations

import ast
from dataclasses import dataclass
import hashlib
import re
from typing import Any

from .core import GaifiaError, stable_digest


@dataclass(frozen=True, slots=True)
class SecurityFinding:
    rule_id: str
    severity: str
    cwe: str
    line: int
    evidence: str
    explanation: str
    remediation: str
    confidence: float


@dataclass(frozen=True, slots=True)
class SecurityReviewReport:
    path: str
    language: str
    source_sha256: str
    findings: tuple[SecurityFinding, ...]
    status: str
    digest: str


_RULES = (
    ("HARDCODED_SECRET", "critical", "CWE-798",
     re.compile(r"(?i)\b(?:api[_-]?key|access[_-]?token|password|client[_-]?secret)\b\s*[:=]\s*['\"][^'\"]{8,}['\"]"),
     "A credential-like literal appears in source code.",
     "Move credentials to a protected runtime secret store and rotate exposed values."),
    ("INSECURE_HTTP", "high", "CWE-319",
     re.compile(r"(?i)https?://(?!localhost|127\.0\.0\.1)[A-Za-z0-9.-]+"),
     "A non-local cleartext HTTP endpoint is referenced.",
     "Use HTTPS and validate the remote host and certificate."),
    ("DYNAMIC_EVAL", "high", "CWE-95",
     re.compile(r"\b(?:eval|exec)\s*\("),
     "Dynamic string evaluation can execute untrusted input.",
     "Replace dynamic evaluation with a typed parser or allow-listed operation."),
    ("UNSAFE_DESERIALIZATION", "high", "CWE-502",
     re.compile(r"(?i)\b(?:pickle\.loads?|yaml\.load)\s*\("),
     "A potentially unsafe deserialization entry point is used.",
     "Use a safe schema-based decoder and reject unknown object types."),
    ("SHELL_EXECUTION", "high", "CWE-78",
     re.compile(r"(?i)\b(?:os\.system|shell\s*=\s*True)\b"),
     "Shell-mediated process execution is present.",
     "Use a fixed executable with an argument array and strict allow-list."),
    ("UNSAFE_HTML", "medium", "CWE-79",
     re.compile(r"(?i)\.innerHTML\s*="),
     "HTML is assigned through an injection-sensitive sink.",
     "Use textContent or context-aware output encoding."),
    ("ANDROID_CLEAR_TEXT", "high", "CWE-319",
     re.compile(r"(?i)usesCleartextTraffic\s*=\s*['\"]true['\"]"),
     "Android manifest permits cleartext network traffic.",
     "Disable cleartext traffic and add narrow network security exceptions only if required."),
)


def _python_ast_findings(source: str) -> list[tuple[str, str, str, int, str, str, str, float]]:
    findings = []
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return findings
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            name = ""
            if isinstance(node.func, ast.Name):
                name = node.func.id
            elif isinstance(node.func, ast.Attribute):
                name = node.func.attr
            if name in {"eval", "exec"}:
                findings.append((
                    "PYTHON_DYNAMIC_EVAL", "high", "CWE-95", node.lineno,
                    name + "(...)", "Python dynamically evaluates source text.",
                    "Use a typed parser and an allow-listed operation registry.", 0.98,
                ))
            if name == "loads" and isinstance(node.func, ast.Attribute):
                owner = getattr(node.func.value, "id", "")
                if owner == "pickle":
                    findings.append((
                        "PYTHON_PICKLE_LOADS", "critical", "CWE-502", node.lineno,
                        "pickle.loads(...)", "Pickle may construct arbitrary objects during loading.",
                        "Use JSON or another safe schema-based format.", 0.99,
                    ))
            if name in {"run", "Popen", "call"}:
                shell_true = any(
                    keyword.arg == "shell" and isinstance(keyword.value, ast.Constant)
                    and keyword.value.value is True for keyword in node.keywords
                )
                if shell_true:
                    findings.append((
                        "PYTHON_SHELL_TRUE", "high", "CWE-78", node.lineno,
                        "subprocess(..., shell=True)", "A shell interprets the supplied command string.",
                        "Pass a fixed executable and argument list with shell=False.", 0.98,
                    ))
    return findings


def review_source_artifact(
    path: str, source: str, *, language: str,
    max_bytes: int = 2_000_000, max_findings: int = 500,
) -> SecurityReviewReport:
    if not isinstance(path, str) or not path.strip() or len(path) > 512:
        raise GaifiaError("security review requires a bounded source path")
    if not isinstance(source, str) or not source:
        raise GaifiaError("security review requires source text")
    if not isinstance(language, str) or not language.strip():
        raise GaifiaError("security review requires an explicit language")
    raw = source.encode("utf-8")
    if isinstance(max_bytes, bool) or not isinstance(max_bytes, int) or not 1 <= max_bytes <= 2_000_000 or len(raw) > max_bytes:
        raise GaifiaError("security review source exceeds the configured byte budget")
    if isinstance(max_findings, bool) or not 1 <= max_findings <= 500:
        raise GaifiaError("security finding budget must be in 1..500")
    findings: list[SecurityFinding] = []
    lines = source.splitlines()
    normalized_language = language.casefold()
    raw_findings = []
    if normalized_language in {"python", "py"}:
        raw_findings.extend(_python_ast_findings(source))
    for line_number, line in enumerate(lines, 1):
        for rule_id, severity, cwe, pattern, explanation, remediation in _RULES:
            if rule_id == "ANDROID_CLEAR_TEXT" and not path.casefold().endswith("androidmanifest.xml"):
                continue
            if rule_id == "UNSAFE_HTML" and normalized_language not in {"javascript", "typescript", "js", "ts"}:
                continue
            if pattern.search(line):
                raw_findings.append((
                    rule_id, severity, cwe, line_number, line.strip()[:180],
                    explanation, remediation, 0.9,
                ))
    seen = set()
    for rule_id, severity, cwe, line, evidence, explanation, remediation, confidence in raw_findings:
        key = (rule_id, line, evidence)
        if key in seen:
            continue
        seen.add(key)
        findings.append(SecurityFinding(
            rule_id, severity, cwe, int(line), evidence,
            explanation, remediation, float(confidence),
        ))
        if len(findings) >= max_findings:
            break
    findings.sort(key=lambda item: (
        {"critical": 0, "high": 1, "medium": 2, "low": 3}.get(item.severity, 4),
        item.line, item.rule_id,
    ))
    body = {
        "path": path, "language": normalized_language,
        "source_sha256": hashlib.sha256(raw).hexdigest(),
        "findings": [{
            "rule_id": item.rule_id, "severity": item.severity, "cwe": item.cwe,
            "line": item.line, "evidence": item.evidence,
            "explanation": item.explanation, "remediation": item.remediation,
            "confidence": item.confidence,
        } for item in findings],
    }
    return SecurityReviewReport(
        path, normalized_language, body["source_sha256"], tuple(findings),
        "findings_present" if findings else "no_known_static_findings",
        stable_digest(body),
    )


__all__ = ["SecurityFinding", "SecurityReviewReport", "review_source_artifact"]
