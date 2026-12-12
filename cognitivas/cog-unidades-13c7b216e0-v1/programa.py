def resolver(entrada):
    import re
    entrada = entrada.strip()
    partes = entrada.split()
    idx_a = partes.index('a')
    origen = partes[:idx_a]
    destino = partes[idx_a+1]
    
    longitudes = {'mm': 0.001, 'cm': 0.01, 'm': 1.0, 'km': 1000.0}
    tiempos = {'s': 1.0, 'min': 60.0, 'h': 3600.0}
    
    def a_base(valor, unidad):
        if unidad in longitudes:
            return valor * longitudes[unidad]
        else:
            return valor * tiempos[unidad]
    
    total_base = 0.0
    i = 0
    while i < len(origen):
        num = float(origen[i])
        uni = origen[i+1]
        total_base += a_base(num, uni)
        i += 2
    
    if destino in longitudes:
        resultado = total_base / longitudes[destino]
    else:
        resultado = total_base / tiempos[destino]
    
    resultado = round(resultado, 3)
    if resultado == int(resultado):
        return str(int(resultado))
    return str(resultado)