# Gaifia Android release procedure

The release workflow is manual-only. All repository workflows are configured for
`workflow_dispatch`; pushes and commits do not start builds, training, probes,
or releases.

When the project is ready:
1. Open GitHub Actions and choose **Gaifia Android release APK**.
2. Select **Run workflow** on the final reviewed branch and commit.
3. Enter a new or existing release tag and choose prerelease status.
4. The workflow runs the full Python regression suite and Android lifecycle tests,
   builds the arm64 installable APK, verifies its package and native ABI, then
   publishes the APK and SHA-256 checksum to the GitHub Release.

The current APK is debug-signed because no persistent release keystore has been
configured. It can be installed for testing, but a later build from a different
GitHub runner may have a different debug key and require uninstalling the previous
build. Seamless production updates require a private persistent signing keystore
stored only in protected GitHub Actions secrets. Never commit signing material.
