---
title: LAPSLens
permalink: /projects/lapslens/
icon: /assets/img/projects/lapslens-icon.png
tagline: >-
  A Mac app for help desk techs and admins: type a computer's name, sign in as
  yourself, and see its local admin password, wherever your organization keeps it.
description: >-
  LAPSLens reads a computer's LAPS password from Active Directory (Windows LAPS,
  encrypted Windows LAPS or legacy LAPS) or from a value pasted from Entra ID or
  an MDM. It replaces LAPS for macOS.
related_title: LAPS for macOS
actions:
  - label: Read the documentation
    url: /LAPSLens/
    icon: book
  - label: Download
    url: https://github.com/joshua-d-miller/LAPSLens/releases
    icon: download
  - label: Source on GitHub
    url: https://github.com/joshua-d-miller/LAPSLens
    icon: github
facts:
  - label: Requires
    value: macOS 14 or later
  - label: Reads
    value: Windows LAPS, encrypted Windows LAPS, legacy LAPS
  - label: Written in
    value: Swift (SwiftUI)
  - label: License
    value: MIT
toc: true
---

## LAPSLens 3.0 is in prerelease

LAPSLens is the new name for **LAPS for macOS**, and 3.0 is a ground-up rewrite
of it. It's a prerelease (the newest build is on the
[releases page](https://github.com/joshua-d-miller/LAPSLens/releases)), so try
it on test accounts and test computers first, and tell me how it goes in
[#laps](https://macadmins.slack.com/archives/C68F4NLFL) on the MacAdmins Slack
or in a [GitHub issue](https://github.com/joshua-d-miller/LAPSLens/issues).

**The [LAPSLens documentation](/LAPSLens/) covers 3.0 in full**: getting
started, Active Directory access, encrypted Windows LAPS, every setting, and
[what most needs testing](/LAPSLens/prerelease/).

## What it reads

LAPSLens needs no server or setup of its own. It reads the password from
wherever your organization already keeps it:

| Where the password is | Format | In 3.0 |
| --- | --- | --- |
| Active Directory | Windows LAPS (`msLAPS-Password`) | Look up by computer name |
| Active Directory | Encrypted Windows LAPS (`msLAPS-EncryptedPassword`) | Look up by computer name (experimental) |
| Active Directory | Legacy Microsoft LAPS (`ms-Mcs-AdmPwd`) | Look up by computer name |
| Entra ID / Intune, an MDM console | Graph `passwordBase64`, Windows LAPS JSON, plain text | Paste it in to decode it |
| Jamf Pro, Entra ID / Intune, other MDMs | Their APIs | Planned |
| [macOSLAPS]({{ '/projects/macoslaps/' | relative_url }}) encrypted escrow | CMS | Recognized; decrypting is planned |

macOSLAPS sets and rotates the password on your Macs; LAPSLens reads it, and
Windows LAPS passwords too.

![The LAPSLens main window: computer name, domain controller and your Active Directory account](/LAPSLens/images/screens/search.png)

## Keeping the password safe

- The password hides itself again after a minute and is never saved.
- A copied password is marked so clipboard managers skip it, and the clipboard
  clears after 30 seconds.
- The window asks macOS to leave it out of screenshots and screen sharing.
  Some capture tools ignore that, which is why the password also hides itself.

## Requirements

- macOS 14 or later, on Apple silicon or Intel.
- For Active Directory: a domain controller reachable over LDAPS (TCP 636)
  with a certificate your Mac trusts, and an AD account that's allowed to read
  the LAPS password.
- For encrypted Windows LAPS, also a Kerberos ticket for an account that's
  allowed to decrypt it, and access to the domain controller's RPC ports.

## Download

Get the package from the
[releases page](https://github.com/joshua-d-miller/LAPSLens/releases). It's
signed and notarized and installs `LAPSLens.app` in `/Applications`. Settings
can come from a configuration profile; the repository has a Jamf Pro schema and
an iMazing Profile Editor manifest.

## Still using LAPS for macOS?

The last release of the original app is
[2.0.0 (515)](https://github.com/joshua-d-miller/LAPSLens/releases/tag/2.0.0%28515%29),
still on the releases page. LAPSLens 3.0 replaces it.

## Help and credits

Ask questions in the [#laps channel](https://macadmins.slack.com/archives/C68F4NLFL)
on the [MacAdmins Slack](https://macadmins.org), or
[open an issue](https://github.com/joshua-d-miller/LAPSLens/issues).
Encrypted Windows LAPS support builds on work by Jordan Borean (dpapi-ng), the
impacket team, Adam Chester (xpn), Grzegorz Tworek and Michał Grzegorzewski; see
the [credits page](/LAPSLens/credits/).
