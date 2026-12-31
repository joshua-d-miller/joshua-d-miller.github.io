---
title: "Bringing Meross HomeKit Devices Back After a Factory Reset, Automatically"
date: 2026-12-31T15:00:00-05:00
img: HomeKit.png
tags:
  - Homelab
  - Home Assistant
  - HomeKit
  - Python
---
A lot of the lights, plugs and switches in my house are Meross HomeKit devices. Home Assistant is the hub: it pairs
with each device over HomeKit and controls it locally, so my kids can control things from their own dashboards. Home
Assistant's HomeKit Bridge then shows the same devices in Apple Home, and that's where our automations live. They're
mostly timers.

That setup works well until a device gets factory reset. Then it breaks in three places.

## Why a reset breaks everything

A reset Meross device forgets its Wi-Fi and its HomeKit pairing. It also comes back with a **new HomeKit pairing
ID**, and that ID is part of every ID Home Assistant builds for the device.

1. **Home Assistant** sees a brand-new device. The old entry is dead, and the new one gets new entity IDs, so the
   kids' buttons point at nothing.
2. **The HomeKit Bridge** stores each accessory's ID under the entity's unique ID. The unique ID changed, so the
   bridge hands out a new accessory ID.
3. **Apple Home** sees that new ID as a new accessory, with no name and no room, and the timers were attached to the
   old one.

Fixing that by hand means joining the device's setup hotspot, giving it the Wi-Fi password, finding the setup code,
pairing it again, renaming the entities, setting the area and rebuilding the Apple Home timers. For one device that's
annoying. For a house full of them it was enough to make me automate it.

## What we built

[`hk-provision`](https://github.com/joshua-d-miller/homelab/tree/main/homekit) is a Python service that runs on a
small host with a Wi-Fi radio. It keeps a vault of my devices: the last four hex digits of each MAC, its HomeKit
setup code and a label such as `Basement | Office Lights`. When a device is reset, it:

1. **Spots the setup hotspot.** A reset device broadcasts `Meross_SW_xxxx` (plugs and switches), `Meross_SL_xxxx`
   (lights) or `Meross_MG_xxxx` (garage opener). The service only acts if the MAC starts with a Meross prefix and its
   last four digits match both the hotspot name and a device in the vault, so a neighbour's device is never touched.
2. **Gives it the IoT Wi-Fi.** Older firmware takes the settings in one plain request. Newer 7.x firmware wants an
   encrypted setup channel first (an ECDHE key exchange), and the script does that too, following the open-source
   [Meross](https://github.com/bytespider/Meross) tool.
3. **Pairs it with Home Assistant again.** It removes the dead entry and pairs the device with its setup code from
   the vault, through Home Assistant's API.
4. **Puts the old names back.** It restores the saved entity IDs, device name and area, so the kids' dashboards keep
   working without any edits.

Each device takes about 30 seconds. I don't have to do anything; I can watch it in `journalctl` if I want to.

## Keeping Apple Home from noticing

Step 4 fixes Home Assistant, but Apple Home would still see a new accessory. The fix came from reading Home
Assistant's source. When the HomeKit Bridge can't find an accessory ID under an entity's unique ID, it looks it up by
**entity ID** next. `hk-provision` restores the entity IDs, so `hk-provision pin` moves each device's stored
accessory ID from the unique ID to the entity ID. The ID itself never changes, so after a reset Apple Home sees the
same accessory, in the same room, with the same timers.

The bridge's storage file lives inside Home Assistant, so a small script installed in HA does that edit. HA calls it
through a `shell_command`, and it copies the file to a backup before changing it.

## A few things we learned

- **CodeQL flags the MD5.** The Meross protocol uses MD5 to sign requests and to build the key that encrypts the
  Wi-Fi password. Swapping it for SHA-256 would quiet the scanner and break every re-provision, because the device
  computes the same MD5 on its side. Those alerts are dismissed as "Won't fix".
- **Firmware updates need another route.** The devices never touch the Meross cloud, so nothing updates them. The
  [Meross LAN](https://github.com/krahabb/meross_lan) integration can show firmware status locally, so the
  provisioner can add each device there too and hide everything except the firmware entity.
- **Don't reload the HomeKit Bridge.** In testing, a reload once left every accessory "No Response" until Home
  Assistant restarted. A reset never needs one.

## Try it

The code, setup steps and troubleshooting notes are in the
[homekit folder of my homelab repo](https://github.com/joshua-d-miller/homelab/tree/main/homekit). You'll need a
host with a Wi-Fi radio the devices' hotspots can reach, Home Assistant with the HomeKit Device integration, and each
device's eight-digit setup code. Save those codes now, before you need them.

---

*Apple, HomeKit, Apple Home and the HomeKit logo are trademarks of Apple Inc. Meross is a trademark of Meross
Technology. This post and `hk-provision` aren't affiliated with or endorsed by Apple or Meross. The HomeKit logo
used here comes from [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Apple_HomeKit_logo.svg).*
