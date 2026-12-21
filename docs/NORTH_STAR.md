# North Star

Status: Current
Owner: Krish Raja
Last verified: 2026-12-21

> By 15 February 2027, Hunter surfaces only roles that are literally the mission with a salary, and every CV and cover letter it builds clears the presentation bar on the first pass. No gate failure reaches Krish, and he would send every package unedited.

Set by Krish on 18 October 2026. It is not reached yet. It is what every session in this repository works toward.

## The number

**Roles a week that are literally the mission with a salary, each packaged to pass the presentation bar first time**: 10 by 15 February 2027, on a linear weekly ladder. Checkpoints: 25 Jan 2027: 6; 15 Feb 2027: 10.

Ruling (Krish, 2026-12-21): "Sort out absolutely everything per your recommendation." Under it, the session that asked for a new date set this one: 15 February 2027, replacing 16 November 2026, which was missed. It starts after the first batch Krish scores. A role counts as "literally the mission" when Krish scores it 7 or more out of 10, and as packaged first time when its CV and letter pass every gate on the first build. The target is unchanged.

```yaml north-star-metric
metric: "Roles a week that are literally the mission with a salary, each packaged to pass the presentation bar first time"
unit: count
direction: up
target: 10
deadline: 2027-02-15
ladder_shape: linear
source: "The Pipeline sheet and the gate results"
status: active
ladder:
  - [2027-01-04, 2]
  - [2027-01-11, 3]
  - [2027-01-18, 4]
  - [2027-01-25, 6]
  - [2027-02-01, 7]
  - [2027-02-08, 9]
  - [2027-02-15, 10]
```

Urgency (U1 to U5) is worked out every week from where the number stands against that week's target, by [the harness contract](https://github.com/krishanraja/ai-harness/blob/main/contract/north-star-metric.md). Set by Krish on 23 October 2026.

## How to use it

- Read it before any work, every session.
- Before you start, say which part of it the task moves. If the task moves nothing toward it, say so first and let Krish decide.
- Prefer the work that moves it furthest, and close each session by noting what moved.
- Only Krish changes this file. Record his ruling in the commit body as `Ruling (Krish, YYYY-MM-DD): ...`.
- When it is reached, say so and ask Krish for the next one.
