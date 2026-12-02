# 0008. No news pipeline

Status: Accepted.
Date: 2026-12-02.

## Context

Record 0006 publishes no row that a person has not approved, and in its first
stage the reviewer reads every candidate. So the pipeline needs a review by a
person every day. The maintainer cannot give the time that a daily review
queue needs. The project uses curated datasets so that it does not review the
news itself.

The event sources of the registry (`src/tracker/sources.py`) are datasets that
their authors curate. The European Observatory of Drone Incidents (EODI) is the
only live event source, and all its rows are in the domain `air`. Leiden and
EuRepoC are static. Stanford is a context table and gives no events.

The Cyber Events Database gave its permission for non-commercial use on
2 December 2026 (see [permissions](../permissions.md)). A ticket for a source
whose permission arrived can add it to the registry.

## Decision

We build no news pipeline. New events come only from the event sources of the
registry.

## Alternatives rejected

- A low daily cap on the candidates: a person still reviews each kept row every
  day (record 0006), and the candidates over the cap are dropped with no
  review.
- A language model triage: a person still approves each row before it is
  published (record 0006), so the daily review stays.
- Publish the news rows with no review: "a wrong attribution shown as a fact
  can harm a person or the credibility of the project" (record 0002).

## Consequences

- New events come only from the live event sources: today EODI, for drone
  incidents only. If EODI stops, no source gives new events until another live
  event source enters the registry. Record 0006 says that the news finds most
  new events, so the project loses that cover.
- Record 0006 is superseded. Its general rules stay in force in record 0002:
  the inclusion rule, the state link, and no private individual named in a
  record.
- The news parts of record 0003 no longer apply: the news volumes in its
  reasons and the news article metadata of the raw store. Its decision stays,
  because its other reason stays true: the daily bot commits fill the git
  history. Its rule that article text is never stored stays true.
- GDELT and the official feeds are not used. The [source register](../sources.md)
  keeps their checks.
- Review this record when the live event sources stop with no replacement, or
  when time for a daily review becomes available.
