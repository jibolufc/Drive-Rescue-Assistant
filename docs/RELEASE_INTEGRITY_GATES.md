# Release Integrity Gates

GitHub publication is deliberately fail-closed. A `v*` tag does not create a
release unless every required platform artifact passes the gates below.

## Required gates

1. The shared Python suite passes on macOS, Windows, and Linux.
2. Windows produces a non-empty ZIP and exactly one non-empty Microsoft Store
   `.msixupload` artifact.
3. Linux produces a non-empty tar archive containing the expected executable.
4. macOS installs Python.org's signed universal2 Python 3.12 package, verifies
   both Intel and Apple-silicon architectures are present, builds from the
   tagged checkout, signs with Developer ID, receives an accepted notarization
   result, staples the app, and passes strict `codesign` and Gatekeeper
   assessment both before and after ZIP extraction.
5. The release bundle contains exactly the three approved public archives:
   Windows ZIP, Linux tarball, and macOS ZIP. Missing, additional, empty, unsafe,
   or structurally incorrect assets stop publication.
6. CI creates `SHA256SUMS` from the validated archives.
7. The GitHub release job downloads only the `verified-release-files` artifact;
   it never publishes the raw build artifacts directly.

The Microsoft Store `.msixupload` remains a private Actions artifact for Partner
Center submission and is not added to the public GitHub release.

## Required GitHub Actions secrets

Configure these repository or protected-environment secrets before creating a
release tag:

- `MACOS_CERTIFICATE_P12`: base64-encoded Developer ID Application certificate
  and private key exported as a password-protected `.p12`.
- `MACOS_CERTIFICATE_PASSWORD`: password used for the `.p12` export.
- `MACOS_KEYCHAIN_PASSWORD`: strong throwaway password used only for the
  temporary CI keychain.
- `APP_STORE_CONNECT_API_KEY_P8`: base64-encoded App Store Connect Team API
  private key.
- `APP_STORE_CONNECT_KEY_ID`: API key ID.
- `APP_STORE_CONNECT_ISSUER_ID`: Team API issuer ID.

Never commit the `.p12`, `.p8`, passwords, decoded secret values, or private
notarization logs. The workflow decodes credentials only into the runner's
temporary directory and removes the temporary keychain and key files even when
a job fails.

## Release flow

Pull requests and branch pushes run the shared cross-platform tests and normal
Windows/Linux build checks. Tag pushes additionally run the credential-backed
Mac release job and the final asset validator. If required secrets are absent,
notarization fails, Gatekeeper rejects the extracted app, Windows tests fail, or
the public asset set differs from the approved list, the release job cannot run.

Before pushing a real release tag, use a disposable prerelease tag or a manual
workflow test on a protected branch after the secrets are configured. Do not
reuse or overwrite an existing public tag merely to test the gates.
