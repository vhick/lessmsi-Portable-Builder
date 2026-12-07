# lessmsi Auto-Latest + Shared Publisher r1

Add-on for https://github.com/vhick/lessmsi-Portable-Builder (existing v1.1 source-patched builder). Adds five files; does not replace the launcher, patches, original build script, or original manual workflow.

## Installation

1. Extract the kit, open the existing repository in GitHub Desktop, then Repository > Show in Explorer.
2. Copy `.github`, `builder`, `tests` and this README into the repository root. Merge folders; no existing file needs replacing unless you previously installed this kit. Include the hidden `.github` directory.
3. Commit `Add lessmsi Auto Latest ZIP and PAF with shared builders v1.1.1` and push origin.
4. Open https://github.com/vhick/lessmsi-Portable-Builder/actions, select **Build lessmsi Portable ZIP and PAF (Auto Latest)**, and Run workflow on your reviewed main branch.
5. Leave `release_version` as `latest`, `installer_engine` as `custom-nsis`, `package_revision` as `r1`. For validation only leave publish unchecked; files are temporary and cannot be downloaded after the job. Check publish to produce a GitHub Release. The first actual publish needs contents:write allowed by repository/organization policy.

## Configuration

- Upstream release endpoint: activescott/lessmsi/releases/latest. Explicit stable version supported, e.g. v2.12.10; no prerelease/draft builds.
- All new release tags are generated from actual selected version, engine and revision. No free-form release tag.
- Expected current custom package tag: `portable-v2.12.10-lessmsi-custom-nsis-r1`. Assets: `lessmsiPortable-2.12.10.zip`, `lessmsiPortable_2.12.10.0_custom-nsis-r1.paf.exe`, and publisher-generated `SHA256SUMS.txt`.
- `official` uses the original PortableApps.com Installer 3.9.26 source and bundled compiler. `both` produces both independently named installers with one ZIP; its tag uses `both`. This is not an official PortableApps.com-certified release. No architecture selector: original lessmsi GUI and native CAB dependency are x86; this is not an ARM64-native or x64-native rebuild.
- Shared actions: `vhick/Portable-Package-Builder@v1.1.1` and `vhick/portable-release-publisher@v1.1.1`. No Actions artifact uploads, no automatic release pruning. Only ZIP and PAF files are passed to publisher (it generates its own checksum list; local per-installer provenance JSON is not published).
- Matching existing release metadata and exact asset names/count cause a skip when publishing. This is not a remote re-hash or installed-app test. A mismatched/incomplete release or orphan tag fails; inspect the release or select `r2` rather than overwriting. A manual validation-only run still builds when a release exists.
- The workflow checks official SHA-256 via release metadata, with an independently reviewed v2.12.10 fallback pin `b4848a10ddd66ef34310d1266b69a4cc96b77aba7c35297c490a34ea52b17016`. Missing future digest or conflicting pin stops the build. A temporary sibling copy of `scripts/build.ps1` inserts a check immediately after hashing the official ZIP and before extraction; the original script on disk is not modified. If the original script's expected anchor changes, the integration stops and requires review. The source clone and patch/build operations remain those of the original builder; this hash verifies the binary ZIP, not every upstream source/dependency.
- Stage: `_work/lessmsiPortable`; output: `_dist`. AppID and root launcher remain `lessmsiPortable` and `lessmsiPortable.exe`. The existing source patch for Data/Settings, Explorer helper exclusion, x86 NuGet restore, MSBuild SolutionDir fix, and original icon creation stay in use. The wrapper verifies required files, metadata, download digest and absence of private Data files. It adds `help.html` and recreates the ZIP before the shared installer action.

## Weekly checks

Monday 05:17 UTC (13:17 Philippine time), subject to GitHub scheduling delays. Initially checks only, no Windows build or release. After reviewing upstream changes and testing the first build, optionally create repository variables under Settings > Secrets and variables > Actions > Variables:

- `LESSMSI_SCHEDULED_PUBLISH` = `true`
- `LESSMSI_SCHEDULED_ENGINE` = `custom-nsis` (or `official`, `both`)
- `LESSMSI_SCHEDULED_REVISION` = `r1`

Leave scheduled publishing off if you want to review new source releases manually. Same-job build and publishing avoids artifact storage but runs upstream compilation in a job with write permission. Use only trusted reviewed branches/upstream and do not expose the workflow to untrusted pull requests. Checkout credentials are not persisted; this reduces exposure but is not full isolation. No extra PAT is needed. Scheduled checks may be disabled by GitHub after repository inactivity.

## Windows acceptance checks before upgrading

1. Download the ZIP and chosen PAF from the actual Release and compare SHA256SUMS.txt. Test each in a separate disposable folder. A green build is not a successful Windows install test.
2. Confirm the GUI launches via lessmsiPortable.exe, displays the intended version, and can view and extract a benign MSI to a test directory. Confirm the direct CLI `App\LessMsi\lessmsi.exe` works on a benign MSI. Use ordinary trusted test files, not malicious MSI samples.
3. Confirm window size and recent files persist under `Data\Settings\lessmsi.settings.xml` on exit; the Explorer integration option remains disabled. Confirm AppInfo icon and launcher appear in PortableApps Menu. Verify `.NET Framework 4.8` is available.
4. Test the installer against a disposable copy of the portable folder with settings already present. Check settings survive. Completely exit both GUI and CLI before updating; the custom builder receives the GUI executable for its running-app check, not the CLI. Do not assume the official installer or every engine checks all running processes. Back up your complete real installation before upgrade. For ZIP upgrades never overwrite or delete existing Data.
5. The old v2.12.9 release has an extraction-path security issue corrected upstream in v2.12.10; prefer v2.12.10 or newer. The integration preserves the same-tag Core rebuild; it does not independently prove the security fix or runtime compatibility. Review the upstream release notes at https://github.com/activescott/lessmsi/releases/tag/v2.12.10.

## Validation and limitations

19 offline Python tests passed on local fixtures; YAML parsed with PyYAML and shared action input/output names checked against the exact tags. Windows PowerShell, source compilation, NSIS engines, release publication and installed GUI/CLI have NOT been run locally. The original workflow filename was not accessible during inspection, so this add-on uses a unique workflow filename and does not touch it. The original script and patch source were accessible and inspected. Future upstream changes can intentionally fail the patch or packaging checks. For troubleshooting, open the failed Actions job, expand the failing step, and share the downloaded logs. No automatic GitHub repository edits have been made.
