---
title: munki-promote
permalink: /projects/munki-promote/
icon: /assets/img/projects/munki-promote-icon.png
tagline: >-
  Moves Munki items from one catalog to the next once they've gone unchanged
  for a set number of days, so new software reaches a few Macs first and
  everyone else later.
description: >-
  munki-promote promotes Munki pkginfo items between catalogs on a schedule,
  through rings such as testing, ring1 and production, from cron, launchd or
  CI, with a summary posted to Teams or Slack.
related_title: Munki Automatically
actions:
  - label: Read the documentation
    url: /munki-promote/
    icon: book
  - label: Source on GitHub
    url: https://github.com/joshua-d-miller/munki-promote
    icon: github
facts:
  - label: Requires
    value: Python 3.7 or later, Munki's makecatalogs
  - label: Runs from
    value: cron, launchd, Jenkins, GitHub Actions, GitLab
  - label: Written in
    value: Python (standard library only)
  - label: License
    value: MIT
toc: true
---

## What it does

You list the items to promote, the catalog they move from, the catalog they
move to, and how many days they wait. Each run, munki-promote moves every item
that has gone unchanged that long, then rebuilds the catalogs with
`makecatalogs`. Chain groups to make rings: `testing` to `ring1` after 2 days,
then `ring1` to `production` after 5 more.

- **One step per run.** Promoting an item starts its clock again, so it always
  waits its full time in each ring.
- **Works where your repo is:** a mounted share, the Munki server itself, or a
  git repository, where an item's age comes from its last commit.
- **Fits in CI.** `--dry-run` shows what would move, and any failure makes the
  run exit with `1`, so the job turns red.
- **Tells you what happened** in Teams or Slack, problems included.

**The [munki-promote documentation](/munki-promote/) covers it in full**:
getting started, every setting, scheduling and CI, git-backed repos and
notifications.

## Version 2.0

munki-promote started at Penn State in 2014. Version 2.0 brings it up to date:
CI support with examples for Jenkins, GitHub Actions and GitLab, git-backed
repos, Slack notifications alongside Teams, and a test suite that runs against
Munki's real `makecatalogs`.

## Help and credits

Ask questions on the [MacAdmins Slack](https://macadmins.org), or
[open an issue](https://github.com/joshua-d-miller/munki-promote/issues).
Thanks to everyone who has contributed; see the
[credits page](/munki-promote/credits/).
