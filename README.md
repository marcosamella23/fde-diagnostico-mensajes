# fde-diagnostico-mensajes

Motor que revisa mensajes de prospección generados por IA y diagnostica por qué uno salió mal: qué tipo de causa es, qué regla de la guía de buenas prácticas rompe, la evidencia y el cambio concreto para el prompt de la campaña. Cada diagnóstico sale validado contra un contrato de datos, con sus tokens, su costo en USD y su latencia.

Proyecto del curso Forward Deployed Engineer (Coderhouse). Es un caso real: para cumplir con las políticas de confidencialidad de la empresa, los nombres de la empresa (Brújula AI), sus productos, sus clientes y las personas son seudónimos, y los mensajes están anonimizados.

## Cómo correrlo desde un clon limpio

Requisitos: Python 3.10 o más nuevo.

```bash
git clone <url-del-repo>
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

Ver el manejo de errores con la versión anterior del prompt, que devuelve un formato que no cumple el contrato:

```bash
python src/motor.py --prompt v0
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
│   └── consultas.json    # 5 mensajes de prueba anonimizados
├── prompts/
│   ├── diagnostico_v1.txt   # prompt de sistema actual (guía R01 a R18 y categorías)
│   ├── diagnostico_v0.txt   # versión anterior, se guarda para comparar
│   └── consulta_v1.txt      # plantilla del mensaje a revisar
└── src/
    ├── motor.py          # contrato, llamada, validación, reintento y medición
    ├── proveedores.py    # Anthropic, OpenAI, Gemini, Groq o simulado, con la misma interfaz
    └── medir.py          # corre las consultas y arma la tabla
```

## Contrato de datos (Pydantic)

`Entrada`: `id_mensaje` con formato `MSG-0000`, `cliente` (uno de los clientes cargados), `paso` de la secuencia entre 1 y 4, `mensaje` de 20 a 3000 caracteres, y opcionalmente el `prompt_campania` y los `datos_contacto`.

`Salida`: `categoria` (prompt, datos_contacto, buena_practica, producto_modelo, ninguna o fuera_de_alcance), `regla_guia` con formato `R01` a `R18`, `evidencia` de 15 a 400 caracteres, `arreglo_propuesto`, `confianza` entre 0 y 1 y `requiere_humano`.

Validaciones cruzadas: si la categoría indica un problema, el arreglo es obligatorio; si es `buena_practica`, la regla de la guía es obligatoria; si es `ninguna` o `fuera_de_alcance`, no puede haber arreglo; si está fuera de alcance, tiene que ir a revisión humana. Con confianza menor a 0,6 el motor lo marca para revisión humana.

## Errores

- Si la salida del modelo no cumple el contrato, el motor muestra qué campo falló y por qué, reintenta una vez pasándole ese detalle al modelo y, si vuelve a fallar, devuelve un error estructurado (`tipo_error: salida_invalida` con los campos fallidos).
- Los errores de la API se devuelven como error estructurado: `limite_de_uso`, `sin_conexion`, `autenticacion`, `configuracion` o `api`.
- Si la entrada no cumple el contrato, devuelve `tipo_error: entrada_invalida` con los campos fallidos.
- Cada ejecución queda registrada en `registros/diagnosticos.jsonl` con la versión del prompt, el modelo, los intentos, los tokens, el costo, la latencia y el resultado.

## Medición

Los tokens salen del campo `usage` de la respuesta de la API. El costo se calcula con los precios publicados del modelo e incluye todos los intentos. Con Gemini en el plan gratis el costo real es cero, así que se informa el costo equivalente del plan pago (Gemini 3.5 Flash: 1,50 USD por millón de tokens de entrada y 9,00 USD por millón de salida). La latencia se mide en milisegundos alrededor de cada llamada.
