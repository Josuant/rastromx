#!/usr/bin/env bash
# Fusiona el pull request diario ($NUMERO) si es un día normal, y comprueba que el sitio público ya tiene esos datos.
# $1: carpeta de propuesta.py. Si algo no está bien, falla: GitHub avisa por correo y el pull request queda abierto.
set -euo pipefail
alto() { echo "::error::$1"; exit 1; }
[ "$ABRE" = success ] || alto "El sitio no abrió bien con los datos nuevos. El pull request $NUMERO queda abierto."
[ -f "$1/normal.txt" ] || alto "El pull request $NUMERO espera tu revisión: su descripción dice por qué."

# «sha»: solo lo que se acaba de revisar. GitHub tarda unos segundos en saber si se puede fusionar
for i in 1 2 3 4 5 6; do
  gh api -X PUT "repos/$REPO/pulls/$NUMERO/merge" -f merge_method=merge -f sha="$(git rev-parse HEAD)" --jq .message && break
  [ "$i" -lt 6 ] || alto "No se pudo fusionar el pull request $NUMERO. Queda abierto y mañana se intenta de nuevo."
  sleep "${PAUSA:-10}"
done

SITIO=${SITIO:-https://${REPO%%/*}.github.io/${REPO##*/}/}
publicado() { curl -sfL "${SITIO}datos.js?r=$RANDOM" | cmp -s - datos.js; }
espera() { for _ in $(seq "$1"); do publicado && return; sleep "${PAUSA:-10}"; done; return 1; }
espera 24 && { echo "Publicado."; exit 0; }
# Según GitHub, lo que fusiona un flujo no siempre publica el sitio: se pide de forma expresa
gh api -X POST "repos/$REPO/pages/builds" --jq .status || true
espera 48 && { echo "Publicado."; exit 0; }
alto "El pull request $NUMERO se fusionó, pero el sitio público sigue sin los datos nuevos."
