#!/usr/bin/env bash
# Push, build and run Bela projects from this folder.
# Source of truth is ./projects/<name>; the board's copy in /root/Bela/projects/<name> is overwritten on push.
set -euo pipefail

HOST="${BELA_HOST:-bela}"            # ssh alias from ~/.ssh/config (root@192.168.7.2)
REMOTE="/root/Bela"
ROOT="$(cd "$(dirname "$0")" && pwd)"
PROJECTS="$ROOT/projects"

usage() {
	cat <<EOF
Usage: ./bela.sh <command> [project] [options]

  new <name>             create projects/<name> from the empty template
  push <name>            copy projects/<name> to the board
  build <name>           push, then compile on the board
  run <name> [secs]      push, build and run in the foreground, streaming output.
                         Ctrl-C stops it; with [secs] it stops itself after that long
  start <name>           push, build and run in the background (keeps running after you disconnect)
  stop                   stop whatever is running on the board
  logs                   attach to the background program's output (detach: ctrl-a ctrl-d)
  pull <name>            copy the board's version back here (e.g. after editing in the web IDE)
  fetch                  copy new recordings from the board's /root/recordings to ./recordings
  list                   list projects on the board
  status                 check the board is reachable
  ide                    open the web IDE
  ssh                    open a shell on the board
EOF
}

need_project() {
	[ -n "${1:-}" ] || { usage; exit 1; }
	[ -d "$PROJECTS/$1" ] || { echo "No such project: projects/$1" >&2; exit 1; }
}

check_board() {
	ssh -o ConnectTimeout=4 "$HOST" true 2>/dev/null && return
	# A board reboot leaves the shared ssh connection (ControlMaster) dead; drop it and retry once
	ssh -O exit "$HOST" 2>/dev/null || true
	ssh -o ConnectTimeout=4 "$HOST" true 2>/dev/null || {
		echo "Can't reach the Bela at $HOST. Is it plugged in and finished booting (~45s)?" >&2
		exit 1
	}
}

push() {
	check_board
	# The board has no RTC battery, so its clock resets on boot; keep it in step with the Mac
	ssh "$HOST" "date -s @$(date +%s) >/dev/null"
	rsync -a --delete --exclude build --exclude "$1" --exclude .DS_Store \
		"$PROJECTS/$1/" "$HOST:$REMOTE/projects/$1/"
	echo "pushed projects/$1"
}

build() {
	push "$1"
	ssh "$HOST" "make --no-print-directory -C $REMOTE PROJECT='$1'"
}

# Command-line options from the project's settings.json, assembled the same way the web IDE does
cl_args() {
	local f="$PROJECTS/$1/settings.json"
	[ -f "$f" ] || return 0
	python3 - "$f" <<'EOF'
import json, sys
args = json.load(open(sys.argv[1])).get("CLArgs", {})
out = []
for k, v in args.items():
    v = str(v)
    if k == "user":
        out.append(v)
    elif k.startswith("--"):
        if v == "1":
            out.append(k)
    elif k.startswith("-") and v != "":
        out.append(k + v)
print(" ".join(x for x in out if x))
EOF
}

cmd="${1:-}"; shift || true
case "$cmd" in
	new)
		[ -n "${1:-}" ] || { usage; exit 1; }
		[ ! -e "$PROJECTS/$1" ] || { echo "projects/$1 already exists" >&2; exit 1; }
		mkdir -p "$PROJECTS/$1"
		cp "$ROOT/templates/render.cpp" "$PROJECTS/$1/render.cpp"
		echo "created projects/$1"
		;;
	push)   need_project "${1:-}"; push "$1" ;;
	build)  need_project "${1:-}"; build "$1" ;;
	run)
		need_project "${1:-}"; build "$1"
		CL="$(cl_args "$1")"
		if [ -n "${2:-}" ]; then
			ssh "$HOST" "timeout -s INT $2 make --no-print-directory -C $REMOTE PROJECT='$1' CL='$CL' run" || true
		else
			ssh -t "$HOST" "make --no-print-directory -C $REMOTE PROJECT='$1' CL='$CL' run"
		fi
		;;
	start)
		need_project "${1:-}"; build "$1"
		ssh "$HOST" "make --no-print-directory -C $REMOTE PROJECT='$1' CL='$(cl_args "$1")' runscreen"
		;;
	stop)   check_board; ssh "$HOST" "make --no-print-directory -C $REMOTE stop" ;;
	logs)   check_board; ssh -t "$HOST" "make --no-print-directory -C $REMOTE connect" ;;
	pull)
		[ -n "${1:-}" ] || { usage; exit 1; }
		check_board
		mkdir -p "$PROJECTS/$1"
		rsync -a --exclude build --exclude "$1" "$HOST:$REMOTE/projects/$1/" "$PROJECTS/$1/"
		echo "pulled projects/$1 (review with: git diff)"
		;;
	fetch)
		check_board
		mkdir -p "$ROOT/recordings"
		rsync -a --ignore-existing --out-format='%n' "$HOST:/root/recordings/" "$ROOT/recordings/"
		echo "recordings are in ./recordings"
		;;
	list)   check_board; ssh "$HOST" "ls $REMOTE/projects" ;;
	status) check_board; echo "Bela reachable at $HOST"; ssh "$HOST" "uptime" ;;
	ide)    open "http://192.168.7.2" ;;
	ssh)    ssh "$HOST" ;;
	*)      usage ;;
esac
