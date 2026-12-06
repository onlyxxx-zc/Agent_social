#!/bin/sh
set -eu

export DISPLAY="${DISPLAY:-:99}"

display_number="${DISPLAY##*:}"
display_number="${display_number%%.*}"
display_lock="/tmp/.X${display_number}-lock"
display_socket="/tmp/.X11-unix/X${display_number}"

# Docker can preserve /tmp when a container restarts. Remove only an X lock
# whose owning process is gone or is no longer an Xvfb process.
if [ -f "$display_lock" ]; then
  old_pid="$(tr -cd '0-9' < "$display_lock")"
  old_cmdline=""
  if [ -n "$old_pid" ] && [ -r "/proc/$old_pid/cmdline" ]; then
    old_cmdline="$(tr '\000' ' ' < "/proc/$old_pid/cmdline")"
  fi
  case "$old_cmdline" in
    *Xvfb*) ;;
    *) rm -f "$display_lock" "$display_socket" ;;
  esac
fi

if [ ! -S "$display_socket" ]; then
  Xvfb "$DISPLAY" -screen 0 1360x980x24 -nolisten tcp -ac >/tmp/xvfb.log 2>&1 &
  xvfb_pid=$!
  for _ in $(seq 1 50); do
    [ -S "$display_socket" ] && break
    if ! kill -0 "$xvfb_pid" 2>/dev/null; then
      cat /tmp/xvfb.log >&2
      exit 1
    fi
    sleep 0.1
  done
  if [ ! -S "$display_socket" ]; then
    cat /tmp/xvfb.log >&2
    exit 1
  fi
fi

sleep 0.2
x11vnc -display "$DISPLAY" -nopw -forever -shared -noxdamage -listen 127.0.0.1 -rfbport 5900 >/tmp/x11vnc.log 2>&1 &
websockify 6080 127.0.0.1:5900 >/tmp/websockify.log 2>&1 &

exec "$@"
