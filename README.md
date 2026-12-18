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
│   └── consultas.json    # 3 mensajes reales anonimizados, 1 confuso y 1 fuera de tema, con la categoría esperada
├── prompts/
│   ├── diagnostico_v1.txt   # prompt de sistema actual (guía R01 a R18 y categorías)
│   ├── diagnostico_v0.txt   # versión anterior, se guarda para comparar
│   └── consulta_v1.txt      # plantilla del mensaje a revisar
├── resultados/           # tabla de medición y salidas reales de la terminal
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
- Si la API falla por algo pasajero (`sobrecarga`, `limite_de_uso` o `sin_conexion`), el motor espera 5 segundos y prueba una vez más. Si vuelve a fallar, o el error es de otro tipo (`autenticacion`, `configuracion` o `api`), devuelve un error estructurado.
- Si la entrada no cumple el contrato, devuelve `tipo_error: entrada_invalida` con los campos fallidos.
- Cada ejecución queda registrada en `registros/diagnosticos.jsonl` con la versión del prompt, el modelo, los intentos, los tokens, el costo, la latencia y el resultado.

## Medición

Los tokens salen del campo `usage` de la respuesta de la API. El costo se calcula con los precios publicados del modelo e incluye todos los intentos. Con Gemini en el plan gratis el costo real es cero, así que se informa el costo equivalente del plan pago (Gemini 3.1 Flash-Lite: 0,25 USD por millón de tokens de entrada y 1,50 USD por millón de salida). La latencia se mide en milisegundos alrededor de cada llamada.

`medir.py` también compara la categoría de cada diagnóstico con la que sale de la revisión humana del mensaje (columnas Esperado y ¿Coincide?). La consigna no lo pide, pero muestra si el diagnóstico acierta además de validar.

Resultado de la última corrida con `gemini-3.1-flash-lite` (en `resultados/medicion.md`): 5 de 5 salidas validaron al primer intento, con un promedio de 1.146 tokens de entrada y 155 de salida, 0,000519 USD y 1.185 ms por mensaje. Revisar una campaña de 200 mensajes llevaría unos 4 minutos y 0,10 USD.

