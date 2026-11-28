#!/bin/sh
# Creates a SELF-SIGNED certificate for local trials only (browsers will warn). Use real certificates in production.
set -e
dir="$(dirname "$0")/certs"; mkdir -p "$dir"
openssl req -x509 -newkey rsa:2048 -nodes -days 30 -subj "/CN=localhost" -addext "subjectAltName=DNS:localhost" \
  -keyout "$dir/privkey.pem" -out "$dir/fullchain.pem"
echo "Wrote $dir/fullchain.pem and privkey.pem (valid 30 days)"
