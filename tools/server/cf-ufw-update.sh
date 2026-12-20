#!/usr/bin/env bash
# Keep ufw's "cloudflare" rules (80,443/tcp) in step with Cloudflare's published ranges.
#
# Since 2026-12-20 activitycontext.work accepts 80/443 only from Cloudflare (the open
# 'Apache Full' rule was removed). If Cloudflare adds a range and ufw doesn't, visitors
# routed through it get timeouts; if it retires one, a stale allow lingers. This syncs
# the rules tagged "cloudflare", and nothing else.
#
# Safe when trusted rather than read:
#   * refuses to act on a failed, empty, short or malformed fetch (a bad fetch must never
#     delete the rules that keep the sites reachable);
#   * adds new ranges BEFORE deleting retired ones;
#   * touches only rules commented "cloudflare"; SSH and everything else are left alone;
#   * --dry-run prints the plan and changes nothing.
#
# Usage: sudo cf-ufw-update.sh [--dry-run]
set -euo pipefail
# Runs as root: fix PATH and the working directory, and run Python isolated (-I), so nothing in
# the caller's directory or environment can be imported or executed. (Automated review, 2026-12-20.)
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
cd /
DRY=0; [[ "${1:-}" == "--dry-run" ]] && DRY=1
TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT

curl -fsS --max-time 20 https://www.cloudflare.com/ips-v4 -o "$TMP/v4"
curl -fsS --max-time 20 https://www.cloudflare.com/ips-v6 -o "$TMP/v6"

# Validate: every line a CIDR of the right family, and plausible counts.
python3 -I - "$TMP/v4" "$TMP/v6" > "$TMP/want" <<'EOF'
import ipaddress, sys
out = []
for path, fam, minimum in ((sys.argv[1], 4, 10), (sys.argv[2], 6, 4)):
    nets = [l.strip() for l in open(path) if l.strip()]
    if len(nets) < minimum:
        sys.exit(f"refusing: only {len(nets)} IPv{fam} ranges fetched (expected >= {minimum})")
    for n in nets:
        net = ipaddress.ip_network(n)          # raises on anything malformed
        if net.version != fam:
            sys.exit(f"refusing: {n} is not IPv{fam}")
        out.append(str(net))
print("\n".join(sorted(set(out))))
EOF

# Current cloudflare-tagged sources, from ufw's own rule list.
# (IPv4 rows put the source in column 3, IPv6 rows in column 4, after "(v6)"; match the
# CIDR itself, not a column. Found by this script's own dry run, 2026-12-20.)
ufw status | awk '/# cloudflare/ && /80,443\/tcp/ {for (i = 1; i <= NF; i++) if ($i ~ /^[0-9a-fA-F:.]+\/[0-9]+$/) print $i}' | sort -u > "$TMP/have"

ADD=$(comm -13 "$TMP/have" "$TMP/want"); DEL=$(comm -23 "$TMP/have" "$TMP/want")
echo "cloudflare ranges: want $(wc -l < "$TMP/want"), have $(wc -l < "$TMP/have"), add $(echo -n "$ADD" | grep -c . || true), remove $(echo -n "$DEL" | grep -c . || true)"
[[ -z "$ADD$DEL" ]] && { echo "in sync; nothing to do"; exit 0; }
for n in $ADD; do echo "  add    $n"; (( DRY )) || ufw allow proto tcp from "$n" to any port 80,443 comment cloudflare >/dev/null; done
for n in $DEL; do echo "  remove $n"; (( DRY )) || ufw delete allow proto tcp from "$n" to any port 80,443 >/dev/null; done
(( DRY )) && echo "(dry run: nothing changed)" || echo "done"
