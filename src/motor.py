"""Motor de diagnóstico de mensajes generados por IA (Pre-entrega 2).

Recibe un mensaje de prospección generado por la IA, se lo pasa a un modelo de lenguaje
con la guía de buenas prácticas y devuelve un diagnóstico validado: categoría de la causa,
regla de la guía, evidencia, arreglo propuesto para el prompt, confianza y si requiere
revisión humana. También devuelve los tokens, el costo en USD y la latencia en ms.

Uso:
    python src/motor.py                     # diagnostica el primer mensaje de datos/consultas.json
    python src/motor.py --id MSG-0003       # diagnostica un mensaje puntual
    python src/motor.py --prompt v0         # usa la versión vieja del prompt (muestra el manejo de errores)

Caso de uso real con nombres cambiados (Brújula AI y sus clientes son seudónimos).
"""

import argparse
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Optional

from pydantic import BaseModel, Field, ValidationError, ValidationInfo, field_validator

from proveedores import ErrorProveedor, crear_proveedor

RAIZ = Path(__file__).resolve().parent.parent

try:
    from dotenv import load_dotenv

    load_dotenv(RAIZ / ".env")
except ImportError:
    pass


# ---------------------------------------------------------------------------
# 1. CONTRATO DE DATOS (sale de la historia de usuario H1 de la Pre-entrega 1)
# ---------------------------------------------------------------------------

class Cliente(str, Enum):
    atlantida_seguros = "atlantida_seguros"
    nubaria = "nubaria"
    transportes_condor = "transportes_condor"
    conecta = "conecta"
    brujula_ai = "brujula_ai"  # campañas propias de Brújula AI


class Categoria(str, Enum):
    prompt = "prompt"
    datos_contacto = "datos_contacto"
    buena_practica = "buena_practica"
    producto_modelo = "producto_modelo"
    ninguna = "ninguna"
    fuera_de_alcance = "fuera_de_alcance"


CATEGORIAS_CON_PROBLEMA = {Categoria.prompt, Categoria.datos_contacto,
                           Categoria.buena_practica, Categoria.producto_modelo}


class Entrada(BaseModel):
    id_mensaje: str = Field(pattern=r"^MSG-\d{4}$", description="Identificador del mensaje")
    cliente: Cliente
    paso: int = Field(ge=1, le=4, description="Paso de la secuencia: 1 es el primer mensaje")
    mensaje: str = Field(min_length=20, max_length=3000, description="Texto generado por la IA")
    prompt_campania: Optional[str] = Field(default=None, max_length=6000)
    datos_contacto: Optional[str] = Field(default=None, max_length=2000)


class Salida(BaseModel):
    categoria: Categoria
    regla_guia: Optional[str] = Field(default=None, pattern=r"^R(0[1-9]|1[0-8])$")
    evidencia: str = Field(min_length=15, max_length=400)
    arreglo_propuesto: Optional[str] = None
    confianza: float = Field(ge=0, le=1)
    requiere_humano: bool

    # Validaciones cruzadas: los campos tienen que ser coherentes con la categoría.
    @field_validator("regla_guia")
    @classmethod
    def regla_si_es_buena_practica(cls, v, info: ValidationInfo):
        if info.data.get("categoria") == Categoria.buena_practica and not v:
            raise ValueError("es obligatoria cuando la categoría es buena_practica")
        return v

    @field_validator("arreglo_propuesto")
    @classmethod
    def arreglo_coherente(cls, v, info: ValidationInfo):
        categoria = info.data.get("categoria")
        if categoria in CATEGORIAS_CON_PROBLEMA and (not v or len(v.strip()) < 15):
            raise ValueError("es obligatorio (mínimo 15 caracteres) cuando la categoría indica un problema")
        if categoria in (Categoria.ninguna, Categoria.fuera_de_alcance) and v:
            raise ValueError("tiene que ser null cuando no hay problema o está fuera de alcance")
        return v

    @field_validator("requiere_humano")
    @classmethod
    def humano_si_fuera_de_alcance(cls, v, info: ValidationInfo):
        if info.data.get("categoria") == Categoria.fuera_de_alcance and not v:
            raise ValueError("tiene que ser true cuando el texto está fuera de alcance")
        return v


# Debajo de este umbral de confianza el motor manda el diagnóstico a revisión humana.
UMBRAL_REVISION_HUMANA = 0.6


# ---------------------------------------------------------------------------
# 2. PROMPT COMO PLANTILLA SEPARADA (archivos en prompts/, versionados)
# ---------------------------------------------------------------------------

def cargar_prompts(version: str) -> tuple[str, str]:
    sistema = (RAIZ / "prompts" / f"diagnostico_{version}.txt").read_text(encoding="utf-8")
    consulta = (RAIZ / "prompts" / "consulta_v1.txt").read_text(encoding="utf-8")
    return sistema, consulta


# ---------------------------------------------------------------------------
# 4. MEDICIÓN: precios publicados por el proveedor (USD por millón de tokens)
# ---------------------------------------------------------------------------

PRECIOS_USD_POR_MTOK = {
    # Google Gemini, precios del plan pago publicados en ai.google.dev/gemini-api/docs/pricing (dic 2026).
    # En el plan gratis el costo real es cero: se informa el costo equivalente del plan pago.
    "gemini-3.5-flash": (1.50, 9.00),
    "gemini-3.1-flash-lite": (0.25, 1.50),
    "gemini-2.5-flash": (0.30, 2.50),
    # Anthropic, precios publicados en platform.claude.com/docs/en/about-claude/pricing (dic 2026)
    "claude-haiku-5-5": (0.10, 0.50),   # prompts de hasta 100.000 tokens
    "claude-sonnet-5-5": (2.00, 10.00),
    "simulado": (0.0, 0.0),
}


def precios(modelo: str) -> tuple[float, float]:
    if os.getenv("PRECIO_ENTRADA_USD_MTOK") and os.getenv("PRECIO_SALIDA_USD_MTOK"):
        return float(os.environ["PRECIO_ENTRADA_USD_MTOK"]), float(os.environ["PRECIO_SALIDA_USD_MTOK"])
    if modelo not in PRECIOS_USD_POR_MTOK:
        raise ErrorProveedor("configuracion", f"No hay precio cargado para {modelo}: "
                             "definí PRECIO_ENTRADA_USD_MTOK y PRECIO_SALIDA_USD_MTOK en .env")
    return PRECIOS_USD_POR_MTOK[modelo]


# ---------------------------------------------------------------------------
# 3 y 5. LLAMADA AL MODELO, VALIDACIÓN, REINTENTO Y ERRORES ESTRUCTURADOS
# ---------------------------------------------------------------------------

def extraer_json(texto: str) -> str:
    """Saca el objeto JSON aunque el modelo lo envuelva en ```json ... ```."""
    t = texto.strip()
    bloque = re.search(r"```(?:json)?\s*(\{.*\})\s*```", t, re.S)
    if bloque:
        return bloque.group(1)
    inicio, fin = t.find("{"), t.rfind("}")
    return t[inicio:fin + 1] if inicio != -1 and fin > inicio else t


def describir_errores(e: ValidationError) -> list[dict]:
    errores = []
    for err in e.errors():
        campo = ".".join(str(p) for p in err["loc"]) or "json"
        mensaje = err["msg"].replace("Value error, ", "")
        valor = err.get("input")
        if isinstance(valor, (dict, list)):
            valor = "(objeto)"
        errores.append({"campo": campo, "regla": mensaje, "valor_recibido": valor})
    return errores


def registrar(evento: dict) -> None:
    carpeta = RAIZ / "registros"
    carpeta.mkdir(exist_ok=True)
    with open(carpeta / "diagnosticos.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(evento, ensure_ascii=False, default=str) + "\n")


def log(texto: str) -> None:
    print(f"[motor] {texto}", file=sys.stderr, flush=True)


# Errores pasajeros de la API: se espera unos segundos y se prueba una sola vez más.
ERRORES_PASAJEROS = {"sobrecarga", "limite_de_uso", "sin_conexion"}
ESPERA_SEGUNDOS = 5


def llamar_con_espera(proveedor, sistema: str, mensajes: list[dict]):
    try:
        return proveedor.generar(sistema, mensajes)
    except ErrorProveedor as e:
        if e.tipo not in ERRORES_PASAJEROS:
            raise
        log(f"error pasajero de la API ({e.tipo}); espero {ESPERA_SEGUNDOS} segundos y pruebo una vez más")
        time.sleep(ESPERA_SEGUNDOS)
        return proveedor.generar(sistema, mensajes)


def motor(entrada: Entrada, version_prompt: str = "v1", proveedor=None) -> dict:
    nombre_proveedor = os.getenv("PROVEEDOR", "gemini")
    modelo = os.getenv("MODELO", "gemini-3.1-flash-lite")
    resultado = {"id_mensaje": entrada.id_mensaje, "version_prompt": version_prompt,
                 "intentos": 0, "tokens_entrada": 0, "tokens_salida": 0, "costo_usd": 0.0, "latencia_ms": 0.0}
    precio_entrada = precio_salida = 0.0
    try:
        if proveedor is None:
            proveedor = crear_proveedor(nombre_proveedor, modelo)
        modelo = proveedor.modelo
        resultado["modelo"] = modelo
        precio_entrada, precio_salida = precios(modelo)
        sistema, plantilla = cargar_prompts(version_prompt)
        datos = entrada.model_dump(mode="json")
        datos["prompt_campania"] = datos["prompt_campania"] or "(no disponible)"
        datos["datos_contacto"] = datos["datos_contacto"] or "(no disponible)"
        mensajes = [{"role": "user", "content": plantilla.format(**datos)}]

        errores = []
        for intento in (1, 2):  # un intento + un reintento
            resultado["intentos"] = intento
            inicio = time.perf_counter()
            respuesta = llamar_con_espera(proveedor, sistema, mensajes)
            resultado["latencia_ms"] += (time.perf_counter() - inicio) * 1000
            resultado["tokens_entrada"] += respuesta.tokens_entrada
            resultado["tokens_salida"] += respuesta.tokens_salida
            try:
                salida = Salida.model_validate_json(extraer_json(respuesta.texto))
            except ValidationError as e:
                errores = describir_errores(e)
                campos = ", ".join(f"{x['campo']} ({x['regla']})" for x in errores)
                log(f"intento {intento}: la salida no cumplió el contrato en: {campos}")
                if intento == 1:
                    log("reintentando una vez con el detalle del error")
                    mensajes += [
                        {"role": "assistant", "content": respuesta.texto},
                        {"role": "user", "content": "Tu respuesta no cumplió el formato pedido. Errores: "
                         + json.dumps(errores, ensure_ascii=False, default=str)
                         + ". Devolvé solo el objeto JSON corregido, con los campos y valores permitidos."},
                    ]
                continue
            if salida.confianza < UMBRAL_REVISION_HUMANA and not salida.requiere_humano:
                salida.requiere_humano = True
                log(f"confianza {salida.confianza} menor a {UMBRAL_REVISION_HUMANA}: se marca para revisión humana")
            resultado.update({"estado": "ok", "salida": salida.model_dump(mode="json")})
            break
        else:
            resultado.update({"estado": "error", "tipo_error": "salida_invalida",
                              "detalle": "La salida no cumplió el contrato después del reintento; se deriva a revisión humana",
                              "campos_fallidos": errores})
    except ErrorProveedor as e:
        resultado.update({"estado": "error", "tipo_error": e.tipo, "detalle": e.detalle})
        log(f"error de la API ({e.tipo}): {e.detalle}")
    # El costo cuenta todos los intentos, también los que fallaron.
    resultado["costo_usd"] = round(resultado["tokens_entrada"] / 1_000_000 * precio_entrada
                                   + resultado["tokens_salida"] / 1_000_000 * precio_salida, 6)
    resultado["latencia_ms"] = round(resultado["latencia_ms"], 1)
    registrar({"momento": datetime.now(timezone.utc).isoformat(), "proveedor": nombre_proveedor, **resultado})
    return resultado


# ---------------------------------------------------------------------------
# Línea de comandos
# ---------------------------------------------------------------------------

def cargar_consultas(archivo: Path) -> list[dict]:
    return json.loads(archivo.read_text(encoding="utf-8"))


def armar_entrada(datos: dict):
    """Valida la entrada; si no cumple el contrato devuelve un error estructurado en vez de cortar."""
    campos = {k: v for k, v in datos.items() if k in Entrada.model_fields}
    try:
        return Entrada(**campos), None
    except ValidationError as e:
        return None, {"id_mensaje": datos.get("id_mensaje"), "estado": "error",
                      "tipo_error": "entrada_invalida", "campos_fallidos": describir_errores(e)}


def main():
    parser = argparse.ArgumentParser(description="Diagnostica un mensaje generado por IA")
    parser.add_argument("--id", help="ID del mensaje en el archivo de consultas (por defecto, el primero)")
    parser.add_argument("--prompt", default="v1", help="Versión del prompt de sistema: v1 (actual) o v0 (vieja)")
    parser.add_argument("--archivo", default=str(RAIZ / "datos" / "consultas.json"))
    args = parser.parse_args()

    consultas = cargar_consultas(Path(args.archivo))
    datos = next((c for c in consultas if c.get("id_mensaje") == args.id), None) if args.id else consultas[0]
    if datos is None:
        sys.exit(f"No encontré el mensaje {args.id} en {args.archivo}")

    entrada, error = armar_entrada(datos)
    resultado = error or motor(entrada, version_prompt=args.prompt)
    print(json.dumps(resultado, ensure_ascii=False, indent=2))
    sys.exit(0 if resultado.get("estado") == "ok" else 1)


if __name__ == "__main__":
    main()
