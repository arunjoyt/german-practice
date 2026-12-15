---
status: accepted
date: 2026-12-15
---

# Releases are container images that CI builds and publishes

## Context

ADR 0014 gives a container image, but an operator must build it from the source. In M4b, a team other than the developers deploys the app. That team needs a tested image that it can pull, and an event that tells it when a release is ready.

## Decision

A release starts with a `v*` tag. CI runs the tests, builds the image, checks that the container starts, and publishes the image to the GitHub container registry with a build provenance record. The image is public. Then CI sends a release event to a deployment repository. A repository setting names the deployment repository. If the setting is empty, CI does not send the event. The release makes no AI call and uses no AI provider key. The repository names no host (ADR 0014 stays). See `DESIGN-M4b.md` §2.6.

## Consequences

The operator deploys the image that CI tested, not a new build. Each running image has a version and a commit. The operator's pipeline does the deploy, and this repository has no access to a server. A release needs a tag, which is one more step for the developer.

## Alternatives considered

- **The operator builds from the source:** each operator builds again, and the image that runs is not the image that CI tested.
- **A release for each merge to `main`:** each merge goes to the testers, with no step to choose a release.
- **CI deploys to the server:** the repository needs the secrets and the address of a host, which ADR 0014 does not allow.
- **Image signing, a software bill of materials, and an image scan:** more parts than one container for a small test group needs. Look at them again before M6.
