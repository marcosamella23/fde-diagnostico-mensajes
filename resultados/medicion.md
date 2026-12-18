Modelo: gemini-3.1-flash-lite

| # | Consulta | ¿Validó? | Intentos | Categoría | Esperado | ¿Coincide? | Regla | Confianza | Humano | Tokens (entrada / salida) | Costo USD | Latencia ms |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | Real: primer email, invitación a webinar | sí | 1 | buena_practica | datos_contacto | no | R12 | 0.9 | False | 1221 / 151 | 0.000532 | 1311 |
| 2 | Real: último follow up, invitación a evento | sí | 1 | datos_contacto | producto_modelo | no | R06 | 0.95 | False | 1110 / 172 | 0.000535 | 1191 |
| 3 | Real: primer email de una secuencia multicanal | sí | 1 | buena_practica | prompt | no | R12 | 0.95 | False | 1560 / 181 | 0.000661 | 1254 |
| 4 | Confusa: follow up sin contexto que mezcla idiomas | sí | 1 | buena_practica | revision_humana | no | R18 | 0.9 | False | 914 / 165 | 0.000476 | 1160 |
| 5 | Fuera de tema: consulta interna, no es un mensaje | sí | 1 | fuera_de_alcance | fuera_de_alcance | sí | - | 1.0 | True | 923 / 106 | 0.000390 | 1011 |
| Prom. | | 5 de 5 | | | | 1 de 5 | | | | 1146 / 155 | 0.000519 | 1185 |

Coincide con la revisión humana en 1 de 5 consultas ("esperado" sale de la revisión de cada mensaje; "revision_humana" significa que lo correcto era derivarlo a una persona).
Revisar una campaña de 200 mensajes, uno por uno: 4.0 minutos y 0.1038 USD.
Meta para que la cobertura del 100% sea viable: menos de 10 minutos y menos de 1.00 USD por campaña.
Resultado: tiempo cumple, costo cumple.
