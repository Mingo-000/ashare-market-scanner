# COS connectivity validation

Status: isolated validation workflow only; COS is not the production storage backend.

## Scope

- Manual trigger only: `.github/workflows/cos-connectivity-validation.yml`.
- Runs on the existing Tencent Cloud self-hosted Runner.
- Uses repository secrets `COS_SECRET_ID` and `COS_SECRET_KEY`.
- Fixed target: bucket `ashare-research-archive-1550066518`, region `ap-shanghai`.
- Writes only one small synthetic probe object under `connectivity-tests/<github_run_id>/probe.json`.
- Verifies upload, HEAD metadata, prefix listing, download bytes and SHA-256.
- Attempts deletion of only that synthetic probe and requires the request to be denied. If deletion succeeds, the workflow fails and reports an over-permission finding.
- When deletion is correctly denied, the tiny probe object remains in COS because the test identity intentionally has no delete permission. It must not be mistaken for business data.

## Non-goals and safety

- Does not read, upload, modify, move, or delete A-share datasets, reports, research outputs, or existing archives.
- Does not modify the filesystem storage backend, production workflows, schedules, Runner services, or existing storage paths.
- Does not configure lifecycle rules or enable COS as a production backend.
- SDK installation is isolated under the ephemeral GitHub Runner temp directory; no persistent Runner package installation.
- Never prints SecretId or SecretKey.

## Required GitHub repository secrets

- `COS_SECRET_ID`
- `COS_SECRET_KEY`

## Acceptance

All of the following must pass in the same workflow run:

1. Both secrets are present.
2. COS object upload succeeds.
3. HEAD reports the expected object size.
4. Prefix listing returns the probe key.
5. Downloaded bytes and SHA-256 match the uploaded payload.
6. Delete is denied (HTTP 403 or AccessDenied).
7. HEAD confirms the probe object remains present.

A successful run validates credentials and the tested bucket/object permissions only. It does not establish production adapter readiness, immutability/versioning, multipart behavior, concurrency safety, cost controls, or migration readiness.
