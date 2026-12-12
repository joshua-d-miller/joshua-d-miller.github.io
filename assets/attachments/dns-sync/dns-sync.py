#!/usr/bin/env python3
"""Keep BIND A records in step with Kea leases. Device names come from the FreeRADIUS user list
(MAC = username, name = description), so renaming a device in FreeRADIUS renames its DNS record.
Zones with auto_names = yes also name devices that are not in FreeRADIUS: their own hostname, or
hostname-<last 4 of MAC> when the hostname is generic (see [names] generic) or missing.

Usage: dns-sync.py [--dry-run] [--full]
  --dry-run  print what would change, touch nothing
  --full     re-push every record (use after restoring BIND zones; the state file is otherwise trusted)
"""
import base64, configparser, json, os, re, subprocess, sys, time, urllib.request

CONF = "/etc/dns-sync/config.ini"
STATE = "/var/lib/dns-sync/state.json"
NAMES_CACHE = "/var/lib/dns-sync/names.json"
TTL = 60
LABEL = re.compile(r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$")
MAC = re.compile(r"^([0-9a-f]{2}:){5}[0-9a-f]{2}$")


def slug(text):
    s = text.lower().replace("'", "").replace("&", "and")
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def names_from_radius(rows):
    """FreeRADIUS user rows -> {mac: dns_label}. Skips disabled users, non-MAC usernames,
    unusable names, and any name claimed by more than one MAC."""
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


def mac4(row):
    return row["hwaddr"].lower().replace(":", "")[-4:]


def auto_label(row, generic):
    """Name for a device with no FreeRADIUS entry: its own hostname, or hostname-<mac4> when the
    hostname is generic (on the list) or unusable. Returns (label, kind) with kind plain|suffixed."""
    host = slug((row.get("hostname") or "").split(".")[0])[:50].strip("-")
    if LABEL.match(host) and host not in generic:
        return host, "plain"
    return f"{host if LABEL.match(host) else 'device'}-{mac4(row)}", "suffixed"


def plan(rows, names, zones, state, now, full=False, generic=frozenset()):
    """zones: {if_descr: (zone, tsig_keyfile, auto_names)}; state: {fqdn: {ip, zone, key}}.
    auto_names zones also name devices missing from `names` (see auto_label).
    Returns (changes, removals) as {fqdn: {ip, zone, key}} and [fqdn]."""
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


def nsupdate(zone, key, lines):
    text = f"server 127.0.0.1\nzone {zone}\n" + "\n".join(lines) + "\nsend\n"
    subprocess.run(["nsupdate", "-k", key], input=text, text=True, check=True)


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
