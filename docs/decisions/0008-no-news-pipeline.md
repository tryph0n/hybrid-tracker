# 0008. No news pipeline

Status: Accepted.
Date: 2026-12-02.

## Context

[Record 0006](0006-news.md) publishes no row that a person has not approved
([lines 44-48](https://github.com/tryph0n/hybrid-tracker/blob/728c644e0c12aaefdeb700944f25120765b010f7/docs/decisions/0006-news.md?plain=1#L44-L48)),
and in its first stage the reviewer reads every candidate
([lines 172-173](https://github.com/tryph0n/hybrid-tracker/blob/728c644e0c12aaefdeb700944f25120765b010f7/docs/decisions/0006-news.md?plain=1#L172-L173)).
So the pipeline needs a review by a person every day. The maintainer cannot
give the time that a daily review queue needs. The project uses curated
datasets so that it does not review the news itself
([closing comment of #51](https://github.com/tryph0n/hybrid-tracker/issues/51#issuecomment-7355351480)).

The event sources of the registry are datasets that their authors curate
([closing comment of #51](https://github.com/tryph0n/hybrid-tracker/issues/51#issuecomment-7355351480);
registry: [`sources.py`, lines 138-205](https://github.com/tryph0n/hybrid-tracker/blob/728c644e0c12aaefdeb700944f25120765b010f7/src/tracker/sources.py#L138-L205)).
The European Observatory of Drone Incidents (EODI) is the only live event
source, and all its rows are in the domain `air`
([`eodi.py`, line 234](https://github.com/tryph0n/hybrid-tracker/blob/728c644e0c12aaefdeb700944f25120765b010f7/src/tracker/eodi.py#L234)).
Leiden and EuRepoC are static. Stanford is a context table and gives no events.

The Cyber Events Database gave its permission for non-commercial use on
2 December 2026
([permissions, line 16](https://github.com/tryph0n/hybrid-tracker/blob/728c644e0c12aaefdeb700944f25120765b010f7/docs/permissions.md?plain=1#L16)).
[#97](https://github.com/tryph0n/hybrid-tracker/issues/97) (M3-05), Adapter
for a source whose permission arrived, can add it to the registry.

## Decision

We build no news pipeline. New events come only from the event sources of the
registry.

## Alternatives rejected

- A low daily cap on the candidates: a person still reviews each kept row every
  day ([record 0006, lines 44-48](https://github.com/tryph0n/hybrid-tracker/blob/728c644e0c12aaefdeb700944f25120765b010f7/docs/decisions/0006-news.md?plain=1#L44-L48)),
  and the candidates over the cap are dropped with no review.
- A language model triage: a person still approves each row before it is
  published ([record 0006, lines 44-48](https://github.com/tryph0n/hybrid-tracker/blob/728c644e0c12aaefdeb700944f25120765b010f7/docs/decisions/0006-news.md?plain=1#L44-L48)),
  so the daily review stays.
- Publish the news rows with no review: "a wrong attribution shown as a fact
  can harm a person or the credibility of the project"
  ([record 0002, lines 36-38](https://github.com/tryph0n/hybrid-tracker/blob/728c644e0c12aaefdeb700944f25120765b010f7/docs/decisions/0002-schema-v2.md?plain=1#L36-L38)).

## Consequences

- New events come only from the live event sources: today EODI, for drone
  incidents only. If EODI stops, no source gives new events until another live
  event source enters the registry. [Record 0006](0006-news.md) says that the
  news finds most new events
  ([line 8](https://github.com/tryph0n/hybrid-tracker/blob/728c644e0c12aaefdeb700944f25120765b010f7/docs/decisions/0006-news.md?plain=1#L8)),
  so the project loses that cover.
- Record 0006 is superseded. Its general rules stay in force in
  [record 0002](0002-schema-v2.md): the inclusion rule, the state link, and no
  private individual named in a record
  ([lines 30-47](https://github.com/tryph0n/hybrid-tracker/blob/728c644e0c12aaefdeb700944f25120765b010f7/docs/decisions/0002-schema-v2.md?plain=1#L30-L47),
  [lines 110-115](https://github.com/tryph0n/hybrid-tracker/blob/728c644e0c12aaefdeb700944f25120765b010f7/docs/decisions/0002-schema-v2.md?plain=1#L110-L115)).
- The news parts of [record 0003](0003-storage.md) no longer apply: the news
  volumes in its reasons
  ([lines 13-14](https://github.com/tryph0n/hybrid-tracker/blob/728c644e0c12aaefdeb700944f25120765b010f7/docs/decisions/0003-storage.md?plain=1#L13-L14),
  [lines 140-141](https://github.com/tryph0n/hybrid-tracker/blob/728c644e0c12aaefdeb700944f25120765b010f7/docs/decisions/0003-storage.md?plain=1#L140-L141))
  and the news article metadata of the raw store
  ([line 52](https://github.com/tryph0n/hybrid-tracker/blob/728c644e0c12aaefdeb700944f25120765b010f7/docs/decisions/0003-storage.md?plain=1#L52),
  [line 74](https://github.com/tryph0n/hybrid-tracker/blob/728c644e0c12aaefdeb700944f25120765b010f7/docs/decisions/0003-storage.md?plain=1#L74)).
  Its decision stays, because its other reason stays true: the daily bot
  commits fill the git history. Its rule that article text is never stored
  ([lines 116-121](https://github.com/tryph0n/hybrid-tracker/blob/728c644e0c12aaefdeb700944f25120765b010f7/docs/decisions/0003-storage.md?plain=1#L116-L121))
  stays true.
- GDELT and the official feeds are not used. The [source register](../sources.md)
  keeps their checks.
- Review this record when the live event sources stop with no replacement, or
  when time for a daily review becomes available.
