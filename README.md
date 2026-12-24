# fde-diagnostico-mensajes

Motor que revisa mensajes de prospección generados por IA y diagnostica por qué uno salió mal: qué tipo de causa es, qué regla de la guía de buenas prácticas rompe, la evidencia y el cambio concreto para el prompt de la campaña. Cada diagnóstico sale validado contra un contrato de datos, con sus tokens, su costo en USD y su latencia.

Proyecto del curso Forward Deployed Engineer (Coderhouse). Es un caso real: para cumplir con las políticas de confidencialidad de la empresa, los nombres de la empresa (Brújula AI), sus productos, sus clientes y las personas son seudónimos, y los mensajes están anonimizados.

## Cómo correrlo desde un clon limpio

Requisitos: Python 3.9 o más nuevo (probado con 3.9 y 3.13).

```bash
git clone https://github.com/marcosamella23/fde-diagnostico-mensajes.git
cd fde-diagnostico-mensajes
python3 -m venv .venv
source .venv/bin/activate          # en Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # completá GEMINI_API_KEY (o usá PROVEEDOR=simulado)
```

Diagnosticar un mensaje:

```bash
python src/motor.py                  # el primer mensaje de datos/consultas.json
python src/motor.py --id MSG-0003    # un mensaje puntual
```

Correr las 5 consultas de prueba y armar la tabla de medición (queda en `resultados/medicion.md` y `resultados/medicion.csv`):

```bash
python src/medir.py
```

Ver el manejo de errores con la versión anterior del prompt, que pide un formato que no cumple el contrato. Con el modelo real, el primer intento falla y el reintento suele corregirlo; con el proveedor simulado fallan los dos intentos y se ve el error estructurado:

```bash
python src/motor.py --id MSG-0004 --prompt v0
PROVEEDOR=simulado python src/motor.py --id MSG-0004 --prompt v0
```

El proveedor se elige con `PROVEEDOR` en el `.env` (anthropic, openai, gemini o groq) sin tocar el código. Sin clave de API se puede probar todo con `PROVEEDOR=simulado`: usa respuestas armadas a mano y costo cero.

## Estructura

```
.
├── README.md
├── requirements.txt
├── .env.example          # nombres de las variables, sin valores
├── .gitignore            # incluye .env
├── datos/
│   ├── consultas.json        # 3 mensajes reales anonimizados, 1 confuso y 1 fuera de tema, con la categoría esperada
│   ├── preguntas_prueba.json # las 10 preguntas de prueba del RAG con su documento esperado
│   └── usuarios.json         # usuarios de prueba con su rol y sus clientes
├── docs/                 # los 7 documentos del caso que consulta el RAG (con seudónimos)
├── prompts/
│   ├── diagnostico_v1.txt         # prompt de sistema de la PE2 (guía R01 a R18 y categorías)
│   ├── diagnostico_v0.txt         # versión anterior, se guarda para comparar
│   ├── consulta_v1.txt            # plantilla del mensaje a revisar
│   ├── diagnostico_rag_v1.txt     # prompt de sistema del diagnóstico con fragmentos (PE3)
│   ├── consulta_rag_v1.txt        # plantilla: fragmentos recuperados + mensaje
│   ├── sistema_pregunta_rag_v1.txt
│   └── pregunta_rag_v1.txt        # plantilla: fragmentos recuperados + pregunta
├── resultados/           # medición y salidas reales de la terminal (pe3/ tiene la evidencia del RAG)
├── src/
│   ├── motor.py          # contrato, llamada, validación, reintento y medición
│   ├── proveedores.py    # Anthropic, OpenAI, Gemini, Groq o simulado, con la misma interfaz
│   ├── medir.py          # corre las consultas y arma la tabla
│   ├── rag.py            # ingesta, búsqueda híbrida con permisos y respuestas con fuentes (PE3)
│   ├── ingestar.py       # un solo comando para cargar los documentos en ChromaDB
│   └── evidencia_pe3.py  # híbrida contra vectorial, medición top-k y ejemplos de respuesta
└── tests/
    └── test_permisos.py  # un test de permisos por rol, más el de usuario desconocido y el del filtro
```

## Contrato de datos (Pydantic)

`Entrada`: `id_mensaje` con formato `MSG-0000`, `cliente` (uno de los clientes cargados), `paso` de la secuencia entre 1 y 4, `mensaje` de 20 a 3000 caracteres, y opcionalmente el `prompt_campania` y los `datos_contacto`.

`Salida`: `categoria` (prompt, datos_contacto, buena_practica, producto_modelo, ninguna o fuera_de_alcance), `regla_guia` con formato `R01` a `R18`, `evidencia` de 15 a 400 caracteres, `arreglo_propuesto`, `confianza` entre 0 y 1 y `requiere_humano`.

Validaciones cruzadas: si la categoría indica un problema, el arreglo es obligatorio; si es `buena_practica`, la regla de la guía es obligatoria; si es `ninguna` o `fuera_de_alcance`, no puede haber arreglo; si está fuera de alcance, tiene que ir a revisión humana. Con confianza menor a 0,6 el motor lo marca para revisión humana.

## Errores

- Si la salida del modelo no cumple el contrato, el motor muestra qué campo falló y por qué, reintenta una vez pasándole ese detalle al modelo y, si vuelve a fallar, devuelve un error estructurado (`tipo_error: salida_invalida` con los campos fallidos).
- Si la API falla por algo pasajero (`sobrecarga`, `limite_de_uso` o `sin_conexion`), el motor espera 5 segundos y prueba una vez más. Si vuelve a fallar, o el error es de otro tipo (`autenticacion`, `configuracion` o `api`), devuelve un error estructurado.
- Si la entrada no cumple el contrato, devuelve `tipo_error: entrada_invalida` con los campos fallidos.
- Cada ejecución queda registrada en `registros/diagnosticos.jsonl` con la versión del prompt, el modelo, los intentos, los tokens, el costo, la latencia y el resultado.

## Medición

Los tokens salen del campo `usage` de la respuesta de la API. El costo se calcula con los precios publicados del modelo e incluye todos los intentos. Con Gemini en el plan gratis el costo real es cero, así que se informa el costo equivalente del plan pago (Gemini 3.1 Flash-Lite: 0,25 USD por millón de tokens de entrada y 1,50 USD por millón de salida). La latencia se mide en milisegundos alrededor de cada llamada.

`medir.py` también compara la categoría de cada diagnóstico con la que sale de la revisión humana del mensaje (columnas Esperado y ¿Coincide?). La consigna no lo pide, pero muestra si el diagnóstico acierta además de validar.

Resultado de la última corrida con `gemini-3.1-flash-lite` (en `resultados/medicion.md`): 5 de 5 salidas validaron al primer intento, con un promedio de 1.146 tokens de entrada y 155 de salida, 0,000519 USD y 1.185 ms por mensaje. Revisar una campaña de 200 mensajes llevaría unos 4 minutos y 0,10 USD.

## RAG con permisos y búsqueda híbrida (Pre-entrega 3)

El motor ahora responde con los documentos del caso en lugar de lo que sabe el modelo. Los documentos están en `docs/`, cada uno con un encabezado que dice su cliente y los roles que lo pueden leer:

| Documento | Cliente | Roles |
|---|---|---|
| guia_buenas_practicas.md (reglas R01 a R18) | todos | sdr, team_lead, producto |
| guia_secuencia_email.md | todos | sdr, team_lead, producto |
| cliente_nubaria.md, cliente_conecta.md, cliente_brujula_ai.md | ese cliente | sdr, team_lead, producto |
| prompts_referencia_vp_sales.md | brujula_ai | sdr, team_lead, producto |
| problemas_conocidos.md (uso interno) | todos | team_lead, producto |

Usuarios de prueba (`datos/usuarios.json`): Tomás es SDR de Nubaria y Brújula AI, Carla es team lead y Iván es de producto. Un SDR ve los documentos generales y los de sus clientes; team lead y producto ven todo.

```bash
python src/ingestar.py                 # un solo comando: lee, limpia, fragmenta y guarda en ChromaDB (las dos configuraciones)
python -m pytest -v tests              # tests de permisos (sin red ni clave)
python src/evidencia_pe3.py            # híbrida contra vectorial, medición top-3 y ejemplos (deja todo en resultados/pe3/)

python src/rag.py --usuario tomas --buscar "¿Qué dice la regla R05?"
python src/rag.py --usuario tomas --preguntar "¿Qué tiene que hacer el último email de la secuencia?"
python src/rag.py --usuario tomas --responder MSG-0003
```

- **Permisos antes de buscar.** `filtro_permisos()` arma el `where` de ChromaDB con el rol (`rol_sdr`, `rol_team_lead` o `rol_producto` en los metadatos de cada fragmento) y los clientes del usuario. Ese filtro va en las dos consultas a la base: la vectorial y la que trae los fragmentos para el índice BM25. Lo que el usuario no puede ver nunca sale de la base. Un usuario desconocido no recibe nada.
- **Búsqueda híbrida.** Vectorial (embeddings `gemini-embedding-001`) + BM25 (`rank-bm25`, con un tokenizador que conserva códigos como R05, PC-03 o NUB-EVT-1209), fusionadas con Reciprocal Rank Fusion (k = 60).
- **Dos configuraciones de fragmentado.** `secciones`: un fragmento por sección del documento, cortando por párrafos si pasa los 1.200 caracteres. `fijo`: ventanas de 500 caracteres con 75 de solapamiento.
- **Respuesta con fuentes.** `responder(entrada, usuario)` recibe la Entrada de la PE2 y devuelve la Salida más las fuentes; `preguntar()` responde preguntas en texto. Las fuentes citadas tienen que ser fragmentos recuperados y la regla citada tiene que aparecer en ellos (lo valida Pydantic). Sin fragmentos, o si el modelo dice que no alcanzan, devuelve `requiere_humano = true`.
- **Embeddings.** `EMBEDDINGS=gemini` usa la misma clave de Gemini; `EMBEDDINGS=local` usa el modelo local de ChromaDB sin clave; los tests usan uno simulado.
- **Preguntas de prueba.** `datos/preguntas_prueba.json` tiene 10: 6 normales, 2 sin respuesta y 2 sobre documentos restringidos. Cada una de las normales lleva 3 frases clave para medir si la respuesta llega en los fragmentos.

Resultado de la última corrida (en `resultados/pe3/`): las dos configuraciones aciertan 10 de 10 en top-3. En el desempate, por frases clave de la respuesta, `secciones` llega a 14 de 18 y `fijo` a 13 de 18, una diferencia chica para 6 preguntas. En 2 de 17 consultas exactas la híbrida acierta en top-3 y la solo vectorial falla ("Find Email" y "Tuesday at 2 p.m. ET").
