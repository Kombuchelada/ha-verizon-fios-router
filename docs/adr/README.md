# Design decisions

Short records of the decisions that shape this integration: the context, what was decided, the alternatives rejected, the consequences, and the test that pins each one. v0.1.0 landed as a single commit, so these records are where the reasoning lives.

| # | Decision |
| --- | --- |
| [0001](0001-own-client-no-dependencies.md) | Its own client, and no runtime dependencies |
| [0002](0002-one-session-one-login-attempt.md) | Hold one admin session, and never retry a rejected login |
| [0003](0003-own-http-session-for-the-router.md) | A separate HTTP session for the router, with certificate checks off on it alone |
| [0004](0004-factory-reset-unreachable.md) | Five writes, and the factory reset is unreachable |
| [0005](0005-secrets-stop-at-the-parser.md) | The Wi-Fi passphrase stops at the parser, and diagnostics are redacted |
| [0006](0006-https-fake-router.md) | Test against an HTTPS fake router, not a mocked client |
| [0007](0007-tracker-device-info-and-empty-device-cleanup.md) | Trackers set their device through attributes, and setup unlinks the ones no other integration knows and removes empty per-client devices |

To add one, take the next number and keep it short. A decision earns a record when it's hard to undo, would surprise a reader of the code, and came from a real trade-off. Name the test that pins it, and check that the test fails when the decision is broken on purpose.
