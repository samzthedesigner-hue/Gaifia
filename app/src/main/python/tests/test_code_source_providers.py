import unittest

from gaifia.core import GaifiaError
from gaifia.code_source_providers import CodeSourcePin, _safe_path


class CodeSourceProviderTests(unittest.TestCase):
    def test_github_pin_requires_full_commit_and_reviewed_license(self):
        pin = CodeSourcePin("github", "owner/repo", "a" * 40, "MIT",
                            "https://github.com/owner/repo")
        self.assertEqual(pin.revision, "a" * 40)
        with self.assertRaises(GaifiaError):
            CodeSourcePin("github", "owner/repo", "main", "MIT", "https://github.com/owner/repo")

    def test_gitlab_pin_requires_project_and_license(self):
        pin = CodeSourcePin("gitlab", "group/project", "b" * 40, "Apache-2.0",
                            "https://gitlab.com/group/project")
        self.assertEqual(pin.provider, "gitlab")
        with self.assertRaises(GaifiaError):
            CodeSourcePin("gitlab", "", "b" * 40, "", "")

    def test_software_heritage_requires_content_swhid_for_raw_content(self):
        pin = CodeSourcePin("software_heritage", "origin", "swh:1:cnt:" + "c" * 40,
                            "BSD-3-Clause", "https://archive.softwareheritage.org")
        self.assertTrue(pin.revision.startswith("swh:1:cnt:"))
        with self.assertRaises(GaifiaError):
            CodeSourcePin("software_heritage", "origin", "latest", "MIT", "")

    def test_safe_source_paths_reject_traversal_secrets_and_vendor(self):
        self.assertEqual(_safe_path("src/main.py"), "src/main.py")
        for path in ("../secret.py", ".env", "vendor/lib.py", "node_modules/a.js",
                     "credentials.json", "binary.exe"):
            with self.subTest(path=path):
                with self.assertRaises(GaifiaError):
                    _safe_path(path)

    def test_code_source_never_executes_files(self):
        import gaifia.code_source_providers as module
        self.assertFalse(hasattr(module, "exec_code"))
        self.assertFalse(hasattr(module, "run_repository"))


if __name__ == "__main__":
    unittest.main()


def test_code_file_to_curriculum_row_preserves_pin_and_digest():
    import hashlib
    from gaifia.code_source_providers import CodeSourceFile, code_file_to_curriculum_row
    pin = CodeSourcePin("github", "owner/repo", "d" * 40, "MIT",
                        "https://github.com/owner/repo")
    source = "def main(): pass\\n"
    file = CodeSourceFile(pin, "main.py", source,
                          hashlib.sha256(source.encode()).hexdigest(),
                          len(source.encode()))
    row = code_file_to_curriculum_row(file, language="python")
    assert row["provider"] == "github"
    assert row["revision"] == "d" * 40
    assert row["sha256"] == file.sha256


def test_codeberg_pin_uses_public_metadata_and_explicit_license_review():
    from unittest.mock import patch
    from gaifia.code_source_providers import pin_codeberg_repository
    with patch("gaifia.code_source_providers._json",
               return_value={"default_branch": "main", "html_url": "https://codeberg.org/owner/repo"}), \
         patch("gaifia.code_source_providers._json_list", return_value=[{"sha": "e" * 40}]):
        pin = pin_codeberg_repository(
            "owner/repo", reviewed_license_id="MIT", approved_licenses={"MIT"},
        )
    assert pin.provider == "codeberg"
    assert pin.revision == "e" * 40


def test_github_large_repository_fallback_walks_directories_when_tree_truncated():
    from unittest.mock import patch
    from gaifia.code_source_providers import list_github_source_files
    pin = CodeSourcePin("github", "owner/repo", "f" * 40, "MIT",
                        "https://github.com/owner/repo")
    with patch("gaifia.code_source_providers._json", return_value={"truncated": True, "tree": []}), \
         patch("gaifia.code_source_providers._json_list", side_effect=[
             [{"type": "dir", "path": "src"}, {"type": "file", "path": "README.md"}],
             [{"type": "file", "path": "src/main.py"}],
         ]):
        paths = list_github_source_files(pin)
    assert paths == ("README.md", "src/main.py")


def test_gitlab_repository_listing_uses_bounded_pagination():
    from unittest.mock import patch
    from gaifia.code_source_providers import list_gitlab_source_files
    pin = CodeSourcePin("gitlab", "group/project", "a" * 40, "MIT",
                        "https://gitlab.com/group/project")
    with patch("gaifia.code_source_providers._json_list", side_effect=[
        [{"type": "blob", "path": "src/a.py"},
         {"type": "blob", "path": "src/b.py"}],
        [{"type": "blob", "path": "src/c.py"}],
    ]):
        paths = list_gitlab_source_files(pin, project_id=123, per_page=2, max_pages=4)
    assert paths == ("src/a.py", "src/b.py", "src/c.py")


def test_software_heritage_origin_resolution_follows_snapshot_to_directory():
    from unittest.mock import patch
    from gaifia.code_source_providers import resolve_software_heritage_origin
    with patch("gaifia.code_source_providers._request", return_value=(
        b'[{"status":"full","snapshot":"' + b"a"*40 + b'"}]'
    )), patch("gaifia.code_source_providers._json", side_effect=[
        {"branches": {"HEAD": {"target_type": "revision", "target": "b" * 40}}},
        {"directory": "c" * 40},
    ]):
        result = resolve_software_heritage_origin("https://github.com/owner/repo")
    assert result["snapshot"] == "swh:1:snp:" + "a" * 40
    assert result["revision"] == "swh:1:rev:" + "b" * 40
    assert result["directory"] == "swh:1:dir:" + "c" * 40


def test_sourceforge_project_metadata_discovery_and_git_mounts():
    from unittest.mock import patch
    from gaifia.code_source_providers import discover_sourceforge_project
    with patch("gaifia.code_source_providers._json", side_effect=[
        {"private": False, "trove_licenses": ["MIT"]},
        {"clone_url_https_anon": "https://sourceforge.net/git/p/demo/code",
         "api_url": "https://sourceforge.net/rest/p/demo/code",
         "name": "git", "mount_point": "code", "commit_count": 3},
    ]):
        result = discover_sourceforge_project("demo")
    assert result["provider"] == "sourceforge"
    assert result["license_labels"] == ["MIT"]
    assert result["code_mounts"][0]["clone_url"].startswith("https://")
    assert result["source_files_supported"] is False


def test_fdroid_index_extracts_source_metadata_not_apks():
    from gaifia.code_source_providers import parse_fdroid_index_packages
    rows = parse_fdroid_index_packages({"packages": {
        "org.example.app": [{
            "source": "https://github.com/example/app",
            "license": "GPL-3.0-only", "versionCode": 12,
            "versionName": "1.2", "commit": "a" * 40,
        }],
        "invalid package": [{"source": "https://example.org/source"}],
        "org.example.nosource": [{"versionCode": 1}],
    }})
    assert len(rows) == 1
    assert rows[0]["provider"] == "fdroid"
    assert rows[0]["source_revision"] == "a" * 40
    assert rows[0]["review_required"] is True


def test_fdroid_index_rejects_unbounded_package_limit():
    from gaifia.core import GaifiaError
    from gaifia.code_source_providers import parse_fdroid_index_packages
    with __import__("pytest").raises(GaifiaError):
        parse_fdroid_index_packages({"packages": {}}, max_packages=0)


def test_fdroid_source_reference_resolves_supported_upstream_forge_without_claiming_pin():
    from gaifia.code_source_providers import resolve_fdroid_source_reference
    result = resolve_fdroid_source_reference({
        "provider": "fdroid", "package_id": "org.example.app",
        "source_url": "https://github.com/example/app",
        "license_id": "GPL-3.0-only", "source_revision": "a" * 40,
    })
    assert result["provider"] == "github"
    assert result["project"] == "example/app"
    assert result["revision_verified"] == "false"


def test_fdroid_source_reference_rejects_unsupported_hosts():
    from gaifia.core import GaifiaError
    from gaifia.code_source_providers import resolve_fdroid_source_reference
    with __import__("pytest").raises(GaifiaError):
        resolve_fdroid_source_reference({
            "provider": "fdroid", "source_url": "https://unknown.example/project",
        })
