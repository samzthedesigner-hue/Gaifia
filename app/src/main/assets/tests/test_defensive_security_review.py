import pytest

from gaifia.core import GaifiaError
from gaifia.defensive_security_review import review_source_artifact


def test_python_security_review_finds_secret_shell_eval_and_unsafe_deserialization_without_execution():
    source = '''
API_KEY = "super-secret-value-123"
import subprocess
import pickle
def run(user_input):
    eval(user_input)
    subprocess.run("echo unsafe", shell=True)
    return pickle.loads(user_input)
'''
    report = review_source_artifact("src/example.py", source, language="python")
    rules = {finding.rule_id for finding in report.findings}
    assert report.status == "findings_present"
    assert "HARDCODED_SECRET" in rules
    assert "PYTHON_DYNAMIC_EVAL" in rules
    assert "PYTHON_SHELL_TRUE" in rules
    assert "PYTHON_PICKLE_LOADS" in rules
    assert len(report.source_sha256) == 64
    assert len(report.digest) == 64


def test_http_is_flagged_but_https_is_not():
    report = review_source_artifact(
        "src/network.py",
        'a = "http://example.com/api"\nb = "https://example.com/api"\n',
        language="python",
    )
    insecure = [finding for finding in report.findings if finding.rule_id == "INSECURE_HTTP"]
    assert len(insecure) == 1
    assert insecure[0].line == 1


def test_android_cleartext_rule_is_scoped_to_manifest():
    manifest = review_source_artifact(
        "app/src/main/AndroidManifest.xml",
        '<application android:usesCleartextTraffic="true" />',
        language="xml",
    )
    source = review_source_artifact(
        "src/config.py",
        'usesCleartextTraffic = "true"',
        language="python",
    )
    assert any(row.rule_id == "ANDROID_CLEAR_TEXT" for row in manifest.findings)
    assert not any(row.rule_id == "ANDROID_CLEAR_TEXT" for row in source.findings)


def test_security_review_is_bounded_and_rejects_invalid_limits():
    with pytest.raises(GaifiaError, match="byte budget"):
        review_source_artifact("large.py", "x" * 200, language="python", max_bytes=100)
    with pytest.raises(GaifiaError, match="finding budget"):
        review_source_artifact("small.py", "pass", language="python", max_findings=0)
