---
name: release
description: Prepare and publish a stable SemVer release of the Norma plugin with curated release notes. Use only when explicitly invoked through /release or /skill:release.
argument-hint: '<major|minor|patch>'
disable-model-invocation: true
---

# Stable Norma Release

Prepare and publish a stable release of `amiranagram/norma`. A release is the version in `plugins/norma/.claude-plugin/plugin.json` changing on `master`: Claude Code installs a new version when that number changes. The `Release` workflow (`.github/workflows/release.yml`) makes the bump commit, the tag and the GitHub release. This skill audits, writes the notes, previews, and starts that workflow. A release is a remote mutation: perform every validation and preview the complete release before asking for approval.

## Input

Accept exactly one argument: `major`, `minor`, or `patch`. Stop without making a release if the argument is missing, duplicated, or unsupported.

Use tags in strict `vMAJOR.MINOR.PATCH` form. Pre-release and build metadata are not supported.

## Safety boundaries

- Work from the latest fetched `norma/master` (the remote for `github.com/amiranagram/norma`), never the checked-out branch, local `HEAD`, index, or working tree.
- Do not include uncommitted changes in analysis or release notes.
- Do not switch branches, stash changes, commit, push, create a tag, or edit `plugin.json`; the workflow does the bump.
- Do not start the workflow until the user explicitly confirms the final preview.
- Treat the invocation as permission to prepare a release, not permission to skip confirmation.

## 1. Establish the release target

1. Confirm `git` and `gh` are available.
2. Confirm `gh auth status` succeeds and `gh repo view amiranagram/norma` resolves.
3. Find the git remote whose URL points at `amiranagram/norma` and fetch its `master` with tags, without checking out files.
4. Resolve and retain the exact `master` commit SHA as the immutable release target.
5. Read tags from the fetched repository. Stable release tags must match exactly:

   ```text
   ^v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$
   ```

6. Stop if version-like tags are malformed or the candidate tag or release already exists locally or on GitHub.
7. Choose the greatest strict stable SemVer tag by numeric version, not tag date or lexical ordering.
8. Read `version` from `plugins/norma/.claude-plugin/plugin.json` at the target SHA. When a stable tag exists, stop unless it equals that tag's version.

When no stable tag exists, use `v0.0.0` only as the arithmetic baseline. Otherwise calculate the next version mechanically:

- `major`: increment major; reset minor and patch to zero.
- `minor`: retain major; increment minor; reset patch to zero.
- `patch`: retain major and minor; increment patch.

Stop if the result is below the `plugin.json` version. It may equal it only for the first release, which then publishes that version without a bump commit.

## 2. Validate history and CI

If a previous stable release exists:

- Verify its tag resolves to a commit.
- Require it to be an ancestor of the target SHA.
- Use `PREVIOUS_TAG..TARGET_SHA` as the committed release range.

For the first release, inspect committed history ending at the target SHA. In all cases, require at least one release commit.

Use GitHub CLI data to require the newest runs of both `.github/workflows/tests.yml` (`Tests`) and `.github/workflows/static.yml` (`Static Checks`) for the exact target SHA to have completed successfully. Stop if either run is missing, pending, skipped, cancelled, or unsuccessful. Do not substitute checks from another commit.

## 3. Audit the SemVer bump

Inspect the commits, changed files, relevant diffs, and associated pull requests in the committed release range. Commit or PR prefixes are evidence, not the final classification. Only changes under `plugins/norma/` and `.claude-plugin/` reach users; tests, ADRs and repository tooling are internal.

Classify observable compatibility across Norma's contracts: the `norma` CLI and its JSON output, the record format Claude writes, the store (`.norma/knowledge.json`) and rule files (`.claude/rules/norma/`), hook behaviour and delivery, guards and the staged commit check with its exit codes, the supported Python version, and behaviour documented in `README.md`:

- `patch`: backward-compatible fixes and internal changes only.
- `minor`: backward-compatible features or meaningful new behaviour; it may also include fixes.
- `major`: incompatible changes to any of those contracts, such as a store a previous version cannot read or a removed command; it may also include features and fixes.

Refuse a requested bump that is smaller than the changes require. Identify the incompatible or feature-level changes that require the larger bump. A larger requested bump may proceed, but call out the conservative choice in the preview.

## 4. Write curated release notes

Derive every claim from the committed range or associated pull-request context. Do not hallucinate user benefits, copy commit messages mechanically, or expose irrelevant implementation noise.

Write for Norma's users:

1. Open with a short polished overview of what changed and why it matters.
2. Add only thematic sections that contain meaningful material, normally `Highlights`, `Improvements`, and `Fixes`.
3. Add `Upgrade notes` only when users must act: a store change, a new requirement, or changed behaviour they rely on. Say that updating takes `claude plugin marketplace update norma`, `claude plugin update norma@norma` and a new session.
4. Add `Full changelog` with a GitHub comparison link from the previous tag to the new tag when a previous release exists.

Use concise bullets within sections. Prefer outcomes and coherent themes over a raw commit list. Link relevant pull requests where available.

Create a concise release title containing the new version and a reader-facing theme.

## 5. Preview and confirm

Present all of the following before any remote mutation:

- Previous release or `none`.
- Requested bump and SemVer audit result.
- New tag, and whether the workflow will commit a `plugin.json` bump.
- Exact target SHA on `master`.
- Release title.
- Complete release body exactly as it will be published.

Ask the user to explicitly choose whether to publish or cancel. Do not treat silence, an earlier instruction, or the initial command as confirmation.

## 6. Publish

Only after explicit confirmation:

1. Write the approved body to a temporary file outside the repository.
2. Start the workflow on `master` with the approved values:

   ```sh
   gh workflow run release.yml --repo amiranagram/norma --ref master \
     -f bump=<bump> -f sha=<target sha> -f title=<title> -f notes="$(cat <body file>)"
   ```

3. Remove the temporary file.
4. Find the run it started (`gh run list --workflow release.yml --repo amiranagram/norma --limit 1`) and follow it with `gh run watch <id> --exit-status`.
5. Report the release URL (`gh release view v<version> --repo amiranagram/norma --json url`).

The workflow refuses if `master` moved past the target SHA, if either check did not pass for it, or if the version does not follow from the tags. If the run fails, report the failed step and its log. Do not retry automatically, force tags, delete remote objects, or attempt cleanup that could destroy a partially created release.
