#!/usr/bin/env bash
# Fetch pinned third-party sources and build static libraries for one target.
# Usage: scripts/deps.sh fetch | ps5 | host
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CACHE="${ROOT}/.deps/cache"
SRC="${ROOT}/.deps/src"

MBEDTLS_VER=3.6.8
MBEDTLS_URL="https://github.com/Mbed-TLS/mbedtls/releases/download/mbedtls-${MBEDTLS_VER}/mbedtls-${MBEDTLS_VER}.tar.bz2"
MBEDTLS_SHA=bc54b818e87f49c0b3281dd85d24adaede0e63b4e822e3fbd49c005a38b9595b
MHD_VER=1.0.11
MHD_URL="https://ftp.gnu.org/gnu/libmicrohttpd/libmicrohttpd-${MHD_VER}.tar.gz"
MHD_SHA=f227a044b75688e449b58ddedf0582255cc562899ff69f173a8ef76439744b4e
CJSON_VER=v1.7.19
CJSON_C_SHA=298581a04a36c0165da4b0aade235c23088cb2faa58651d720ea2f3706ed0b0d
CJSON_H_SHA=25b0145150d500498e4d209cec69c18c42cf818bffcc54690be3b895a2a16dee
CACERT_DATE=2026-12-03
CACERT_SHA=e356a5219f234da64b8589947e3a6f1ed9fc0906358c8d354d804bf3c0ff2f12

sha256() {
  if command -v sha256sum >/dev/null 2>&1; then sha256sum "$1" | cut -d' ' -f1
  else shasum -a 256 "$1" | cut -d' ' -f1; fi
}

fetch_one() {
  local url="$1" sha="$2" out="${CACHE}/$3"
  if [[ ! -f "${out}" ]]; then
    curl -fsSL --retry 3 -o "${out}.part" "${url}"
    mv "${out}.part" "${out}"
  fi
  if [[ "$(sha256 "${out}")" != "${sha}" ]]; then
    echo "error: checksum mismatch for ${out}" >&2
    rm -f "${out}"
    exit 1
  fi
}

fetch() {
  mkdir -p "${CACHE}" "${SRC}/cJSON"
  fetch_one "${MBEDTLS_URL}" "${MBEDTLS_SHA}" "mbedtls-${MBEDTLS_VER}.tar.bz2"
  fetch_one "${MHD_URL}" "${MHD_SHA}" "libmicrohttpd-${MHD_VER}.tar.gz"
  fetch_one "https://raw.githubusercontent.com/DaveGamble/cJSON/${CJSON_VER}/cJSON.c" "${CJSON_C_SHA}" cJSON.c
  fetch_one "https://raw.githubusercontent.com/DaveGamble/cJSON/${CJSON_VER}/cJSON.h" "${CJSON_H_SHA}" cJSON.h
  fetch_one "https://curl.se/ca/cacert-${CACERT_DATE}.pem" "${CACERT_SHA}" cacert.pem
  local file
  for file in cJSON.c cJSON.h; do
    cmp -s "${CACHE}/${file}" "${SRC}/cJSON/${file}" ||
      cp "${CACHE}/${file}" "${SRC}/cJSON/${file}"
  done
}

build() {
  local target="$1" prefix="${ROOT}/.deps/$1" work="${ROOT}/.deps/build/$1" host_flag=()
  local cflags="-Os -ffunction-sections -fdata-sections"

  if [[ "${target}" == ps5 ]]; then
    : "${PS5_PAYLOAD_SDK:?PS5_PAYLOAD_SDK is not set}"
    # shellcheck source=/dev/null
    source "${PS5_PAYLOAD_SDK}/toolchain/prospero.sh"
    unset DESTDIR PREFIX
    host_flag=(--host=x86_64-pc-freebsd)
    cflags+=" -fno-asynchronous-unwind-tables -fno-unwind-tables"
  else
    export CC="${HOST_CC:-cc}" AR="${HOST_AR:-ar}" RANLIB="${HOST_RANLIB:-ranlib}"
  fi

  rm -rf "${work}" "${prefix}"
  mkdir -p "${work}" "${prefix}/lib" "${prefix}/include"

  tar xjf "${CACHE}/mbedtls-${MBEDTLS_VER}.tar.bz2" -C "${work}"
  make -C "${work}/mbedtls-${MBEDTLS_VER}/library" -j4 GEN_FILES= \
    CC="${CC}" AR="${AR}" \
    CFLAGS="${cflags} -I${ROOT}/src -DMBEDTLS_USER_CONFIG_FILE='\"mbedtls_user_config.h\"'" \
    libmbedcrypto.a libmbedx509.a libmbedtls.a
  cp "${work}/mbedtls-${MBEDTLS_VER}/library/"lib*.a "${prefix}/lib/"
  cp -R "${work}/mbedtls-${MBEDTLS_VER}/include/mbedtls" "${work}/mbedtls-${MBEDTLS_VER}/include/psa" "${prefix}/include/"

  tar xzf "${CACHE}/libmicrohttpd-${MHD_VER}.tar.gz" -C "${work}"
  (
    cd "${work}/libmicrohttpd-${MHD_VER}"
    CFLAGS="${cflags}" ./configure --prefix="${prefix}" ${host_flag[@]+"${host_flag[@]}"} \
      --enable-static --disable-shared --disable-doc --disable-examples \
      --disable-curl --disable-https --disable-tools --disable-dauth \
      --disable-bauth --disable-cookie --disable-postprocessor \
      --disable-httpupgrade --disable-epoll --without-gnutls >/dev/null
    make -j4 >/dev/null
    make install DESTDIR= >/dev/null
  )
  touch "${prefix}/.stamp"
  echo "dependencies ready in ${prefix}"
}

case "${1:-}" in
  fetch) fetch ;;
  ps5|host) fetch; build "$1" ;;
  *) echo "usage: $0 fetch|ps5|host" >&2; exit 2 ;;
esac
