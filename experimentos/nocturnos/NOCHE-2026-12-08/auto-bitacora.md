# BitÃƒÂ¡cora autorrecursiva de MICELIO

DuraciÃƒÂ³n: 8.9 s Ã‚Â· Generaciones por corrida: 10 Ã‚Â· PoblaciÃƒÂ³n: 12

## DiagnÃƒÂ³stico de arquitectura
- [MEDIO] módulo que nadie importa: autorecursivo Ã¢â‚¬â€ conectar desde el motor o retirar si es código muerto
- [MEDIO] módulo que nadie importa: banco Ã¢â‚¬â€ conectar desde el motor o retirar si es código muerto
- [MEDIO] módulo que nadie importa: capacidades Ã¢â‚¬â€ conectar desde el motor o retirar si es código muerto
- [MEDIO] módulo que nadie importa: chat_manager Ã¢â‚¬â€ conectar desde el motor o retirar si es código muerto
- [MEDIO] módulo que nadie importa: continuidad Ã¢â‚¬â€ conectar desde el motor o retirar si es código muerto
- [MEDIO] módulo que nadie importa: control_server Ã¢â‚¬â€ conectar desde el motor o retirar si es código muerto
- [MEDIO] módulo que nadie importa: habitat Ã¢â‚¬â€ conectar desde el motor o retirar si es código muerto
- [MEDIO] módulo que nadie importa: llm_evolution Ã¢â‚¬â€ conectar desde el motor o retirar si es código muerto
- [MEDIO] módulo que nadie importa: local_ai_router Ã¢â‚¬â€ conectar desde el motor o retirar si es código muerto
- [MEDIO] módulo que nadie importa: real_tasks Ã¢â‚¬â€ conectar desde el motor o retirar si es código muerto
- [MEDIO] módulo que nadie importa: v5 Ã¢â‚¬â€ conectar desde el motor o retirar si es código muerto
- [BAJO] función __init__ repetida en autocoder, brain, capacidades, capacidades, capacidades, chat_manager, colony, communication, construction_manager, control_server, economy, evaluator, evolution_engine, lineage, local_ai_router, mobile_senses, providers, providers, providers, resources, role_specializer, tissue_builder Ã¢â‚¬â€ unificar en persistence/utilidades
- [BAJO] función _append repetida en communication, economy Ã¢â‚¬â€ unificar en persistence/utilidades
- [BAJO] función _atomic_write_json repetida en communication, lineage, resources Ã¢â‚¬â€ unificar en persistence/utilidades
- [BAJO] función _clamp repetida en banco, evaluator, llm_evolution, organos Ã¢â‚¬â€ unificar en persistence/utilidades
- [BAJO] función _load repetida en economy, lineage, resources Ã¢â‚¬â€ unificar en persistence/utilidades
- [BAJO] función _mutar repetida en autorecursivo, v5 Ã¢â‚¬â€ unificar en persistence/utilidades
- [BAJO] función _now repetida en colony, communication, economy, lineage, resources Ã¢â‚¬â€ unificar en persistence/utilidades
- [BAJO] función apply repetida en construction_manager, role_specializer Ã¢â‚¬â€ unificar en persistence/utilidades
- [BAJO] función available repetida en providers, providers, providers, providers, providers, resources Ã¢â‚¬â€ unificar en persistence/utilidades
- [BAJO] función choose_parent_genome repetida en colony, evolution_engine Ã¢â‚¬â€ unificar en persistence/utilidades
- [BAJO] función computar repetida en organos, organos, organos, organos Ã¢â‚¬â€ unificar en persistence/utilidades
- [BAJO] función ejecutar repetida en capacidades, organos, v5 Ã¢â‚¬â€ unificar en persistence/utilidades
- [BAJO] función mutate_genome repetida en colony, evolution_engine Ã¢â‚¬â€ unificar en persistence/utilidades
- [BAJO] función now repetida en autocoder, chat_manager, construction_manager, control_server, evolution_engine, local_ai_router, mobile_senses, role_specializer, tissue_builder Ã¢â‚¬â€ unificar en persistence/utilidades
- [BAJO] función port_open repetida en local_ai_router, mobile_senses Ã¢â‚¬â€ unificar en persistence/utilidades
- [BAJO] función public_spore_summary repetida en colony, evolution_engine Ã¢â‚¬â€ unificar en persistence/utilidades
- [BAJO] función read_json repetida en autocoder, chat_manager, construction_manager, control_server, local_ai_router, persistence, role_specializer, tissue_builder Ã¢â‚¬â€ unificar en persistence/utilidades
- [BAJO] función save repetida en communication, lineage, resources Ã¢â‚¬â€ unificar en persistence/utilidades
- [BAJO] función score_spore repetida en colony, evolution_engine Ã¢â‚¬â€ unificar en persistence/utilidades
- [BAJO] función select_population repetida en colony, evolution_engine Ã¢â‚¬â€ unificar en persistence/utilidades
- [BAJO] función summary repetida en economy, resources Ã¢â‚¬â€ unificar en persistence/utilidades
- [BAJO] función tarea repetida en banco, banco Ã¢â‚¬â€ unificar en persistence/utilidades
- [BAJO] función write_json repetida en autocoder, chat_manager, construction_manager, control_server, evolution_engine, local_ai_router, role_specializer, tissue_builder Ã¢â‚¬â€ unificar en persistence/utilidades
- [MEDIO] módulo grande: autorecursivo (527 líneas) Ã¢â‚¬â€ extraer submódulos con responsabilidad única
- [MEDIO] módulo grande: colony (838 líneas) Ã¢â‚¬â€ extraer submódulos con responsabilidad única
- [MEDIO] módulo grande: evolution_engine (461 líneas) Ã¢â‚¬â€ extraer submódulos con responsabilidad única
- [MEDIO] módulo grande: v5 (406 líneas) Ã¢â‚¬â€ extraer submódulos con responsabilidad única

## LÃƒÂ­nea base
- ConfiguraciÃƒÂ³n: `bonus_diversidad=0.0|cruce=False|elitismo=2|mutacion_base=0.1|presion=0.1|seleccion=elitista`
- Dev: 0.7681 Ã‚Â· Holdout: 0.7859 Ã‚Â· Ãƒâ€œrganos operativos: 2/3

## Variantes conservadas (2)
- Ronda 1: `bonus_diversidad=0.0|cruce=False|elitismo=2|mutacion_base=0.05|presion=0.1|seleccion=elitista` Ã‚Â· holdout 0.7859 Ã¢â€ â€™ 0.7882 (ÃŽâ€ +0.0023)
- Ronda 1: `bonus_diversidad=0.05|cruce=False|elitismo=2|mutacion_base=0.1|presion=0.35|seleccion=elitista` Ã‚Â· holdout 0.7882 Ã¢â€ â€™ 0.7965 (ÃŽâ€ +0.0083)

## Variantes revertidas (4)
- Ronda 2: `bonus_diversidad=0.05|cruce=True|elitismo=1|mutacion_base=0.1|presion=0.35|seleccion=elitista` Ã‚Â· holdout 0.7878 (ÃŽâ€ -0.0088) Ã¢â‚¬â€ no supera el margen 0.002
- Ronda 2: `bonus_diversidad=0.12|cruce=False|elitismo=2|mutacion_base=0.1|presion=0.35|seleccion=elitista` Ã‚Â· holdout 0.7965 (ÃŽâ€ +0.0000) Ã¢â‚¬â€ no supera el margen 0.002
- Ronda 3: `bonus_diversidad=0.05|cruce=False|elitismo=2|mutacion_base=0.28|presion=0.35|seleccion=elitista` Ã‚Â· holdout 0.7946 (ÃŽâ€ -0.0019) Ã¢â‚¬â€ no supera el margen 0.002
- Ronda 3: `bonus_diversidad=0.0|cruce=False|elitismo=2|mutacion_base=0.1|presion=0.35|seleccion=elitista` Ã‚Â· holdout 0.7965 (ÃŽâ€ +0.0000) Ã¢â‚¬â€ no supera el margen 0.002

## Memoria
- Variantes evaluadas o reutilizadas: 6
- Variantes reutilizadas sin re-ejecutar: 0

## ConfiguraciÃƒÂ³n vigente al cierre
`bonus_diversidad=0.05|cruce=False|elitismo=2|mutacion_base=0.1|presion=0.35|seleccion=elitista` Ã‚Â· dev 0.7616 Ã‚Â· holdout 0.7965
