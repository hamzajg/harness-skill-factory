# Content distribution and versioning

## Canonical source

Canonical skills, challenges, rubrics, and declared assets live in the Git content catalogue. They are immutable from the running learner workflow. Content changes are reviewed as normal source changes.

## Identity and version

- Skill IDs and challenge IDs are stable, lowercase, path-like identifiers.
- Challenge versions use semantic versioning for content compatibility.
- Each assignment records both the declared version and a cryptographic digest of the normalized manifest and declared content assets.
- A content digest is necessary because a contributor could change a Markdown file without changing the manifest version.

## Assignment pinning

Once an assignment is created, it references its original challenge version and digest. Updating the catalogue does not rewrite the assignment. A learner may explicitly migrate/restart on a newer version later; that behaviour is not required for the first release.

## Asset rules

Assets must be declared by relative path. The catalogue loader rejects absolute paths, traversal segments, symlinks escaping the catalogue root, and undeclared file references. Large binary assets should be avoided in the initial catalogue.

## Check resolution

`execution.checks` paths are resolved relative to the challenge directory inside the catalogue, using the same rejection rules as assets. If a declared check path does not exist in the catalogue the challenge is invalid, even when an identically named file exists in the learner workspace. The content digest covers the canonical checks, so a digest change is detectable when a maintainer edits them.

## Future remote catalogue

A future hosted catalogue may distribute signed, versioned content bundles. The first release needs only a local Git checkout and should not implement a package registry.
