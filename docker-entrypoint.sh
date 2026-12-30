#!/bin/sh
set -eu

case "${H27_TOR_ENABLED:-false}" in
  1|true|TRUE|yes|YES|on|ON) TOR_ENABLED=1 ;;
  *) TOR_ENABLED=0 ;;
esac

if [ "$TOR_ENABLED" = "1" ]; then
  if command -v tor >/dev/null 2>&1; then
    mkdir -p /tmp/h27-tor
    chown debian-tor:debian-tor /tmp/h27-tor 2>/dev/null || true
    chmod 700 /tmp/h27-tor
    cat > /tmp/h27-torrc <<'TORRC'
User debian-tor
DataDirectory /tmp/h27-tor
SocksPort 127.0.0.1:19050
ClientOnly 1
AvoidDiskWrites 1
SafeSocks 1
Log notice stdout
TORRC
    echo "H27: iniciando cliente Tor local (SOCKS5 solo en loopback)"
    tor -f /tmp/h27-torrc --RunAsDaemon 0 &
  else
    echo "H27: Tor habilitado pero el binario tor no está instalado; búsqueda normal continúa."
  fi
else
  echo "H27: Tor deshabilitado; búsqueda convencional sin cambios."
fi

exec uvicorn main:app --host 0.0.0.0 --port "${PORT:-10000}"
