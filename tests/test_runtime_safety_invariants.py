import ast
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
RUNTIME_ROOTS = (
    ROOT / "gaifia",
    ROOT / "app" / "src" / "main" / "python",
)
BANNED_CALL_NAMES = {
    "eval", "exec", "compile", "__import__",
    "hf_hub_download", "snapshot_download", "load_file",
}
BANNED_CALL_PATHS = {
    "pickle.loads", "torch.load", "joblib.load",
    "AutoModel.from_pretrained", "AutoTokenizer.from_pretrained",
    "AutoConfig.from_pretrained", "pipeline",
}


def dotted_name(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        prefix = dotted_name(node.value)
        return f"{prefix}.{node.attr}" if prefix else node.attr
    return ""


def test_runtime_has_no_dynamic_code_execution_or_pretrained_weight_loader():
    scanned = set()
    for root in RUNTIME_ROOTS:
        for path in root.rglob("*.py"):
            if "tests" in path.parts:
                continue
            scanned.add(path)
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue
                name = dotted_name(node.func)
                assert name.rsplit(".", 1)[-1] not in BANNED_CALL_NAMES, (
                    f"forbidden dynamic/pretrained call {name} in {path}"
                )
                assert name not in BANNED_CALL_PATHS, (
                    f"forbidden pretrained loader {name} in {path}"
                )
    assert scanned, "runtime source scan found no Python files"


def test_runtime_does_not_import_transformer_or_tensor_weight_stacks():
    banned = {"torch", "transformers", "tensorflow", "jax", "pytorch_lightning"}
    for root in RUNTIME_ROOTS:
        for path in root.rglob("*.py"):
            if "tests" in path.parts:
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    imported = {alias.name.split(".", 1)[0] for alias in node.names}
                    assert not (imported & banned), f"neural stack import in {path}: {imported & banned}"
                elif isinstance(node, ast.ImportFrom):
                    root_name = (node.module or "").split(".", 1)[0]
                    assert root_name not in banned, f"neural stack import in {path}: {root_name}"
