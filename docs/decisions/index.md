# Decision records

A decision record keeps the reason for a choice of service, storage, framework or data
schema, so that a later reader can tell when the reason no longer holds. The maintainer
guide says [when a record is required](../maintainer.md#record-a-decision).

The table gives the status of each record and the record that replaces it:

| Record | Status | Date | Replaced by |
| --- | --- | --- | --- |
| [0001. Record decisions](0001-record-decisions.md) | Accepted | 2026-11-25 | |
| [0002. Schema v2](0002-schema-v2.md) | Accepted | 2026-11-25 | |
| [0003. Storage layout, licence families and access](0003-storage.md) | Accepted | 2026-11-25 | [0007](0007-changelog.md), [0008](0008-no-news-pipeline.md), in part |
| [0004. De-duplication across sources](0004-deduplication.md) | Accepted | 2026-11-25 | |
| [0005. Front end, pages and design rules](0005-pages-and-design.md) | Accepted | 2026-11-26 | |
| [0006. News pipeline in two stages](0006-news.md) | Superseded | 2026-11-26 | [0008](0008-no-news-pipeline.md) |
| [0007. Changelog in the Common Changelog form](0007-changelog.md) | Accepted | 2026-11-30 | |
| [0008. No news pipeline](0008-no-news-pipeline.md) | Accepted | 2026-12-02 | |
| [0009. No custom API](0009-api.md) | Accepted | 2026-12-27 | |

## Change a record

An accepted record keeps its text, because it shows what was decided on its date, and why.
Only these changes are allowed:

- a status line;
- an "In short" block under the date, with the decision as it holds today; update it when a detail of the decision changes;
- a mark at a part that is replaced, with a link to what replaces it;
- a fix of a false fact or a dead path;
- a move of dated notes to "Changes", at the end.

When a decision changes, write a new record. A change of a detail goes to the
[changelog](https://github.com/tryph0n/hybrid-tracker/blob/main/CHANGELOG.md), which is drafted
at each release from the titles of the pull requests. Do not add a dated note to the
record: such notes made records 0004 and 0005 hard to read.

## Add a record

1. Copy [the template](template.md) to `docs/decisions/NNNN-short-title.md`, with the next
   free number, delete the `orphan: true` block at its top, and fill in its four parts.
2. Add the record to the table above and to the `toctree` at the end of
   `docs/decisions/index.md`. The docs build fails when a record is not in the `toctree`.
3. If the record replaces another one, set the status of the old record to
   `Superseded by NNNN`, and fill in "Replaced by" in the table. If it replaces only a part,
   put a mark at that part.

```{toctree}
:hidden:

0001-record-decisions
0002-schema-v2
0003-storage
0004-deduplication
0005-pages-and-design
0006-news
0007-changelog
0008-no-news-pipeline
0009-api
```
