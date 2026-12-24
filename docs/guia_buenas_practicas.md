---
titulo: Guía de buenas prácticas de email en Piloto
cliente: todos
roles: sdr, team_lead, producto
---

# Guía de buenas prácticas de email en Piloto

Guía de consulta para los SDRs que arman campañas de email con Piloto, el módulo de campañas de Brújula AI. Los créditos de Piloto y el volumen de email son limitados: el objetivo no es meter todos los prospects en Piloto, es priorizar los contactos donde la personalización realmente mejora el outreach.

## 1. Empezar por la estrategia de campaña

Antes de tocar nada en Piloto hay que definir el trigger o criterio de segmentación: asistencia a un evento, una iniciativa relevante de la empresa, un desafío de industria, adopción de tecnología, un rol o función específica, una señal de intención de compra u otra razón clara para el contacto.

También hay que definir la propuesta de valor de la campaña (por qué escribimos, por qué le debería importar a esta audiencia, qué problema u oportunidad traemos a la conversación) e identificar los títulos prioritarios y los niveles de seniority.

Regla: no arrancar con una lista grande y genérica para después intentar personalizarla. La campaña ya tiene que tener una razón clara para cada segmento.

## 2. Armar y calificar la lista

Paso 1, filtrar por perfil de cliente ideal y título. Priorizar los títulos más relevantes y excluir los de menor prioridad salvo que haya una razón específica, por ejemplo un evento.

Paso 2, enriquecer la información de LinkedIn: titular, sección About, rol actual, experiencia previa relevante, certificaciones y actividad reciente. Lo que decide no es que haya datos, es si hay información útil que sostenga naturalmente la propuesta de valor.

Paso 3, evaluar la actividad de LinkedIn con una sola pregunta: ¿hay suficiente información para escribir algo significativamente distinto para esta persona? Si la respuesta es sí, va a Piloto. Si hay poca información útil, va a secuencias manuales en lugar de gastar créditos forzando la personalización.

Regla que ordena todo: la mala personalización es peor que la personalización liviana. Un email relevante basado en el rol es mejor que referenciar un post, una certificación o un cambio de carrera que no vienen al caso.

## 3. Canal y prioridad de cada contacto

Piloto se reserva para contactos con título relevante y datos fuertes de personalización, empezando por las cuentas de mayor tamaño. Los contactos con buen título pero datos débiles van a secuencias manuales: pueden ser buenos contactos, pero no justifican el costo extra de personalizar. LinkedIn se usa con contactos activos en esa red; los de actividad limitada y seniority medio quedan en general para campañas de evento.

## 4. Cargar un mensaje de referencia antes del prompt

Antes de generar versiones personalizadas, cargar un mensaje ya aprobado para la campaña con el botón de mensaje de referencia. Le da a Piloto una base clara de mensaje central, propuesta de valor, estructura, tono, llamado a la acción y nivel de detalle. Si distintos segmentos tienen mensajes distintos, se carga un mensaje de referencia por segmento.

El humano define el mensaje de la campaña. Piloto escala la personalización.

## 5. Reglas para escribir el prompt

Prompts por segmento y no un prompt genérico para audiencias muy distintas. Estas son las 18 reglas de la guía, con su código.

### R01 Definir quién escribe
Empresa, rol, experiencia relevante y relación con el tema. Eso fija qué tan técnico, formal o comercial suena el email.

### R02 Un solo objetivo por mensaje
Empezar una conversación, generar interés, compartir una observación, ofrecer un recurso, invitar a un evento, chequear si algo es prioridad o agendar. Nunca objetivos que compiten entre sí.

### R03 Definir la audiencia
Seniority, función, industria y tipo de responsabilidades. Un CIO, un Head of AI, un VP de Operaciones y un Engineering Manager no reciben el mismo razonamiento.

### R04 Decir qué datos del contacto se pueden usar
Rol actual, responsabilidades, About, actividad reciente, información de la empresa, experiencia previa relevante, certificaciones y contexto de industria. Evita que el modelo ignore lo útil o se enganche con detalles irrelevantes.

### R05 Regla de frescura
No referenciar posts ni actividad de más de cinco meses. La actividad vieja hace que un buen email se sienta automatizado o mal investigado.

### R06 No inventar
El modelo nunca inventa ni asume responsabilidades, proyectos, logros, tecnologías, iniciativas, opiniones, prioridades ni desafíos de negocio. Toda afirmación personalizada tiene que estar sostenida por los datos del contacto.

### R07 Personalizar es explicar la relevancia
La instrucción es usar la información del contacto para explicar por qué el tema puede ser relevante para él, no resumir su perfil de LinkedIn. Evitar "I noticed your extensive experience leading AI initiatives"; preferir "Given your focus on AI governance, I thought you might have an interesting perspective on". La personalización crea una razón para la conversación, no prueba que lo investigamos.

### R08 Estrategia de respaldo
Si no hay una oportunidad de personalización individual significativa, usar el rol, las responsabilidades, la empresa o el contexto de industria. Nunca forzar: un email más liviano pero relevante gana.

### R09 Una sola idea central
Una observación o idea simple por email. Que la personalización no mande cada email en una dirección distinta.

### R10 Orden del mensaje
Primero la relevancia para el contacto, después la observación o el problema, después el contexto o el valor y al final el llamado a la acción. El contacto y su problema son los protagonistas.

### R11 Cómo se presenta la empresa
Mencionar la empresa solo cuando da contexto natural de por qué quien escribe está pensando en el tema. Nunca un párrafo de pitch tipo "At [empresa], we help enterprise organizations". Preferir "We've been seeing similar challenges with teams trying to move these systems into production".

### R12 Un solo llamado a la acción
Pregunta abierta, chequeo de prioridad, chequeo de interés, oferta de un recurso, invitación a un evento o pedido de reunión. Un llamado a la acción y una pregunta como máximo. Evitar combinaciones como "Is this something you're working on, and would you be open to a quick call next week?".

### R13 Estructura y largo
Cantidad máxima de palabras y de párrafos, largo del asunto, links, saludo y firma. Ejemplo: de 90 a 110 palabras, tres párrafos cortos, asunto de 3 a 5 palabras sin lenguaje promocional, saludo siempre en el primer paso ("Hi [Name]", "Hey [Name]" o solo "[Name]"), sin firma escrita por el modelo porque Piloto la agrega sola y sin links antes del paso 2. Variar la estructura entre contactos en vez de repetir la misma fórmula.

### R14 Tono definido en positivo
"No suenes vendedor" es subjetivo. Especificar: conversacional, curioso, de par a par, levemente informal, vocabulario simple, oraciones cortas, seguro pero no promocional. Prueba: ¿dirías esta oración en voz alta frente al contacto?

### R15 Incluir ejemplos negativos
Si Piloto repite algo que no gusta, meter el patrón directo en el prompt, con la razón y la alternativa preferida. Los ejemplos funcionan mejor que otra instrucción abstracta.

### R16 Lista de patrones prohibidos
"I noticed that", "Your impressive background", "Given your extensive experience", "At [empresa], we", "In today's rapidly evolving", "I'd love to connect", "Would you be open to a quick 15-minute call?", cumplidos genéricos, resúmenes del perfil de LinkedIn, familiaridad falsa y exceso de buzzwords. El objetivo es evitar las estructuras reconocibles del outbound hecho con IA.

### R17 Permiso para personalizar menos
Decirle al modelo que si la información de LinkedIn no crea una conexión significativa con el tema de la campaña, no la use. Un mensaje relevante basado en el rol es preferible a la personalización forzada.

### R18 Control final antes de devolver
Antes de devolver el email, el modelo verifica en silencio: ¿toda afirmación personalizada está sostenida por los datos?, ¿hay una razón clara de por qué esta persona recibió el email?, ¿hay una sola idea y una sola pregunta?, ¿algún párrafo suena a pitch?, ¿este email podría haberse mandado igual a 100 personas? Si algo falla, lo corrige.

## 6. Preview antes de lanzar

Nunca cargar la campaña entera y lanzarla de una. Empezar con 5 a 10 contactos de perfiles distintos: alguien con actividad fuerte, alguien con solo About, alguien con buen rol pero poca actividad, alguien con un post reciente relevante y alguien con pocos datos.

En cada preview revisar la personalización (¿es relevante?, ¿la conexión es lógica o forzada?, ¿resume el perfil?), la calidad (¿es conciso?, ¿suena conversacional?, ¿hay una sola pregunta?, ¿el llamado a la acción corresponde a este paso?), la lógica de la secuencia (¿el email agrega algo nuevo?, ¿repite información de emails anteriores?) y los links.

## 7. Iterar el prompt

Si los primeros previews no salen bien de forma consistente, se cambia el prompt antes de sumar más contactos. No arreglar cinco emails a mano dejando el prompt intacto. La pregunta correcta es qué instrucción falta que causó ese error. Si resume perfiles, reforzar la regla contra resúmenes; si escribe pitches, reforzar la regla de cómo se presenta la empresa; si hace varias preguntas, volver "exactamente una pregunta" un requisito estricto.

Las mejoras de prompt resuelven patrones, no ejemplos individuales.

## 8. QA final antes de lanzar

Previsualizar al menos cinco contactos de nuevo después de los últimos cambios. Confirmar personalización relevante, afirmaciones correctas, nada inventado, estructura consistente, tono humano, llamado a la acción correcto, follow ups con sentido en la secuencia, links solo donde corresponde y firmas no duplicadas.

## 9. Checklist de lanzamiento

Campaña en estado Scheduled, casilla de envío correcta y conectada, zona horaria correcta, días y horarios de envío, límites diarios de email, demoras entre follow ups, links en los pasos correctos, lista correcta cargada y ningún contacto de prueba adentro de la campaña.

## 10. Auditar después del lanzamiento

Revisar la salud de la campaña (que siga en Scheduled, que los emails salgan a tiempo, que la casilla siga conectada), la calidad de los mensajes enviados, con atención a los perfiles con pocos datos, y las respuestas: qué pudo haber contribuido y qué patrones se repiten en varias respuestas.

## Principio de fondo

Piloto tiene que ayudar a personalizar el razonamiento detrás del outreach, no solo las palabras. El destinatario tiene que entender rápido por qué lo contactamos, por qué es relevante para su rol y por qué puede valer la pena la conversación.
