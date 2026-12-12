def resolver(entrada):
    entrada = entrada.strip().lower()
    
    meses = {
        'enero': '01', 'febrero': '02', 'marzo': '03', 'abril': '04',
        'mayo': '05', 'junio': '06', 'julio': '07', 'agosto': '08',
        'septiembre': '09', 'octubre': '10', 'noviembre': '11', 'diciembre': '12'
    }
    
    match_texto = re.match(r'^(\d{1,2})\s+de\s+([a-z]+)\s+del?\s+(\d{4})$', entrada)
    if match_texto:
        dia, mes_nombre, anio = match_texto.groups()
        if mes_nombre in meses:
            return f"{anio}-{meses[mes_nombre]}-{int(dia):02d}"

    match_iso = re.match(r'^(\d{4})-(\d{2})-(\d{2})$', entrada)
    if match_iso:
        return entrada

    match_num = re.match(r'^(\d{1,2})[\/\.-](\d{1,2})[\/\.-](\d{4})$', entrada)
    if match_num:
        dia, mes, anio = match_num.groups()
        return f"{anio}-{int(mes):02d}-{int(dia):02d}"

    return entrada