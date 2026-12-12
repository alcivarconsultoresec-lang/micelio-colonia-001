# Estado vivo de MICELIO

Esta rama la escribe el workflow `Colonia núcleo`. No editar a mano.

- `estado.json.gz` — estado de la colonia (comprimido).
- `historial.jsonl.gz` — últimas generaciones, append-only.
- `index.html` — observatorio generado desde ese estado.
- `resumen.json` — resumen legible de la última corrida.

La rama se reescribe con un único commit por corrida (amend) para que el
repositorio no crezca con el tiempo.
