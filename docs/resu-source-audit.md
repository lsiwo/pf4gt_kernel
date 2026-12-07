# Re:SU source selection: first Kconfig audit

Scope: exact revisions in sources/resu.lock.json; inspected kernel/Kconfig of release, main and both built-in branches, and main kernel/Makefile and kernel/LICENSE. This is not a full code security audit, compilation or integration.

| Candidate | Observed findings | Decision |
|---|---|---|
| v3.0.0 | KSU depends on KPROBES and EXT4_FS; KPM default n; manager/policy disabling defaults n | Stable review reference |
| main | Same observed defaults; later revision than release | Primary comparative review candidate |
| builtin | ADB root and SUSFS default y | Reject unmodified defaults |
| builtin-new | SELinux dependency, LSM hooks enabled; alternative low-level hook modes and ADB root default y | Reject unmodified defaults |

Do not choose built-in merely because branch name matches an integration goal. Prefer minimal authorized privilege surface, preserve SELinux and platform security. Evaluate standard documented integration path from release/main first; if impossible with selected kernel, document blocker rather than silently importing another privileged backend. Keep root policy and manager checks mandatory. No hidden or automatic root for ADB/applications, no default kernel patch modules. Full review must cover per-file licensing, owner approval, identity binding, UID reuse, request lifecycle, persistence, revocation, downgrade, module integrity, SELinux policy, and negative tests in isolated lab environment.

ROOT-01 remains blocked: no Re:SU implementation or privileged source integrated. Next actual root deliverable is a reviewed user-space authorization policy contract and test corpus independent of the final Nova backend. Historical 40900 references superseded by specification 1.2.
