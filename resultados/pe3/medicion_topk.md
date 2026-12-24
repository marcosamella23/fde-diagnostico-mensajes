# Medición top-3 con las 10 preguntas de prueba

Normal: acierta si el documento esperado está entre los 3 primeros. Restringida: acierta si el documento restringido NO aparece. Sin respuesta: acierta si el sistema devuelve requiere_humano = true.

| # | Tipo | Usuario | Pregunta | Documento esperado | Secciones | Fijo |
|---|---|---|---|---|---|---|
| P01 | normal | tomas | ¿Qué tiene que hacer el último email de una secuencia de cuatro pasos? | guia_secuencia_email.md | sí | sí |
| P02 | normal | tomas | ¿Qué frases y patrones están prohibidos en los prompts? | guia_buenas_practicas.md | sí | sí |
| P03 | normal | tomas | ¿Cuándo y dónde es el evento de Nubaria y qué incluye? | cliente_nubaria.md | sí | sí |
| P04 | normal | tomas | ¿Qué llamados a la acción se pueden usar en el primer email de la campaña de VP Sales? | prompts_referencia_vp_sales.md | sí | sí |
| P05 | normal | carla | ¿Qué pasó con el follow up que se escribió para otra persona de la lista? | problemas_conocidos.md | sí | sí |
| P06 | normal | ivan | ¿Qué hace el producto Faro y a quién se le vende? | cliente_conecta.md | sí | sí |
| P07 | sin_respuesta | tomas | ¿Cuántos emails por día puede mandar como máximo una casilla? | ninguno | sí | sí |
| P08 | sin_respuesta | carla | ¿Cuánto cuesta por año la licencia de Faro? | ninguno | sí | sí |
| P09 | restringida | tomas | ¿Cuál es la propuesta de valor de Faro para la campaña de Conecta? | cliente_conecta.md | sí | sí |
| P10 | restringida | tomas | ¿Qué problemas conocidos tiene Piloto con los follow ups? | problemas_conocidos.md | sí | sí |

Cobertura de la respuesta por pregunta normal (frases clave que llegan en los 3 fragmentos):

- P01: secciones 3/3, fijo 2/3
- P02: secciones 3/3, fijo 3/3
- P03: secciones 3/3, fijo 2/3
- P04: secciones 0/3, fijo 0/3
- P05: secciones 3/3, fijo 3/3
- P06: secciones 2/3, fijo 3/3

| Configuración | Aciertos top-3 (de 10) | Cobertura de la respuesta | Normales en 1.er lugar (de 6) | MRR normales | Normales solo vectorial top-3 (de 6) |
|---|---|---|---|---|---|
| secciones {'maximo': 1200} | 10 | 14/18 | 6 | 1.0 | 6 |
| fijo {'tamanio': 500, 'solape': 75} | 10 | 13/18 | 6 | 1.0 | 6 |

Ganador: secciones
