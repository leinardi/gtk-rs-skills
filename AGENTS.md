# AGENTS.md

Project authority for `gtk-rs-skills`. Read this before changing anything here.

For **how to review** a change to this repo, use the `adversarial-review` skill in
`.agents/skills/` — it owns the review procedure and the review checklist.

## What this is

A Claude Code plugin (and a set of open Agent Skills) for building modern GTK 4 + libadwaita
applications in Rust with gtk-rs:

- `skills/gtk-rs-development/` — the main skill: `SKILL.md` holds the rules that apply to every
  change and routes to 20 topic references in `references/`.
- `skills/gtk-rs-new-app/` — scaffolds a new app: `scripts/new_app.py` copies
  `assets/template/` and substitutes `{{TOKEN}}` placeholders.
- `skills/gtk-rs-review/` — a review checklist for gtk-rs code.
- `.claude-plugin/` — plugin and marketplace manifests. `docs/` — human-facing extras.

What ships is **text an agent acts on** and **a template that becomes someone's project**. The
failure that matters is not a lint error: it is guidance that compiles in nobody's project, an API
that does not exist at the pinned version, or a template that generates an app which does not
build, run or pass validation.

## The rules

1. **Every code claim is checked against the pinned versions.** The tested baseline is gtk4 0.11 /
   libadwaita 0.9 / glib 0.22 (GTK 4.24, libadwaita 1.10, GNOME 51), stated in
   `skills/gtk-rs-development/SKILL.md`; the scaffold requires it, and guidance for older projects
   says to verify against their own versions instead. A Rust snippet must `cargo check` (and pass
   clippy pedantic for code a reader would copy) against those crates; a Blueprint snippet must
   compile with `blueprint-compiler`. An API, signature, feature gate or version number is confirmed
   in the crate source (`~/.cargo/registry/src/*/`), the installed GTK/libadwaita docs or the
   upstream source — never from memory. Anything that cannot be checked is either left out or
   marked `(verify)`.
2. **The template always generates a working app.** After any change under
   `skills/gtk-rs-new-app/`, `make test` and `make template-check` pass: the generated project is
   `cargo fmt`/`clippy -D warnings` clean, builds with Meson and passes `meson test` (cargo test plus
   desktop, metainfo and schema validation). In CI, the `template-clippy` job covers fmt and clippy
   and the `template-check` job covers the build and tests, both through flatpak-builder on the
   GNOME 51 SDK.
3. **References agree with the template and with each other.** The template is the canonical
   setup (config via `option_env!`, resource prefix = `resource-base-path`, schema id and path
   derived from the app id, schema compiled in the build dir, `cargo_vars` env). A reference that
   describes the build must match it; a version bump updates the template, `SKILL.md`'s baseline
   line, `deprecated-apis.md` and every reference that names the old version.
4. **Shipped text stays agent-shaped.** `SKILL.md` descriptions say what the skill does *and*
   when to use it, under 1024 characters; `SKILL.md` bodies stay short and route to references;
   references open with "Read this when…", carry a contents list when long, and end with Pitfalls
   and See also. Cross-references use the exact sibling file names.
5. **Attribution is kept.** Material adapted from third parties is listed in
   `THIRD_PARTY_NOTICES.md` with its licence (glimpse's skill is BSD-3-Clause, the gtk-rs book MIT).
   Real-app code is cited by path, not copied.

## Layout

| Path | What it is |
| --- | --- |
| `skills/*/SKILL.md` | Skill entry points (YAML frontmatter + Markdown). |
| `skills/gtk-rs-development/references/*.md` | Topic references loaded on demand. |
| `skills/gtk-rs-new-app/assets/template/` | The project template; `{{TOKENS}}` are substituted by the generator. Exempt from YAML/Markdown linters and the licence-header check. |
| `skills/gtk-rs-new-app/scripts/new_app.py` | The generator; run as `python3 -I`, standard library only. |
| `tests/` | pytest suite for the generator, for `scripts/release_bump.py` and for which CI jobs a pull request may skip. |
| `.github/ci-changes.rules` | What a changed path needs in CI. Only `ci.yaml`'s `changes` job decides a skip, with gh-composite-actions' `ci-changes` and the base commit's rules; a path no rule matches runs everything, and `ci-result` accepts a skip only on an explicit `false`. |
| `.mk/test.mk` | Local make targets (`test`, `template-generate`, `template-check`, `template-flatpak`). |
| `.mk/release.mk`, `scripts/release_bump.py` | `make release-bump VERSION=X.Y.Z`: writes the version into `.claude-plugin/plugin.json` for the Release workflow. |
| `.mk/help.mk`, `.mk/pre-commit.mk`, `scripts/bootstrap-mk-common.sh` | Fetched from `leinardi/make-common`; change them upstream. |

## Commands

```console
make help             # every target
make pre-commit-install
make check            # pre-commit on every file
make test             # unit tests, in parallel, no GTK needed (PYTEST_ARGS="<file> -x" for some)
make template-check   # generate + fmt + clippy + meson build/test (needs GTK 4.24, libadwaita 1.10, blueprint-compiler)
make template-flatpak # generate + flatpak-builder (GNOME 51 SDK)
```

Verifying snippets: copy the generated app (`make template-generate`, then work in a copy of
`$TMPDIR/gtk-rs-skills-template-check`), put each snippet in a module with the minimum
scaffolding, and run `cargo check` / `cargo clippy`. Never edit the template while experimenting.

## Validation matrix

Run before considering an edit done. `make check` applies to every row.

| You edited | Run |
| --- | --- |
| `skills/**` guidance or references | compile every Rust/Blueprint snippet you touched against the pinned crates (rule 1) |
| `skills/gtk-rs-new-app/**` (template, generator) | `make test`, `make template-check` |
| `tests/**`, `scripts/release_bump.py`, `.mk/release.mk` | `make test`; for the bump, `make release-bump VERSION=<higher>` shows a one-line diff (then restore the file) |
| `.github/workflows/**`, `.github/dependabot.yml` | `pre-commit run actionlint --all-files`, `make test`; reason through each trigger the workflow has |
| `.github/ci-changes.rules`, a new top-level path | `make test`; a `none` rule is only for a path neither template job reads |
| `**/*.md` | `make check` (markdownlint); prose wrapped at 100 columns |

## Pull request reviews

[ai-code-review](https://github.com/leinardi/ai-code-review) reviews every pull request with Claude
(`.github/workflows/ai-review.yaml`, settings in `.ai-code-review.yaml`; the versions on `main`
count). The App `leinardi-ai-review-public` posts the results.

- **It starts by itself** when a pull request is opened, marked ready or pushed to. Comment `/review`,
  with nothing else in the comment, to get a review again or after a failed one. Every review uses the
  maintainer's Claude plan, so push finished work, not every small step.
- **One comment is the summary**, edited after each round: the result, the open findings and a prompt
  with all of them. New findings on the diff also get inline comments. Older reviews are hidden.
- **Check each finding against the code.** Fix it, or answer in its conversation why it does not hold:
  the next round reads the answer. Conversations about fixed findings are resolved automatically.
- **The required check `ai-code-review (main)`** is green when nothing blocks the merge, yellow while
  there is no result, and red for blocking findings or a failed review; its text gives the reason.
- **Approvals:** the App approves the maintainer's pull requests when nothing blocks them. It never
  approves those of bots, such as Dependabot, or from forks: they get the comment, the check and,
  where something blocks, a request for changes, and the maintainer decides. A fork's pull request
  needs a `/review` from the maintainer for each commit.
- A push makes the approval outdated, and a pull request has to be up to date with `main`: update it
  once, right before the merge.

## Commits

[Conventional Commits 1.0.0](https://www.conventionalcommits.org/en/v1.0.0/) with a scope, enforced
by `conventional-pre-commit` (`commit-msg`) and the `conventional-commits` CI job. Scopes in use:
`development`, `new-app`, `template`, `review`, `references`, `plugin`, `docs`, `ci`, `deps`,
`make`, `tests`.

The type decides the release (svu, through the Release workflow): `feat` → minor, `fix` → patch,
`!` or `BREAKING CHANGE:` → major, even from a 0.x version; every other type (`build`, `chore`,
`ci`, `docs`, `perf`, `refactor`, `revert`, `style`, `test`) bumps nothing. What ships is the
skills, references and template, so:

- new guidance, a new reference or skill, a new template capability → `feat`;
- wrong guidance, a snippet that does not compile, a broken template → `fix`, even when it is a
  performance improvement, a refactor or a revert;
- CI, tests, repo tooling, README/CONTRIBUTING → `ci`, `test`, `build`, `chore` or `docs`.

svu matches `feat`/`fix` anywhere in the subject (`prefix:` counts as `fix:`), so avoid a word
ending in `feat` or `fix` directly before a colon in other subjects.

## Releases

See [`docs/release.md`](docs/release.md). Tags are `gtk-rs-skills--v<version>`, created by CI from
the version in `.claude-plugin/plugin.json`.
