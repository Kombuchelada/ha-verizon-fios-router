# How it was built

This integration is built by directing AI coding agents. The maintainer decides what to take on, tests it on their own Verizon CHR30A, and merges and releases. Agents ([Claude Code](https://claude.com/claude-code)) write the code, the tests, the docs, the specs and the pull requests, and the agent that built v0.1.0 also chose its safety limits. Commits carry a `Co-Authored-By: Claude` trailer, because that's how the work gets done.

v0.1.0 landed as a single commit, so the history doesn't show the decisions behind it. The [design records](adr/README.md) do: each states a decision, the alternatives, and the test that pins it. This page shows how the work is organized, with links to the real issues.

## What the maintainer owns

- **The router.** The integration is tested on the maintainer's CHR30A, firmware 4.1.7.8822, which it monitors every day. Only the maintainer runs anything against it, such as [`scripts/live_check.py`](https://github.com/Kombuchelada/ha-verizon-fios-router/blob/main/scripts/live_check.py), which checks a new firmware against the real router, and its `--dump`, which test fixtures are built from. Agents never contact the router. Their work runs against the fake router ([ADR 0006](adr/0006-https-fake-router.md)).
- **What ships.** The safety limits below came from the agent that built v0.1.0, and the maintainer shipped them. The design records now keep a later agent from loosening one. What the integration may do to a router that runs a household:
  - one admin session and one login attempt, because the router locks out after failed logins ([ADR 0002](adr/0002-one-session-one-login-attempt.md));
  - four writes, with the factory reset unreachable even though it shares an endpoint with reboot ([ADR 0004](adr/0004-factory-reset-unreachable.md));
  - the Wi-Fi passphrase dropped at the parser, diagnostics redacted, fixtures scrubbed ([ADR 0005](adr/0005-secrets-stop-at-the-parser.md)).

  The README's [What it never calls](https://github.com/Kombuchelada/ha-verizon-fios-router#what-it-never-calls) is the public list.
- **Scope.** Which routers to support, and which requests to take on. The CR1000A and CR1000B speak a different API, so the README points their owners to another project instead of half-supporting them. Requests such as extender support ([#2](https://github.com/Kombuchelada/ha-verizon-fios-router/issues/2)) and a proposed merge with that project ([#1](https://github.com/Kombuchelada/ha-verizon-fios-router/issues/1), declined in favor of cross-links, since the two share no code) are the maintainer's call, and specs mark them out of scope.
- **Merges and releases.** Changes reach `main` through pull requests, and the maintainer merges them. v0.1.0 was tagged and released by hand; later releases come from a pushed tag ([RELEASING.md](https://github.com/Kombuchelada/ha-verizon-fios-router/blob/main/docs/RELEASING.md)), which only the maintainer pushes.
- **The rules.** [AGENTS.md](https://github.com/Kombuchelada/ha-verizon-fios-router/blob/main/AGENTS.md), and the design records, which keep an agent from undoing a deliberate choice.

## The loop

### 1. A spec, written as an issue

Since the review that produced [#3](https://github.com/Kombuchelada/ha-verizon-fios-router/issues/3) to [#6](https://github.com/Kombuchelada/ha-verizon-fios-router/issues/6) ([worked examples](#worked-examples)), each piece of work starts as a GitHub issue an agent can carry out without asking questions. The maintainer's request comes first, in their own words, and an agent writes the rest around it:

- **What's wanted:** the request, quoted.
- **What I found:** the current state, and the files involved.
- **Acceptance criteria:** checkboxes the PR has to tick.
- **Testing decisions:** each contract the change creates, the boundary that proves it, and the test file it extends.
- **Out of scope**, and the maintainer's standing decisions, such as "never contact the real router".

[#3](https://github.com/Kombuchelada/ha-verizon-fios-router/issues/3) is a good example ([PR #11](https://github.com/Kombuchelada/ha-verizon-fios-router/pull/11) carries it out). The README says `live_check.py` only reads, and nothing checked it. The spec's testing decisions say how to prove it without a router: run the script over real HTTPS against the fake router, and assert on the requests the fake recorded.

### 2. Agents implement in isolated worktrees

An orchestrator agent reads the spec and splits it into tickets if it's big enough to need them. [#6](https://github.com/Kombuchelada/ha-verizon-fios-router/issues/6), the site work, became [#7](https://github.com/Kombuchelada/ha-verizon-fios-router/issues/7), [#8](https://github.com/Kombuchelada/ha-verizon-fios-router/issues/8) and [#9](https://github.com/Kombuchelada/ha-verizon-fios-router/issues/9), with #7 (the screenshot script) blocking #9 (the post and README that use its screenshots).

Implementer agents each work in their own git worktree and branch, test first: a failing test through the public interface, then the code that makes it pass. A test has to fail for the reason it names: for a guard that already exists, the agent breaks the guard, watches the test go red, and restores it. A merger agent brings the branches together on the PR branch. Separate worktrees let several specs run side by side.

### 3. Review passes

Before a PR leaves draft, fresh agents that didn't write it review it:

- **Code review**, against the conventions in AGENTS.md and the spec's acceptance criteria.
- **Test review:** does each new test prove a contract from the spec, fail for the right reason, and run fast? Tests that only restate the code are cut.

A fixer agent takes the findings that are in scope. Findings that would change the scope, or that need judgment, go into the PR description as questions for the maintainer.

### 4. CI as the guardrail

Every push runs the suite on two Home Assistant releases: the pinned one and the oldest the integration supports, `2026.8.0` ([`tests.yml`](https://github.com/Kombuchelada/ha-verizon-fios-router/blob/main/.github/workflows/tests.yml)). Hassfest and HACS validation run on every push and weekly ([`validate.yml`](https://github.com/Kombuchelada/ha-verizon-fios-router/blob/main/.github/workflows/validate.yml)), and ruff and actionlint check the code and the workflows ([`lint.yml`](https://github.com/Kombuchelada/ha-verizon-fios-router/blob/main/.github/workflows/lint.yml)).

### 5. Evidence in every PR

A PR says what changed, how it was checked, and what couldn't be checked without the router. The checks are things a reviewer can rerun: the commands and their results, and for each new test, the deliberate break that turned it red. The PR that added this page ([#12](https://github.com/Kombuchelada/ha-verizon-fios-router/pull/12)) did the same for the design records: each "Pinned by" line that says a break fails a test was checked by making that break and running the suite.

## Worked examples

The maintainer had an agent review a sibling project, [Glowbar](https://github.com/Kombuchelada/glowbar), picked the items worth doing there, and then asked for the same here. Each item became a spec.

| Issue | What it asked for | Pull request |
| --- | --- | --- |
| [#3](https://github.com/Kombuchelada/ha-verizon-fios-router/issues/3) | Tests for `scrub.py`, `live_check.py`'s read-only claim and logout on shutdown, and coverage in CI | [#11](https://github.com/Kombuchelada/ha-verizon-fios-router/pull/11) |
| [#4](https://github.com/Kombuchelada/ha-verizon-fios-router/issues/4) | Lint and format checks, workflow lint, and a tag-driven release workflow | [#10](https://github.com/Kombuchelada/ha-verizon-fios-router/pull/10) |
| [#5](https://github.com/Kombuchelada/ha-verizon-fios-router/issues/5) | The design records, this page, and AGENTS.md | [#12](https://github.com/Kombuchelada/ha-verizon-fios-router/pull/12) |
| [#6](https://github.com/Kombuchelada/ha-verizon-fios-router/issues/6) | Search visibility, generated screenshots, a social preview and a blog post on the project site | [#13](https://github.com/Kombuchelada/ha-verizon-fios-router/pull/13), from issues [#7](https://github.com/Kombuchelada/ha-verizon-fios-router/issues/7), [#8](https://github.com/Kombuchelada/ha-verizon-fios-router/issues/8) and [#9](https://github.com/Kombuchelada/ha-verizon-fios-router/issues/9) |
| [#14](https://github.com/Kombuchelada/ha-verizon-fios-router/issues/14) | Found while drafting the blog post: the reboot guard let `{"action": False}` and other spellings of the path through | [#15](https://github.com/Kombuchelada/ha-verizon-fios-router/pull/15) |

## Why it works

The spec and the PR are the record: anyone can read why a change was made, what it was checked against, and what was left open. Agents do the typing, the test-writing and the first reviews. The maintainer's time goes where agents can't go: choosing what to take on, deciding what ships, and running it on the real router.
