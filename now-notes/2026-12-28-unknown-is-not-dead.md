# 2026-12-28: a refusal or an outage is unknown, never dead

Status: done on a branch, not merged. Each change has an offline test, and 24 deliberate breaks in the code were each caught.

- A posting is closed only by a 404, a 410 or a page that loaded properly and says so. A refusal, a rate limit, an outage or a bot check leaves it waiting. Before this, any refusal from Ashby or Workday recorded a live posting as dead.
- A job board that does not answer a probe is no longer remembered as "this company has no board" for a week.
- A job board system that fails on more than half of its boards, and the a16z jobs newsletter, are now named as failed sources, so the watchdog can tell Krish.
- A venture firm's company list that was cut short is marked partial and asked again at the next run.
- A company's site that refuses hunter is asked once, under hunter's own name, and marked unread. The retry that posed as a Chrome browser is gone, so some companies may lose a description until their own postings give one.
- When nobody can say what Apify has cost this month, no paid run starts. An actor's build can be pinned in system_config as `hunter_apify_builds`; nothing is pinned by this change.
- The newsletter feed answers 403 to GitHub's machines and answered 200 to the same honest request from another machine on 28 December. Nothing in this repository fixes that without a disguise. Way out: Krish says whether it should be read from another machine or dropped.

Next: merge the branch, then read the next batch's summary for "FAILED SOURCE" and "learned boards not read".
North Star check (2026-12-28): holds.
