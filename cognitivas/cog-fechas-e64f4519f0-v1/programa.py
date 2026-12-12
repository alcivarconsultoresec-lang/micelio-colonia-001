import re
from datetime import datetime

def resolver(entrada):
    s = entrada.strip()
    meses = {
        'enero': 1, 'febrero': 2, 'marzo': 3, 'abril': 4,
        'mayo': 5, 'junio': 6, 'julio': 7, 'agosto': 8,
        'septiembre': 9, 'octubre': 10, 'noviembre': 11, 'diciembre': 12
    }
    m = re.match(r'^(\d{1,2})\s+de\s+([a-záéíóú]+)\s+(?:de|del)\s+(\d{4})$', s, re.IGNORECASE)
    if m:
        d = int(m.group(1))
        mes = meses[m.group(2).lower()]
        y = int(m.group(3))
        return f"{y:04d}-{mes:02d}-{d:02d}"
    m = re.match(r'^(\d{4})-(\d{1,2})-(\d{1,2})$', s)
    if m:
        y, mes, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        return f"{y:04d}-{mes:02d}-{d:02d}"
    m = re.match(r'^(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})$', s)
    if m:
        d, mes, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        return f"{y:04d}-{mes:02d}-{d:02d}"
    return None