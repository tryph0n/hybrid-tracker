## What and why

## Checklist

- [ ] The pipeline is green, and the commands of the page "Run the checks" (`docs/checks.md`) pass locally.
- [ ] Each "Done when" item has evidence: a command output, a test name or a link.
- [ ] The diff stays within the issue and within its size label. A larger diff means stop and split.
- [ ] The docs that the change affects are updated.
- [ ] Each [diagram](https://hybrid-tracker.readthedocs.io/en/latest/diagrams.html) is still true, or an issue is open to correct it.
- [ ] No secret is committed.
- [ ] A new dependency has a reason written in this pull request.
- [ ] The title follows Conventional Commits, and the body says `Closes #n`.
- [ ] A change of `SCHEMA_VERSION` has the trailer `Data-Version: <version> <change>` in the last paragraph of the commit message.
