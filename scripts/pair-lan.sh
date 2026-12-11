#!/bin/sh
# Generate one console identity and one paired browser identity, offline.
set -eu
if [ "$#" -ne 2 ]; then echo "Usage: $0 IPV4 NEW_OUTPUT_DIRECTORY" >&2; exit 2; fi
ip=$(python3 -c '
import ipaddress, sys
ip = ipaddress.IPv4Address(sys.argv[1])
if ip.is_unspecified or ip.is_loopback or ip.is_multicast or ip.is_reserved:
    sys.exit("Enter the console LAN IPv4 address.")
print(ip)
' "$1")
if [ -e "$2" ]; then echo "Choose a new output directory." >&2; exit 2; fi
umask 077
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
for role in server client; do
  openssl req -x509 -newkey rsa:2048 -nodes -days 730 -subj "/CN=PS5 AI Agent $role CA" \
    -addext "basicConstraints=critical,CA:TRUE,pathlen:0" -addext "keyUsage=critical,keyCertSign,cRLSign" \
    -keyout "$work/$role-ca.key" -out "$work/$role-ca.pem"
  openssl req -new -newkey rsa:2048 -nodes -subj "/CN=PS5 AI Agent $role" \
    -keyout "$work/$role.key" -out "$work/$role.csr"
  {
    echo 'basicConstraints=critical,CA:FALSE'
    echo 'keyUsage=critical,digitalSignature,keyEncipherment'
    echo "extendedKeyUsage=${role}Auth"
    if [ "$role" = server ]; then echo "subjectAltName=IP:$ip"; fi
  } > "$work/$role.ext"
  openssl x509 -req -days 365 -in "$work/$role.csr" -CA "$work/$role-ca.pem" \
    -CAkey "$work/$role-ca.key" -CAcreateserial -extfile "$work/$role.ext" -out "$work/$role.pem"
done
openssl verify -purpose sslserver -verify_ip "$ip" -CAfile "$work/server-ca.pem" "$work/server.pem"
openssl verify -purpose sslclient -CAfile "$work/client-ca.pem" "$work/client.pem"
openssl x509 -in "$work/server-ca.pem" -outform DER -out "$work/server-ca.cer"
# Let OpenSSL prompt privately. Publish files only once the identity is protected.
openssl pkcs12 -export -name 'PS5 AI Agent paired browser' -inkey "$work/client.key" \
  -in "$work/client.pem" -certfile "$work/client-ca.pem" -out "$work/client.p12"
if openssl pkcs12 -in "$work/client.p12" -noout -passin pass: >/dev/null 2>&1; then
  echo "A non-empty export password is required for client.p12." >&2
  exit 1
fi
mkdir -- "$2"
mkdir -- "$2/lan" "$2/browser"
cp "$work/server.key" "$2/lan/server-key.pem"
cp "$work/server.pem" "$2/lan/server.pem"
cp "$work/client-ca.pem" "$2/lan/clients-ca.pem"
cp "$work/server-ca.pem" "$work/server-ca.cer" "$work/client.p12" "$2/browser/"
printf '%s\n' "$ip" > "$2/lan/address"
# Explicitly opt into mutual TLS. The default console requires no setup.
printf 'https\n' > "$2/lan/https"
printf 'Paired URL: https://%s:3010/\n' "$ip"
openssl x509 -in "$work/server-ca.pem" -noout -fingerprint -sha256
