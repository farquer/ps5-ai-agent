#!/bin/sh
# Generate one console identity and one paired browser identity, offline.
set -eu
if [ "$#" -ne 2 ]; then echo "Usage: $0 IPV4 NEW_OUTPUT_DIRECTORY" >&2; exit 2; fi
ip=$(python3 -c 'import ipaddress,sys; print(ipaddress.IPv4Address(sys.argv[1]))' "$1")
umask 077
mkdir -- "$2"
cd -- "$2"
mkdir lan browser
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
openssl pkcs12 -export -name 'PS5 AI Agent paired browser' -inkey "$work/client.key" \
  -in "$work/client.pem" -certfile "$work/client-ca.pem" -out browser/client.p12
cp "$work/server.key" lan/server-key.pem
cp "$work/server.pem" lan/server.pem
cp "$work/client-ca.pem" lan/clients-ca.pem
cp "$work/server-ca.pem" browser/server-ca.pem
printf '%s\n' "$ip" > lan/address
