# BitÃƒÂ¡cora autorrecursiva de MICELIO

DuraciÃƒÂ³n: 15.4 s Ã‚Â· Generaciones por corrida: 10 Ã‚Â· PoblaciÃƒÂ³n: 16

## DiagnÃƒÂ³stico de arquitectura
- [MEDIO] módulo que nadie importa: autorecursivo Ã¢â‚¬â€ conectar desde el motor o retirar si es código muerto
- [MEDIO] módulo que nadie importa: chat_manager Ã¢â‚¬â€ conectar desde el motor o retirar si es código muerto
- [MEDIO] módulo que nadie importa: control_server Ã¢â‚¬â€ conectar desde el motor o retirar si es código muerto
- [MEDIO] módulo que nadie importa: llm_evolution Ã¢â‚¬â€ conectar desde el motor o retirar si es código muerto
- [MEDIO] módulo que nadie importa: local_ai_router Ã¢â‚¬â€ conectar desde el motor o retirar si es código muerto
- [MEDIO] módulo que nadie importa: real_tasks Ã¢â‚¬â€ conectar desde el motor o retirar si es código muerto
- [BAJO] función __init__ repetida en autocoder, brain, chat_manager, colony, communication, construction_manager, control_server, economy, evaluator, evolution_engine, lineage, local_ai_router, mobile_senses, providers, providers, providers, resources, role_specializer, tissue_builder Ã¢â‚¬â€ unificar en persistence/utilidades
- [BAJO] función _append repetida en communication, economy Ã¢â‚¬â€ unificar en persistence/utilidades
- [BAJO] función _atomic_write_json repetida en communication, lineage, resources Ã¢â‚¬â€ unificar en persistence/utilidades
- [BAJO] función _clamp repetida en evaluator, llm_evolution, organos Ã¢â‚¬â€ unificar en persistence/utilidades
- [BAJO] función _load repetida en economy, lineage, resources Ã¢â‚¬â€ unificar en persistence/utilidades
- [BAJO] función _now repetida en colony, communication, economy, lineage, resources Ã¢â‚¬â€ unificar en persistence/utilidades
- [BAJO] función apply repetida en construction_manager, role_specializer Ã¢â‚¬â€ unificar en persistence/utilidades
- [BAJO] función available repetida en providers, providers, providers, providers, providers, resources Ã¢â‚¬â€ unificar en persistence/utilidades
- [BAJO] función choose_parent_genome repetida en colony, evolution_engine Ã¢â‚¬â€ unificar en persistence/utilidades
- [BAJO] función computar repetida en organos, organos, organos, organos Ã¢â‚¬â€ unificar en persistence/utilidades
- [BAJO] función mutate_genome repetida en colony, evolution_engine Ã¢â‚¬â€ unificar en persistence/utilidades
- [BAJO] función now repetida en autocoder, chat_manager, construction_manager, control_server, evolution_engine, local_ai_router, mobile_senses, role_specializer, tissue_builder Ã¢â‚¬â€ unificar en persistence/utilidades
- [BAJO] función port_open repetida en local_ai_router, mobile_senses Ã¢â‚¬â€ unificar en persistence/utilidades
- [BAJO] función public_spore_summary repetida en colony, evolution_engine Ã¢â‚¬â€ unificar en persistence/utilidades
- [BAJO] función read_json repetida en autocoder, chat_manager, construction_manager, control_server, local_ai_router, persistence, role_specializer, tissue_builder Ã¢â‚¬â€ unificar en persistence/utilidades
- [BAJO] función save repetida en communication, lineage, resources Ã¢â‚¬â€ unificar en persistence/utilidades
- [BAJO] función score_spore repetida en colony, evolution_engine Ã¢â‚¬â€ unificar en persistence/utilidades
- [BAJO] función select_population repetida en colony, evolution_engine Ã¢â‚¬â€ unificar en persistence/utilidades
- [BAJO] función summary repetida en economy, resources Ã¢â‚¬â€ unificar en persistence/utilidades
- [BAJO] función write_json repetida en autocoder, chat_manager, construction_manager, control_server, evolution_engine, local_ai_router, role_specializer, tissue_builder Ã¢â‚¬â€ unificar en persistence/utilidades
- [MEDIO] módulo grande: autorecursivo (527 líneas) Ã¢â‚¬â€ extraer submódulos con responsabilidad única
- [MEDIO] módulo grande: colony (838 líneas) Ã¢â‚¬â€ extraer submódulos con responsabilidad única
- [MEDIO] módulo grande: evolution_engine (461 líneas) Ã¢â‚¬â€ extraer submódulos con responsabilidad única

## LÃƒÂ­nea base
- ConfiguraciÃƒÂ³n: `bonus_diversidad=0.0|cruce=False|elitismo=2|mutacion_base=0.1|presion=0.1|seleccion=elitista`
- Dev: 0.7628 Ã‚Â· Holdout: 0.7862 Ã‚Â· Ãƒâ€œrganos operativos: 2/3

## Variantes conservadas (2)
- Ronda 1: `bonus_diversidad=0.0|cruce=False|elitismo=2|mutacion_base=0.05|presion=0.1|seleccion=elitista` Ã‚Â· holdout 0.7862 Ã¢â€ â€™ 0.7883 (ÃŽâ€ +0.0021)
- Ronda 2: `bonus_diversidad=0.0|cruce=True|elitismo=1|mutacion_base=0.05|presion=0.1|seleccion=elitista` Ã‚Â· holdout 0.7883 Ã¢â€ â€™ 0.8007 (ÃŽâ€ +0.0124)

## Variantes revertidas (8)
- Ronda 1: `bonus_diversidad=0.05|cruce=False|elitismo=2|mutacion_base=0.1|presion=0.35|seleccion=elitista` Ã‚Â· holdout 0.7799 (ÃŽâ€ -0.0084) Ã¢â‚¬â€ no supera el margen 0.002
- Ronda 2: `bonus_diversidad=0.12|cruce=False|elitismo=2|mutacion_base=0.05|presion=0.1|seleccion=elitista` Ã‚Â· holdout 0.7705 (ÃŽâ€ -0.0302) Ã¢â‚¬â€ no supera el margen 0.002
- Ronda 3: `bonus_diversidad=0.0|cruce=True|elitismo=1|mutacion_base=0.28|presion=0.1|seleccion=elitista` Ã‚Â· holdout 0.7901 (ÃŽâ€ -0.0106) Ã¢â‚¬â€ no supera el margen 0.002
- Ronda 3: `bonus_diversidad=0.05|cruce=True|elitismo=1|mutacion_base=0.05|presion=0.1|seleccion=elitista` Ã‚Â· holdout 0.7935 (ÃŽâ€ -0.0072) Ã¢â‚¬â€ no supera el margen 0.002
- Ronda 4: `bonus_diversidad=0.12|cruce=True|elitismo=1|mutacion_base=0.05|presion=0.1|seleccion=elitista` Ã‚Â· holdout 0.8007 (ÃŽâ€ +0.0000) Ã¢â‚¬â€ no supera el margen 0.002
- Ronda 4: `bonus_diversidad=0.0|cruce=False|elitismo=1|mutacion_base=0.05|presion=0.1|seleccion=elitista` Ã‚Â· holdout 0.7687 (ÃŽâ€ -0.0320) Ã¢â‚¬â€ no supera el margen 0.002
- Ronda 5: `bonus_diversidad=0.0|cruce=True|elitismo=1|mutacion_base=0.1|presion=0.1|seleccion=elitista` Ã‚Â· holdout 0.7622 (ÃŽâ€ -0.0385) Ã¢â‚¬â€ no supera el margen 0.002
- Ronda 5: `bonus_diversidad=0.05|cruce=True|elitismo=1|mutacion_base=0.05|presion=0.1|seleccion=elitista` Ã‚Â· holdout 0.7935 (ÃŽâ€ -0.0072) Ã¢â‚¬â€ no supera el margen 0.002

## Memoria
- Variantes evaluadas o reutilizadas: 10
- Variantes reutilizadas sin re-ejecutar: 1

## ConfiguraciÃƒÂ³n vigente al cierre
`bonus_diversidad=0.0|cruce=True|elitismo=1|mutacion_base=0.05|presion=0.1|seleccion=elitista` Ã‚Â· dev 0.7830 Ã‚Â· holdout 0.8007
