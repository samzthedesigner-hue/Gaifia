"""Native, resource-bounded correctness acquisition for Python procedures.

Reference programs are interpreted by a deliberately small AST evaluator. No
provider source is passed to exec/eval, imported, or executed by the host runtime.
Only a program that passes every declared test can enter persistent cognition.
"""
from __future__ import annotations

import ast
import hashlib
import json
import math
from dataclasses import dataclass
from typing import Any, Callable, Mapping

from .core import CognitiveRecord, GaifiaError, Provenance, RecordStatus, stable_digest
from .g56_data_governance import SplitManifest
from .persistent_store import PersistentCognitiveStore


MAX_SOURCE_BYTES = 256 * 1024
MAX_AST_NODES = 20_000
MAX_AST_DEPTH = 128
MAX_STEPS = 50_000
MAX_LOOP_ITERATIONS = 10_000
MAX_COLLECTION_ITEMS = 10_000
MAX_INTEGER_BITS = 4_096


@dataclass(frozen=True, slots=True)
class ProgrammingTestCase:
    args: tuple[Any, ...]
    expected: Any
    kwargs: Mapping[str, Any] | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.args, tuple):
            raise GaifiaError("programming test args must be a tuple")
        if self.kwargs is not None and not isinstance(self.kwargs, Mapping):
            raise GaifiaError("programming test kwargs must be a mapping")
        _validate_json_value(self.args)
        _validate_json_value(self.expected)
        _validate_json_value(dict(self.kwargs or {}))


@dataclass(frozen=True, slots=True)
class ProgrammingTask:
    task_id: str
    prompt: str
    language: str
    reference_solution: str
    tests: tuple[ProgrammingTestCase, ...]
    source_id: str
    revision: str
    source_locator: str

    def __post_init__(self) -> None:
        for name in ("task_id", "prompt", "language", "reference_solution",
                     "source_id", "revision", "source_locator"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise GaifiaError(name + " must be non-empty text")
        if self.language.casefold() != "python":
            raise GaifiaError("the native correctness learner currently supports Python only")
        if not isinstance(self.tests, tuple) or not self.tests:
            raise GaifiaError("programming task requires at least one typed test case")
        if any(not isinstance(test, ProgrammingTestCase) for test in self.tests):
            raise GaifiaError("programming task tests must be typed ProgrammingTestCase values")
        if len(self.reference_solution.encode("utf-8")) > MAX_SOURCE_BYTES:
            raise GaifiaError("programming reference solution exceeds its source-byte budget")


@dataclass(frozen=True, slots=True)
class ProgrammingTaskPartitions:
    training: tuple[ProgrammingTask, ...]
    validation: tuple[ProgrammingTask, ...]
    sealed_test: tuple[ProgrammingTask, ...]
    split_digest: str

    def __post_init__(self) -> None:
        all_tasks = self.training + self.validation + self.sealed_test
        if len({task.task_id for task in all_tasks}) != len(all_tasks):
            raise GaifiaError("programming task IDs must be unique across frozen partitions")
        if not isinstance(self.split_digest, str) or len(self.split_digest) != 64:
            raise GaifiaError("programming task partitions require a G56 split digest")


@dataclass(frozen=True, slots=True)
class ProgrammingTestResult:
    index: int
    passed: bool
    actual: Any = None
    reason: str = ""


@dataclass(frozen=True, slots=True)
class ProgrammingEvaluation:
    task_id: str
    source_sha256: str
    tests_run: int
    tests_passed: int
    passed: bool
    results: tuple[ProgrammingTestResult, ...]
    report_digest: str


@dataclass(frozen=True, slots=True)
class ProgrammingLearningResult:
    task_id: str
    status: str
    evaluation: ProgrammingEvaluation
    record_id: str | None
    record_version: int | None


class _ReturnSignal(Exception):
    def __init__(self, value: Any):
        self.value = value


class _BreakSignal(Exception):
    pass


class _ContinueSignal(Exception):
    pass


def _validate_json_value(value: Any, *, depth: int = 0) -> None:
    if depth > 64:
        raise GaifiaError("programming test value exceeds nesting limit")
    if value is None or isinstance(value, (str, bool, int)):
        if isinstance(value, int) and value.bit_length() > MAX_INTEGER_BITS:
            raise GaifiaError("programming integer exceeds bit-length budget")
        if isinstance(value, str) and len(value) > 100_000:
            raise GaifiaError("programming string exceeds size budget")
        return
    if isinstance(value, float):
        if not math.isfinite(value):
            raise GaifiaError("programming test values must be finite")
        return
    if isinstance(value, (tuple, list)):
        if len(value) > MAX_COLLECTION_ITEMS:
            raise GaifiaError("programming collection exceeds item budget")
        for item in value:
            _validate_json_value(item, depth=depth + 1)
        return
    if isinstance(value, dict):
        if len(value) > MAX_COLLECTION_ITEMS or any(not isinstance(key, str) for key in value):
            raise GaifiaError("programming mappings require bounded string keys")
        for item in value.values():
            _validate_json_value(item, depth=depth + 1)
        return
    raise GaifiaError("programming test values must be JSON-compatible")


class RestrictedPythonEvaluator:
    """Interpret a safe subset of Python with explicit step and loop budgets."""

    def __init__(self, *, max_steps: int = MAX_STEPS,
                 max_loop_iterations: int = MAX_LOOP_ITERATIONS,
                 max_collection_items: int = MAX_COLLECTION_ITEMS,
                 step_callback: Callable[[int], None] | None = None):
        if min(max_steps, max_loop_iterations, max_collection_items) < 1:
            raise GaifiaError("programming interpreter budgets must be positive")
        self.max_steps = max_steps
        self.max_loop_iterations = max_loop_iterations
        self.max_collection_items = max_collection_items
        if step_callback is not None and not callable(step_callback):
            raise GaifiaError("programming step callback must be callable")
        self.step_callback = step_callback
        self.steps = 0
        self.function: ast.FunctionDef | None = None

    def _step(self) -> None:
        self.steps += 1
        if self.steps > self.max_steps:
            raise GaifiaError("programming interpreter step budget exhausted")
        if self.step_callback is not None:
            self.step_callback(1)

    @staticmethod
    def _target_name(node: ast.AST) -> str:
        if not isinstance(node, ast.Name):
            raise GaifiaError("only local variable assignment is supported")
        return node.id

    def _check_value(self, value: Any) -> Any:
        _validate_json_value(value)
        if isinstance(value, (list, tuple, dict)) and len(value) > self.max_collection_items:
            raise GaifiaError("programming interpreter collection budget exhausted")
        return value

    def _binary(self, op: ast.operator, left: Any, right: Any) -> Any:
        operations = {
            ast.Add: lambda a, b: a + b,
            ast.Sub: lambda a, b: a - b,
            ast.Mult: lambda a, b: a * b,
            ast.Div: lambda a, b: a / b,
            ast.FloorDiv: lambda a, b: a // b,
            ast.Mod: lambda a, b: a % b,
            ast.Pow: lambda a, b: a ** b,
        }
        function = operations.get(type(op))
        if function is None:
            raise GaifiaError("programming binary operator is not allowed")
        if isinstance(op, ast.Pow):
            if not isinstance(right, (int, float)) or abs(right) > 32:
                raise GaifiaError("programming exponent exceeds the safe limit")
        if isinstance(op, ast.Mult):
            repeated, count = None, None
            if isinstance(left, (str, list, tuple)) and isinstance(right, int):
                repeated, count = left, abs(right)
            elif isinstance(right, (str, list, tuple)) and isinstance(left, int):
                repeated, count = right, abs(left)
            if repeated is not None:
                size_limit = 100_000 if isinstance(repeated, str) else self.max_collection_items
                if len(repeated) * count > size_limit:
                    raise GaifiaError("programming repetition exceeds allocation budget")
        try:
            return self._check_value(function(left, right))
        except (ArithmeticError, TypeError, ValueError, OverflowError) as exc:
            raise GaifiaError("programming binary operation failed safely") from exc

    def _call(self, node: ast.Call, env: dict[str, Any]) -> Any:
        if node.keywords:
            raise GaifiaError("keyword arguments to built-ins are not supported")
        args = [self._eval(item, env) for item in node.args]
        if isinstance(node.func, ast.Name):
            functions = {
                "abs": abs, "all": all, "any": any, "enumerate": enumerate,
                "len": len, "max": max, "min": min, "range": range,
                "round": round, "sorted": sorted, "sum": sum, "zip": zip,
            }
            function = functions.get(node.func.id)
            if function is None:
                raise GaifiaError("programming call to an unknown function is blocked")
            try:
                result = function(*args)
            except (TypeError, ValueError, OverflowError) as exc:
                raise GaifiaError("programming built-in call failed safely") from exc
            if isinstance(result, range):
                if len(result) > self.max_loop_iterations:
                    raise GaifiaError("programming range exceeds loop budget")
                result = tuple(result)
            elif isinstance(result, enumerate):
                result = tuple(result)
            elif type(result).__name__ == "zip":
                result = tuple(result)
            if isinstance(result, (list, tuple, dict)):
                self._check_value(result)
            return result
        if isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name):
            target = env.get(node.func.value.id)
            method = node.func.attr
            if isinstance(target, list) and method in {"append", "extend", "sort"}:
                if method == "append":
                    if len(args) != 1:
                        raise GaifiaError("list.append requires one argument")
                    target.append(self._check_value(args[0]))
                elif method == "extend":
                    if len(args) != 1 or not isinstance(args[0], (list, tuple, range)):
                        raise GaifiaError("list.extend requires a bounded iterable")
                    target.extend(args[0])
                else:
                    if args:
                        raise GaifiaError("list.sort does not accept arguments")
                    target.sort()
                self._check_value(target)
                return None
            if isinstance(target, dict) and method == "get":
                if not 1 <= len(args) <= 2:
                    raise GaifiaError("dict.get requires one or two arguments")
                return target.get(*args)
        raise GaifiaError("programming attribute or function call is blocked")

    def _eval(self, node: ast.AST, env: dict[str, Any]) -> Any:
        self._step()
        if isinstance(node, ast.Constant):
            return self._check_value(node.value)
        if isinstance(node, ast.Name):
            if node.id in env:
                return env[node.id]
            raise GaifiaError("programming variable is not defined: " + node.id)
        if isinstance(node, ast.List):
            return self._check_value([self._eval(item, env) for item in node.elts])
        if isinstance(node, ast.Tuple):
            return self._check_value(tuple(self._eval(item, env) for item in node.elts))
        if isinstance(node, ast.Dict):
            return self._check_value({
                self._eval(key, env): self._eval(value, env)
                for key, value in zip(node.keys, node.values)
            })
        if isinstance(node, ast.BinOp):
            return self._binary(node.op, self._eval(node.left, env), self._eval(node.right, env))
        if isinstance(node, ast.UnaryOp):
            value = self._eval(node.operand, env)
            if isinstance(node.op, ast.USub):
                return self._check_value(-value)
            if isinstance(node.op, ast.UAdd):
                return self._check_value(+value)
            if isinstance(node.op, ast.Not):
                return not value
            raise GaifiaError("programming unary operator is not allowed")
        if isinstance(node, ast.BoolOp):
            if isinstance(node.op, ast.And):
                result = True
                for item in node.values:
                    result = self._eval(item, env)
                    if not result:
                        return result
                return result
            if isinstance(node.op, ast.Or):
                result = False
                for item in node.values:
                    result = self._eval(item, env)
                    if result:
                        return result
                return result
            raise GaifiaError("programming boolean operator is not allowed")
        if isinstance(node, ast.Compare):
            left = self._eval(node.left, env)
            for op, comparator in zip(node.ops, node.comparators):
                right = self._eval(comparator, env)
                checks = {
                    ast.Eq: lambda: left == right,
                    ast.NotEq: lambda: left != right,
                    ast.Lt: lambda: left < right,
                    ast.LtE: lambda: left <= right,
                    ast.Gt: lambda: left > right,
                    ast.GtE: lambda: left >= right,
                    ast.In: lambda: left in right,
                    ast.NotIn: lambda: left not in right,
                }
                check = checks.get(type(op))
                if check is None:
                    raise GaifiaError("programming comparison operator is not allowed")
                try:
                    if not check():
                        return False
                except TypeError as exc:
                    raise GaifiaError("programming comparison failed safely") from exc
                left = right
            return True
        if isinstance(node, ast.IfExp):
            return self._eval(node.body if self._eval(node.test, env) else node.orelse, env)
        if isinstance(node, ast.Subscript):
            target = self._eval(node.value, env)
            index = self._eval(node.slice, env)
            if not isinstance(target, (list, tuple, dict, str)):
                raise GaifiaError("programming subscript target is not allowed")
            try:
                return self._check_value(target[index])
            except (IndexError, KeyError, TypeError) as exc:
                raise GaifiaError("programming subscript failed safely") from exc
        if isinstance(node, ast.Slice):
            return slice(
                self._eval(node.lower, env) if node.lower else None,
                self._eval(node.upper, env) if node.upper else None,
                self._eval(node.step, env) if node.step else None,
            )
        if isinstance(node, ast.Call):
            return self._check_value(self._call(node, env))
        raise GaifiaError("programming expression is outside the restricted language: " +
                          type(node).__name__)

    def _assign(self, target: ast.AST, value: Any, env: dict[str, Any]) -> None:
        if isinstance(target, ast.Name):
            env[target.id] = self._check_value(value)
            return
        if isinstance(target, (ast.Tuple, ast.List)):
            if not isinstance(value, (tuple, list)) or len(value) != len(target.elts):
                raise GaifiaError("programming destructuring assignment shape mismatch")
            for child, item in zip(target.elts, value):
                self._assign(child, item, env)
            return
        raise GaifiaError("programming assignment target is not allowed")

    def _exec_block(self, statements: list[ast.stmt], env: dict[str, Any]) -> None:
        for statement in statements:
            self._step()
            if isinstance(statement, ast.Return):
                raise _ReturnSignal(self._eval(statement.value, env) if statement.value else None)
            if isinstance(statement, ast.Assign):
                value = self._eval(statement.value, env)
                for target in statement.targets:
                    self._assign(target, value, env)
            elif isinstance(statement, ast.AnnAssign):
                if statement.value is not None:
                    self._assign(statement.target, self._eval(statement.value, env), env)
            elif isinstance(statement, ast.AugAssign):
                name = self._target_name(statement.target)
                if name not in env:
                    raise GaifiaError("programming augmented assignment target is undefined")
                env[name] = self._binary(statement.op, env[name], self._eval(statement.value, env))
            elif isinstance(statement, ast.If):
                branch = statement.body if self._eval(statement.test, env) else statement.orelse
                self._exec_block(branch, env)
            elif isinstance(statement, ast.For):
                iterable = self._eval(statement.iter, env)
                if not isinstance(iterable, (list, tuple, range, str)):
                    raise GaifiaError("programming for-loop iterable is not allowed")
                if len(iterable) > self.max_loop_iterations:
                    raise GaifiaError("programming loop iteration budget exhausted")
                for item in iterable:
                    self._assign(statement.target, item, env)
                    try:
                        self._exec_block(statement.body, env)
                    except _ContinueSignal:
                        continue
                    except _BreakSignal:
                        break
                else:
                    self._exec_block(statement.orelse, env)
            elif isinstance(statement, ast.While):
                iterations = 0
                while self._eval(statement.test, env):
                    iterations += 1
                    if iterations > self.max_loop_iterations:
                        raise GaifiaError("programming while-loop budget exhausted")
                    try:
                        self._exec_block(statement.body, env)
                    except _ContinueSignal:
                        continue
                    except _BreakSignal:
                        break
                else:
                    self._exec_block(statement.orelse, env)
            elif isinstance(statement, ast.Break):
                raise _BreakSignal()
            elif isinstance(statement, ast.Continue):
                raise _ContinueSignal()
            elif isinstance(statement, ast.Pass):
                continue
            elif isinstance(statement, ast.Expr):
                self._eval(statement.value, env)
            elif isinstance(statement, ast.Assert):
                if not self._eval(statement.test, env):
                    raise GaifiaError("programming reference assertion failed")
            else:
                raise GaifiaError("programming statement is outside the restricted language: " +
                                  type(statement).__name__)

    def _parse(self, source: str) -> ast.FunctionDef:
        if not isinstance(source, str) or not source.strip():
            raise GaifiaError("programming source must be non-empty text")
        raw = source.encode("utf-8")
        if len(raw) > MAX_SOURCE_BYTES:
            raise GaifiaError("programming source exceeds byte budget")
        try:
            tree = ast.parse(source, mode="exec", type_comments=True)
        except (SyntaxError, ValueError, MemoryError) as exc:
            raise GaifiaError("programming source is not valid Python syntax") from exc
        count = 0
        stack = [(tree, 0)]
        while stack:
            node, depth = stack.pop()
            count += 1
            if count > MAX_AST_NODES or depth > MAX_AST_DEPTH:
                raise GaifiaError("programming AST budget exhausted")
            stack.extend((child, depth + 1) for child in ast.iter_child_nodes(node))
        functions = [item for item in tree.body if isinstance(item, ast.FunctionDef)]
        if len(functions) != 1 or len(tree.body) != 1:
            raise GaifiaError("programming source must contain exactly one top-level function")
        function = functions[0]
        if (function.decorator_list or function.returns is not None
                or function.args.posonlyargs or function.args.vararg is not None
                or function.args.kwarg is not None
                or function.args.kwonlyargs or function.args.defaults
                or function.args.kw_defaults):
            raise GaifiaError("programming function decorators, annotations, variadics and defaults are blocked")
        if any(not isinstance(arg, ast.arg) for arg in function.args.args):
            raise GaifiaError("programming function signature is invalid")
        return function

    def execute(self, source: str, args: tuple[Any, ...], kwargs: Mapping[str, Any] | None = None) -> Any:
        function = self._parse(source)
        if (not isinstance(args, tuple)
                or (kwargs is not None and not isinstance(kwargs, Mapping))):
            raise GaifiaError("programming invocation requires typed positional and keyword arguments")
        if len(args) != len(function.args.args):
            raise GaifiaError("programming invocation argument count does not match function signature")
        _validate_json_value(args)
        _validate_json_value(dict(kwargs or {}))
        names = [arg.arg for arg in function.args.args]
        if len(set(names)) != len(names) or set(kwargs or {}) - set(names):
            raise GaifiaError("programming invocation contains invalid or duplicate argument names")
        if kwargs and any(name in kwargs for name in names[:len(args)]):
            raise GaifiaError("programming invocation supplies an argument twice")
        env = dict(zip(names, args))
        env.update(dict(kwargs or {}))
        self.steps = 0
        try:
            self._exec_block(function.body, env)
        except _ReturnSignal as signal:
            return self._check_value(signal.value)
        raise GaifiaError("programming function completed without returning a value")


def build_programming_task_partitions(
    split_manifest: SplitManifest,
    normalized_rows,
) -> ProgrammingTaskPartitions:
    """Convert governed G33 JSONL rows into group-disjoint programming tasks."""
    if not isinstance(split_manifest, SplitManifest) or not split_manifest.verify():
        raise GaifiaError("programming curriculum requires a verified G56 split manifest")
    parsed = []
    assigned = set(
        split_manifest.training_ids + split_manifest.validation_ids + split_manifest.test_ids
    )
    id_to_group = dict(split_manifest.experience_groups)
    group_to_split = dict(split_manifest.group_assignments)
    for line in normalized_rows:
        try:
            outer = json.loads(line.decode("utf-8"))
            payload = json.loads(outer["content"])
        except (UnicodeDecodeError, ValueError, KeyError, TypeError) as exc:
            raise GaifiaError("programming provider row is not valid normalized JSONL") from exc
        if not isinstance(outer, dict) or not isinstance(payload, dict):
            raise GaifiaError("programming provider row must contain JSON objects")
        if payload.get("task_type") != "programming_task":
            raise GaifiaError("provider row is not a programming_task example")
        experience_id = outer.get("experience_id")
        group_id = outer.get("group_id")
        source_locator = outer.get("source_locator")
        if any(not isinstance(value, str) or not value.strip()
               for value in (experience_id, group_id, source_locator)):
            raise GaifiaError("programming task provenance identifiers are required")
        task_id = payload.get("task_id", experience_id)
        prompt = payload.get("prompt")
        language = payload.get("language")
        solution = payload.get("reference_solution")
        test_rows = payload.get("tests")
        if (not isinstance(task_id, str) or not task_id.strip()
                or not isinstance(prompt, str) or not prompt.strip()
                or not isinstance(language, str) or not language.strip()
                or not isinstance(solution, str) or not solution.strip()
                or not isinstance(test_rows, list) or not test_rows):
            raise GaifiaError("programming task is missing prompt, solution or test cases")
        tests = []
        for item in test_rows:
            if (not isinstance(item, dict) or not isinstance(item.get("args"), list)
                    or "expected" not in item
                    or not isinstance(item.get("kwargs", {}), dict)):
                raise GaifiaError("programming test cases require args, expected and optional kwargs")
            tests.append(ProgrammingTestCase(
                tuple(item["args"]), item["expected"], item.get("kwargs", {}),
            ))
        task = ProgrammingTask(
            task_id, prompt, language, solution, tuple(tests),
            split_manifest.dataset_pin.dataset_id, split_manifest.dataset_pin.version,
            source_locator,
        )
        parsed.append((experience_id, group_id, task))
    if len({row[0] for row in parsed}) != len(parsed):
        raise GaifiaError("programming provider stream contains duplicate experience IDs")
    if {row[0] for row in parsed} != assigned:
        raise GaifiaError("programming provider rows must exactly cover the frozen G56 split")
    training_ids = set(split_manifest.training_ids)
    validation_ids = set(split_manifest.validation_ids)
    test_ids = set(split_manifest.test_ids)
    partitions = {"train": [], "validation": [], "test": []}
    for experience_id, group_id, task in parsed:
        if id_to_group.get(experience_id) != group_id:
            raise GaifiaError("programming example group differs from frozen G56 manifest")
        split = group_to_split.get(group_id)
        expected_split = (
            "train" if experience_id in training_ids else
            "validation" if experience_id in validation_ids else "test"
        )
        if split != expected_split:
            raise GaifiaError("programming example split differs from frozen G56 manifest")
        partitions[expected_split].append(task)
    return ProgrammingTaskPartitions(
        tuple(sorted(partitions["train"], key=lambda item: item.task_id)),
        tuple(sorted(partitions["validation"], key=lambda item: item.task_id)),
        tuple(sorted(partitions["test"], key=lambda item: item.task_id)),
        split_manifest.digest,
    )


def evaluate_programming_task(
    task: ProgrammingTask,
    *,
    evaluator: RestrictedPythonEvaluator | None = None,
) -> ProgrammingEvaluation:
    if not isinstance(task, ProgrammingTask):
        raise GaifiaError("programming evaluation requires a typed task")
    engine = evaluator or RestrictedPythonEvaluator()
    source_digest = hashlib.sha256(task.reference_solution.encode("utf-8")).hexdigest()
    results = []
    for index, case in enumerate(task.tests):
        try:
            actual = engine.execute(task.reference_solution, case.args, case.kwargs)
            passed = actual == case.expected
            results.append(ProgrammingTestResult(
                index, passed, actual,
                "" if passed else "reference output differs from expected test output",
            ))
        except (GaifiaError, ArithmeticError, TypeError, ValueError, OverflowError) as exc:
            results.append(ProgrammingTestResult(index, False, None, str(exc)))
    passed_count = sum(row.passed for row in results)
    payload = {
        "task_id": task.task_id, "source_sha256": source_digest,
        "tests_run": len(results), "tests_passed": passed_count,
        "results": [
            {"index": row.index, "passed": row.passed,
             "actual": row.actual, "reason": row.reason}
            for row in results
        ],
    }
    return ProgrammingEvaluation(
        task.task_id, source_digest, len(results), passed_count,
        passed_count == len(results), tuple(results), stable_digest(payload),
    )


def learn_programming_task(
    store: PersistentCognitiveStore,
    task: ProgrammingTask,
    *,
    evaluator: RestrictedPythonEvaluator | None = None,
) -> ProgrammingLearningResult:
    """Acquire a verified program as a native procedure only after all tests pass."""
    if not isinstance(store, PersistentCognitiveStore):
        raise GaifiaError("programming learner requires the authoritative cognitive store")
    evaluation = evaluate_programming_task(task, evaluator=evaluator)
    if not evaluation.passed:
        return ProgrammingLearningResult(task.task_id, "rejected", evaluation, None, None)

    claim_key = "programming-procedure:" + task.task_id
    prior = tuple(
        row for row in store.records()
        if row.payload.get("claim_key") == claim_key
    )
    active = tuple(row for row in prior if row.status is RecordStatus.ACTIVE)
    expected_source = evaluation.source_sha256
    if active:
        latest = max(active, key=lambda row: (row.version, row.record_id))
        learned = latest.payload.get("cognitive_value", {}).get("data", {})
        if learned.get("source_sha256") == expected_source:
            return ProgrammingLearningResult(
                task.task_id, "already_learned", evaluation,
                latest.record_id, latest.version,
            )
        raise GaifiaError("active programming procedure requires explicit revision before replacement")
    # Store status transitions increment the record's technical version; the
    # procedure revision count is the number of prior acquired records.
    version = len(prior) + 1
    record_id = f"programming-procedure:{task.task_id}:v{version}"
    payload = {
        "claim_key": claim_key,
        "polarity": True,
        "task_families": ["compute", "create", "transform"],
        "cognitive_value": {
            "kind": "programming_procedure",
            "data": {
                "language": "python",
                "source": task.reference_solution,
                "source_sha256": evaluation.source_sha256,
                "test_report_digest": evaluation.report_digest,
                "verified_tests": evaluation.tests_passed,
                "function_name": RestrictedPythonEvaluator()._parse(task.reference_solution).name,
            },
        },
        "learning_mode": "verified_executable_procedure_acquisition",
        "evaluation": {
            "tests_run": evaluation.tests_run,
            "tests_passed": evaluation.tests_passed,
            "report_digest": evaluation.report_digest,
        },
    }
    superseded = max(prior, key=lambda row: (row.version, row.record_id), default=None)
    if superseded is not None:
        payload["supersedes_record_id"] = superseded.record_id
    store.add(CognitiveRecord(
        record_id, "programming_procedure", payload,
        Provenance(task.source_id, "provider_programming_solution",
                   revision=task.revision, locator=task.source_locator),
        version=version,
    ))
    return ProgrammingLearningResult(task.task_id, "learned", evaluation, record_id, version)


__all__ = [
    "MAX_AST_DEPTH", "MAX_AST_NODES", "MAX_COLLECTION_ITEMS", "MAX_INTEGER_BITS",
    "MAX_LOOP_ITERATIONS", "MAX_SOURCE_BYTES", "MAX_STEPS", "ProgrammingEvaluation",
    "ProgrammingLearningResult", "ProgrammingTask", "ProgrammingTaskPartitions",
    "ProgrammingTestCase",
    "ProgrammingTestResult", "RestrictedPythonEvaluator", "evaluate_programming_task",
    "build_programming_task_partitions", "learn_programming_task",
]
