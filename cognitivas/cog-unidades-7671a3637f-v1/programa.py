def resolver(entrada):
    tokens = entrada.split()
    try:
        a_index = tokens.index('a')
    except ValueError:
        return ""
    if a_index + 1 >= len(tokens):
        return ""
    dest_unit = tokens[a_index + 1]
    src_tokens = tokens[:a_index]
    
    length_factors = {'mm': 0.001, 'cm': 0.01, 'm': 1.0, 'km': 1000.0}
    time_factors = {'s': 1.0, 'min': 60.0, 'h': 3600.0}
    
    total_base = 0.0
    for i in range(0, len(src_tokens), 2):
        if i + 1 >= len(src_tokens):
            break
        num_str = src_tokens[i]
        unit = src_tokens[i + 1]
        try:
            value = float(num_str)
        except ValueError:
            continue
        if unit in length_factors:
            total_base += value * length_factors[unit]
        elif unit in time_factors:
            total_base += value * time_factors[unit]
    
    if dest_unit in length_factors:
        result = total_base / length_factors[dest_unit]
    elif dest_unit in time_factors:
        result = total_base / time_factors[dest_unit]
    else:
        result = 0.0
    
    s = f"{result:.3f}"
    if '.' in s:
        s = s.rstrip('0').rstrip('.')
    return s