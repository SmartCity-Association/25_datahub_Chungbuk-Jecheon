#!/bin/sh
set -eu
key=${KAKAO_JAVASCRIPT_KEY:-}
case "$key" in
  *[!A-Za-z0-9_-]*) echo 'Invalid Kakao JavaScript key' >&2; exit 1 ;;
esac
printf 'window.__CB_PORTAL_CONFIG__ = {kakaoJavascriptKey:"%s"};\n' "$key" > /usr/share/nginx/html/runtime-config.js
