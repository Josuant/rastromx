#!/usr/bin/env bash
# Suma a los datos de main lo que recolectó la rama diaria ($1), archivo por archivo.
# Si main cambió un archivo después de esa corrida, se queda el de main: así no se pierde lo que se fusionó.
# Lo que falte se vuelve a leer de la fuente.
set -euo pipefail
rama=$1
comm -z -23 \
  <(git diff -z --no-renames --name-only --diff-filter=d "$rama^" "$rama" -- datos | sort -z) \
  <(git diff -z --no-renames --name-only "$rama^" HEAD -- datos | sort -z) \
  | xargs -0 -r git checkout "$rama" --
