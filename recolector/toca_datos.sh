# Lee nombres de archivos, uno por renglón. Sale bien si alguno cambia cómo se recolectan o publican los datos.
# Quedan fuera las pruebas y la documentación: no cambian los datos.
grep -vE '^recolector/(prueba_sitio\.py|[^/]*\.md)$' | grep -qE '^(CNAME|requirements\.txt|recolector/|temas/|\.github/workflows/)'
