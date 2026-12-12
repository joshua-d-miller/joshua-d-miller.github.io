---
title: "Naming Every Device on the Network: Kea Leases to BIND DNS, with FreeRADIUS as the Source of Names"
date: 2026-12-11T22:50:59-05:00
img: DNS.png
tags:
  - Homelab
  - Proxmox
  - OPNsense
  - DNS
  - Python
---
My firewall runs OPNsense with Kea for DHCP. Kea itself can send DNS updates (DDNS), but OPNsense doesn't really
offer it: there's no DDNS setup for Kea in OPNsense, so devices that get an address from Kea don't get a DNS name.
So I built a small DNS server of my own, BIND in a Proxmox container, and a script that fills it in from the Kea
leases.

Naming each device after the hostname it reports wouldn't have worked anyway. Every iPhone calls itself `iPhone`,
every iPad calls itself `iPad`, and every Kasa smart plug in the house calls itself `HS103`. Only one device can
own `iphone.home.lan`, so the records would keep flipping between devices or go stale.

I already keep a list of every device I know about in FreeRADIUS, the MAC address as the username and a friendly
name like "Josh's iPhone" as the description. So I wrote a small script that uses *that* list as the source of
names and keeps BIND in step with the Kea leases.

**Download:** [dns-sync.py]({{ '/assets/attachments/dns-sync/dns-sync.py' | relative_url }}) ·
[config.ini.example]({{ '/assets/attachments/dns-sync/config.ini.example' | relative_url }})

## What it does

Each run, the script reads the current leases from Kea and the user list from FreeRADIUS, both through the
OPNsense API. It then works out which A records BIND should have and sends only the differences with
`nsupdate`, signed with a TSIG key.

- **Devices in FreeRADIUS** get the name from their description, made DNS-safe: "Josh's iPhone" becomes
  `joshs-iphone`. Rename the device in FreeRADIUS and its DNS record follows on the next run.
- **Devices not in FreeRADIUS** are named only on zones where you turn on `auto_names`. They get their own
  hostname, unless it's on your *generic* list (`iphone`, `ipad`, `hs103`, ...) or it's missing. Then the
  last four hex digits of the MAC are added: `iphone-3f9a`, `ipad-07c2`, `hs103-5d1e`, `device-1b2c`.
- **Two devices reporting the same hostname** both get the MAC suffix, so neither steals the other's record.
- **Reservations always get a record**. Dynamic leases get one only while they're active and unexpired, and the
  record is removed once the lease is gone.

Here's what a run on my IoT network looks like:

```text
set    iphone-3f9a.iot.example.lan -> 10.0.0.5
set    ipad-07c2.iot.example.lan -> 10.0.0.6
set    hs103-5d1e.iot.example.lan -> 10.0.0.7
set    hs103-8b40.iot.example.lan -> 10.0.0.8
set    thermostat.iot.example.lan -> 10.0.0.11
remove old.iot.example.lan
```

## Built not to delete things by mistake

A DNS sync that wipes your zone because the firewall had a bad moment is worse than no sync at all. So:

- If the OPNsense API returns fewer rows than it says it has, the script stops before changing anything.
- If FreeRADIUS can't be reached, it uses the last list of names it saved instead of removing every named record.
- It remembers what it last pushed in `/var/lib/dns-sync/state.json`, so each run sends only what changed.
  After restoring BIND zones from a backup, run it once with `--full` to push every record again.
- `--dry-run` prints what it would change without touching anything.

## Building the DNS server

The DNS server is a small Debian container (LXC) on Proxmox: one core, 256 MB of memory and a 2 GB disk is
plenty for BIND on a home network. Run this on the Proxmox host, with your own values in the first few lines.
It uses the newest Debian template you've downloaded (if you have none, run `pveam update`, then
`pveam download local` with a `debian-…-standard` name from `pveam available`).

```bash
GW=192.168.1.1        # your router (OPNsense)
IP=192.168.1.53/24    # the DNS server's address
BRIDGE=vmbr0          # the bridge your LAN is on
STORAGE=local-lvm     # where the container's disk goes

CT=$(pvesh get /cluster/nextid)
pct create $CT $(pveam list local | awk '/debian-.*-standard/{print $1}' | tail -1) \
  --hostname dns --cores 1 --memory 256 --swap 0 --rootfs $STORAGE:2 \
  --unprivileged 1 --onboot 1 --nameserver $GW \
  --net0 name=eth0,bridge=$BRIDGE,ip=$IP,gw=$GW \
  && pct start $CT && pct enter $CT
```

The container has no root password, so its console in the Proxmox web interface would stop at a login prompt
you can't get past. Like the [Proxmox VE community scripts](https://community-scripts.github.io/ProxmoxVE/) do,
you can have the console log you in as root on its own. Run this inside the container (the `pct enter` above
puts you there):

```bash
mkdir -p /etc/systemd/system/container-getty@1.service.d
cat > /etc/systemd/system/container-getty@1.service.d/override.conf <<'EOF'
[Service]
ExecStart=
ExecStart=-/sbin/agetty --autologin root --noclear --keep-baud tty%I 115200,38400,9600 $TERM
EOF
systemctl daemon-reload && systemctl restart container-getty@1.service
```

This only changes the console, which only Proxmox admins can open (and they can already `pct enter` as root).
Logins over the network still need a password or a key.

Then install BIND, the DNS tools and Python:

```bash
apt update && apt install -y bind9 bind9-dnsutils python3
```

## Setting it up

You'll need Python 3 (standard library only) and `nsupdate` (in `bind9-dnsutils` on Debian and Ubuntu) on the BIND
server.

1. In OPNsense, create a user with API access to Kea leases and to the FreeRADIUS users, and generate an API key for it.
2. Create a TSIG key for each zone and allow it to update that zone in BIND (`update-policy` or `allow-update`).
3. Copy the script to `/usr/local/bin/dns-sync.py` and make it executable.
4. Copy the example config to `/etc/dns-sync/config.ini`, fill it in, and `chmod 600` it, since it holds your
   API secret. Each `[zone:...]` section is named after the Kea interface's description as OPNsense shows it.
5. Try it with `dns-sync.py --dry-run`, then run it on a schedule. A cron entry every minute works well:

```text
* * * * * root /usr/local/bin/dns-sync.py
```

```ini
# /etc/dns-sync/config.ini  (chmod 600: it holds your OPNsense API secret)

[opnsense]
url = https://opnsense.example.lan
key = YOUR_OPNSENSE_API_KEY
secret = YOUR_OPNSENSE_API_SECRET

[names]
# Hostnames too common to be a name on their own. Devices that report one of these
# get the last 4 hex digits of their MAC added, e.g. iphone-3f9a, ipad-07c2, hs103-5d1e.
generic = iphone, ipad, android, hs103, localhost, unknown

# One section per Kea interface: [zone:<interface description as OPNsense shows it>]
[zone:LAN]
zone = home.example.lan
tsig_key = /etc/dns-sync/home.key
# no: only devices you named in FreeRADIUS get a record
auto_names = no

[zone:IoT]
zone = iot.example.lan
tsig_key = /etc/dns-sync/iot.key
# yes: unnamed devices get their own hostname (or hostname-<mac4> when generic)
auto_names = yes
```

## The script

{% raw %}
```python
#!/usr/bin/env python3
"""
===============================================================================
 Homelab | DNS sync | dns-sync.py
===============================================================================
 Version:   1.0.0
 Author:    Joshua D. Miller, Claude
 Created:   2026-12-11
 Updated:   2026-12-11

 Purpose:
     Keeps BIND's A records in step with the Kea DHCP leases on OPNsense.
     Each device is named from the FreeRADIUS user list (the MAC address is
     the username, the friendly name is the description), so renaming a
     device in FreeRADIUS renames its DNS record on the next run.

     Zones with auto_names = yes also name devices that aren't in
     FreeRADIUS: their own hostname, or hostname-<last 4 of the MAC> when
     the hostname is generic (iPhone, iPad, HS103, ... see [names] generic
     in the config) or missing. Two devices reporting the same hostname
     both get the suffix, so neither takes the other's record.

 Usage:
     dns-sync.py              push what changed since the last run
     dns-sync.py --dry-run    print what would change, touch nothing
     dns-sync.py --full       push every record again (after restoring
                              BIND's zones from a backup; otherwise the
                              state file is trusted)

 How it fits:
     Runs on the BIND server, on a schedule (cron or a systemd timer).
     Reads /etc/dns-sync/config.ini (OPNsense API key, one [zone:...]
     section per Kea interface) and keeps what it last pushed in
     /var/lib/dns-sync/. Needs Python 3 and nsupdate; nothing else.

 Known limitations:
     IPv4 A records only. A FreeRADIUS name that matches another device's
     own hostname in the same zone isn't caught: one record wins.
===============================================================================
 CHANGELOG
===============================================================================
 Version   Date         Author    Description
 -------   ----------   -------   --------------------------------------------
 1.0.0     2026-12-11   joshua    New file.
                        claude
===============================================================================
"""

import base64, configparser, json, os, re, subprocess, sys, time, urllib.request

# ::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::: #
### ------------ ###
### | Settings | ###
### ------------ ###
### Where the config and the saved state live, how long the records are     ###
### cached for (TTL, in seconds), and what a DNS name and a MAC address     ###
### look like.                                                              ###
CONF = "/etc/dns-sync/config.ini"
STATE = "/var/lib/dns-sync/state.json"
NAMES_CACHE = "/var/lib/dns-sync/names.json"
TTL = 60
LABEL = re.compile(r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$")
MAC = re.compile(r"^([0-9a-f]{2}:){5}[0-9a-f]{2}$")


# ::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::: #
### ---------------------- ###
### | Text to a DNS name | ###
### ---------------------- ###
### Lower case, apostrophes dropped, "&" spelled out, and anything else     ###
### that isn't a letter or digit becomes a dash: "Josh's iPhone" becomes    ###
### joshs-iphone.                                                           ###
def slug(text):
    s = text.lower().replace("'", "").replace("&", "and")
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


# ::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::: #
### ------------------------- ###
### | Names from FreeRADIUS | ###
### ------------------------- ###
### Turns the FreeRADIUS user rows into {mac: name}. Skips disabled users,  ###
### usernames that aren't MAC addresses, descriptions that make no usable   ###
### name, and any name claimed by more than one MAC.                        ###
def names_from_radius(rows):
    names, claims = {}, {}
    for r in rows:
        mac = str(r.get("username", "")).strip().lower()
        label = slug(str(r.get("description", "")))
        if str(r.get("enabled")) not in ("1", "true", "True") or not MAC.match(mac):
            continue
        if not LABEL.match(label):
            print(f"skip {mac}: description {r.get('description')!r} makes no usable name", file=sys.stderr)
            continue
        names[mac] = label
        claims.setdefault(label, []).append(mac)
    for label, macs in claims.items():
        if len(macs) > 1:
            print(f"skip duplicate name {label}: {macs}", file=sys.stderr)
            for m in macs:
                del names[m]
    return names


# ::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::: #
### ----------------------------- ###
### | Names for everything else | ###
### ----------------------------- ###
### For a device with no FreeRADIUS entry: its own hostname, or             ###
### hostname-<last 4 of the MAC> when the hostname is on the generic list   ###
### or unusable. auto_label returns the name and whether it's plain or      ###
### already suffixed.                                                       ###
def mac4(row):
    return row["hwaddr"].lower().replace(":", "")[-4:]


def auto_label(row, generic):
    host = slug((row.get("hostname") or "").split(".")[0])[:50].strip("-")
    if LABEL.match(host) and host not in generic:
        return host, "plain"
    return f"{host if LABEL.match(host) else 'device'}-{mac4(row)}", "suffixed"


# ::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::: #
### --------------------------- ###
### | Working out the changes | ###
### --------------------------- ###
### Which records each zone should have, compared with what was pushed last ###
### time. Reservations always count; dynamic leases only while they're      ###
### active and unexpired. zones is {interface: (zone, tsig_keyfile,         ###
### auto_names)} and state is {fqdn: {ip, zone, key}}. Returns the records  ###
### to set and the names to remove.                                         ###
def plan(rows, names, zones, state, now, full=False, generic=frozenset()):
    entries = []  # (label, kind, row, zone)
    for r in rows:
        zone = zones.get(r.get("if_descr"))
        mac = (r.get("hwaddr") or "").lower()
        if not zone or not MAC.match(mac):
            continue
        # reservations always count; dynamic leases only while active and unexpired
        if r.get("lease_type") != "static" and (r.get("state") != 0 or r.get("expire", 0) < now):
            continue
        if mac in names:
            entries.append((names[mac], "radius", r, zone))
        elif zone[2]:
            entries.append((*auto_label(r, generic), r, zone))
    owners = {}  # (label, zone) -> set of MACs claiming it
    for label, _, r, zone in entries:
        owners.setdefault((label, zone[0]), set()).add(r["hwaddr"].lower())
    want = {}
    for label, kind, r, zone in entries:
        if kind == "plain" and len(owners[(label, zone[0])]) > 1:  # two devices, one hostname: suffix both
            label = f"{label}-{mac4(r)}"
        want[f"{label}.{zone[0]}"] = {"ip": r["address"], "zone": zone[0], "key": zone[1]}
    changes = {f: v for f, v in want.items() if full or state.get(f, {}).get("ip") != v["ip"]}
    removals = [f for f in state if f not in want]
    return changes, removals


# ::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::: #
### ----------------------- ###
### | Talking to OPNsense | ###
### ----------------------- ###
### Reads a list from the OPNsense API. Stops if the answer is partial, so  ###
### a bad moment on the firewall never deletes records. If FreeRADIUS can't ###
### be read, the last names that were saved are used instead.               ###
def opn_get(c, path):
    tok = base64.b64encode(f"{c['opnsense']['key']}:{c['opnsense']['secret']}".encode()).decode()
    req = urllib.request.Request(c["opnsense"]["url"] + path, headers={"Authorization": "Basic " + tok})
    with urllib.request.urlopen(req, timeout=20) as r:
        data = json.JSONDecoder().raw_decode(r.read().decode())[0]  # ignore anything after the first JSON document
    rows = data["rows"]
    if data.get("total") != len(rows):  # never delete records on a partial answer
        sys.exit(f"partial answer from {path}: total={data.get('total')} rows={len(rows)}")
    return rows


def load_names(c):
    try:
        names = names_from_radius(opn_get(c, "/api/freeradius/user/searchUser?current=1&rowCount=5000"))
        os.makedirs(os.path.dirname(NAMES_CACHE), exist_ok=True)
        json.dump(names, open(NAMES_CACHE, "w"))
        return names
    except Exception as e:  # RADIUS list unavailable: keep last known names rather than deleting records
        if not os.path.exists(NAMES_CACHE):
            sys.exit(f"cannot read FreeRADIUS users and no cache: {e}")
        print(f"warning: using cached names ({e})", file=sys.stderr)
        return json.load(open(NAMES_CACHE))


# ::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::: #
### ------------------- ###
### | Talking to BIND | ###
### ------------------- ###
### Sends one zone's changes to the local BIND server with nsupdate, signed ###
### with that zone's TSIG key.                                              ###
def nsupdate(zone, key, lines):
    text = f"server 127.0.0.1\nzone {zone}\n" + "\n".join(lines) + "\nsend\n"
    subprocess.run(["nsupdate", "-k", key], input=text, text=True, check=True)


# ::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::: #
### -------------- ###
### | Running it | ###
### -------------- ###
### Reads the config, works out the changes, prints them, and (unless       ###
### --dry-run) sends them to BIND and saves what was pushed.                ###
def main():
    dry, full = "--dry-run" in sys.argv, "--full" in sys.argv
    c = configparser.ConfigParser()
    c.read(CONF)
    zones = {s[5:]: (c[s]["zone"], c[s]["tsig_key"], c[s].getboolean("auto_names", fallback=False))
             for s in c.sections() if s.startswith("zone:")}
    generic = {slug(g) for g in c.get("names", "generic", fallback="").split(",") if g.strip()}
    state = json.load(open(STATE)) if os.path.exists(STATE) else {}
    leases = opn_get(c, "/api/kea/leases4/search")
    changes, removals = plan(leases, load_names(c), zones, state, time.time(), full, generic)

    by_zone = {}  # (zone, key) -> nsupdate lines
    for f, v in changes.items():
        by_zone.setdefault((v["zone"], v["key"]), []).extend(
            [f"update delete {f} A", f"update add {f} {TTL} A {v['ip']}"])
        print(f"set    {f} -> {v['ip']}")
    for f in removals:
        by_zone.setdefault((state[f]["zone"], state[f]["key"]), []).append(f"update delete {f} A")
        print(f"remove {f}")
    if dry or not by_zone:
        return
    for (zone, key), lines in by_zone.items():
        nsupdate(zone, key, lines)
    state.update(changes)
    for f in removals:
        state.pop(f, None)
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    json.dump(state, open(STATE, "w"), indent=1)


if __name__ == "__main__":
    main()
```
{% endraw %}
