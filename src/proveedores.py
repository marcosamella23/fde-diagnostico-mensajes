"""Proveedores de modelo de lenguaje.

Cada proveedor expone el mismo método `generar(sistema, mensajes)` y devuelve el texto
de la respuesta y los tokens que informa la API en el campo `usage`. Así el motor puede
pasar de Anthropic a OpenAI, a una API compatible (Gemini, Groq) o al modo simulado
cambiando solo la variable PROVEEDOR.

Los errores de cada API se traducen a un único tipo, ErrorProveedor, con un `tipo`
legible: limite_de_uso, sin_conexion, autenticacion, configuracion o api.
"""

import json
import os
import re
from dataclasses import dataclass
from typing import Optional

MAX_TOKENS_SALIDA = 1000
MAX_TOKENS_SALIDA_GEMINI = 8000
TIMEOUT_SEGUNDOS = 60


def _resumen(error: Exception) -> str:
    """Primera línea del mensaje de error de la API, recortada (nunca incluye la clave)."""
    texto = str(getattr(error, "message", "") or error).strip()
    return texto.splitlines()[0][:200] if texto else "sin detalle"


class ErrorProveedor(Exception):
    def __init__(self, tipo: str, detalle: str):
        super().__init__(f"{tipo}: {detalle}")
        self.tipo = tipo
        self.detalle = detalle


def error_de_estado(error: Exception, proveedor: str) -> "ErrorProveedor":
    """Traduce un código de estado HTTP de la API a un error con tipo propio."""
    estado = getattr(error, "status_code", None)
    if estado in (500, 502, 503, 529):
        return ErrorProveedor("sobrecarga", f"El modelo de {proveedor} está saturado o caído (estado {estado})")
    if estado in (401, 403) or "API key" in _resumen(error):
        return ErrorProveedor("autenticacion", f"La clave de {proveedor} no es válida o no tiene permiso")
    return ErrorProveedor("api", f"La API devolvió el estado {estado}: {_resumen(error)}")


@dataclass
class Respuesta:
    texto: str
    tokens_entrada: int
    tokens_salida: int


class ProveedorAnthropic:
    nombre = "anthropic"

    def __init__(self, modelo: str):
        try:
            import anthropic
        except ImportError as e:
            raise ErrorProveedor("configuracion", "Falta instalar el paquete anthropic (pip install -r requirements.txt)") from e
        clave = os.getenv("ANTHROPIC_API_KEY")
        if not clave:
            raise ErrorProveedor("configuracion", "Falta ANTHROPIC_API_KEY en el archivo .env")
        self._sdk = anthropic
        # max_retries=0: los reintentos los maneja el motor, para que queden registrados.
        self._cliente = anthropic.Anthropic(api_key=clave, max_retries=0, timeout=TIMEOUT_SEGUNDOS)
        self.modelo = modelo

    def generar(self, sistema: str, mensajes: list[dict]) -> Respuesta:
        sdk = self._sdk
        try:
            r = self._cliente.messages.create(
                model=self.modelo,
                max_tokens=MAX_TOKENS_SALIDA,
                system=sistema,
                messages=mensajes,
            )
        except sdk.RateLimitError as e:
            raise ErrorProveedor("limite_de_uso", "La API rechazó el pedido por límite de uso o falta de crédito") from e
        except sdk.APITimeoutError as e:
            raise ErrorProveedor("sin_conexion", f"La API no respondió en {TIMEOUT_SEGUNDOS} segundos") from e
        except sdk.APIConnectionError as e:
            raise ErrorProveedor("sin_conexion", "No se pudo conectar con la API de Anthropic") from e
        except sdk.AuthenticationError as e:
            raise ErrorProveedor("autenticacion", "La clave ANTHROPIC_API_KEY no es válida") from e
        except sdk.APIStatusError as e:
            raise error_de_estado(e, "Anthropic") from e
        texto = "".join(b.text for b in r.content if getattr(b, "type", "") == "text")
        return Respuesta(texto, r.usage.input_tokens, r.usage.output_tokens)


class ProveedorOpenAI:
    """OpenAI, o cualquier API compatible con la de OpenAI (Gemini y Groq ofrecen una)."""

    def __init__(self, modelo: str, nombre: str = "openai", variable_clave: str = "OPENAI_API_KEY",
                 base_url: Optional[str] = None):
        try:
            import openai
        except ImportError as e:
            raise ErrorProveedor("configuracion", "Falta instalar el paquete openai (pip install -r requirements.txt)") from e
        clave = os.getenv(variable_clave)
        if not clave:
            raise ErrorProveedor("configuracion", f"Falta {variable_clave} en el archivo .env")
        self._sdk = openai
        self._cliente = openai.OpenAI(api_key=clave, base_url=base_url, max_retries=0, timeout=TIMEOUT_SEGUNDOS)
        self.nombre = nombre
        self.modelo = modelo

    def generar(self, sistema: str, mensajes: list[dict]) -> Respuesta:
        sdk = self._sdk
        if self.nombre == "openai":
            extra = {"max_completion_tokens": MAX_TOKENS_SALIDA, "response_format": {"type": "json_object"}}
        elif self.nombre == "gemini":
            # Los modelos Gemini "piensan" antes de responder y ese razonamiento usa parte del
            # límite de salida: se deja más margen para que no corte el JSON a la mitad.
            extra = {"max_tokens": MAX_TOKENS_SALIDA_GEMINI}
        else:
            extra = {"max_tokens": MAX_TOKENS_SALIDA}
        try:
            r = self._cliente.chat.completions.create(
                model=self.modelo,
                messages=[{"role": "system", "content": sistema}] + mensajes,
                **extra,
            )
        except sdk.RateLimitError as e:
            raise ErrorProveedor("limite_de_uso", "La API rechazó el pedido por límite de uso o falta de crédito") from e
        except sdk.APITimeoutError as e:
            raise ErrorProveedor("sin_conexion", f"La API no respondió en {TIMEOUT_SEGUNDOS} segundos") from e
        except sdk.APIConnectionError as e:
            raise ErrorProveedor("sin_conexion", f"No se pudo conectar con la API de {self.nombre}") from e
        except sdk.AuthenticationError as e:
            raise ErrorProveedor("autenticacion", f"La clave de {self.nombre} no es válida") from e
        except sdk.APIStatusError as e:
            raise error_de_estado(e, self.nombre) from e
        texto = r.choices[0].message.content or ""
        entrada = r.usage.prompt_tokens
        # Gemini cobra el razonamiento como salida; lo incluye en total_tokens pero no siempre en completion_tokens.
        salida = max(r.usage.completion_tokens or 0, (r.usage.total_tokens or 0) - entrada)
        return Respuesta(texto, entrada, salida)


class ProveedorSimulado:
    """Respuestas armadas a mano para probar el motor sin clave de API.

    Los tokens son una estimación (un token cada 4 caracteres) y el costo es cero.
    Con el prompt v0 devuelve el formato viejo, que no cumple el contrato.
    """

    nombre = "simulado"
    modelo = "simulado"

    def generar(self, sistema: str, mensajes: list[dict]) -> Respuesta:
        consulta = mensajes[0]["content"]
        if "porcentaje de 0 a 100" in sistema:
            datos = {"categoria": "Personalización forzada", "regla_guia": "no resumir el perfil",
                     "evidencia": "Arranca repitiendo el cargo del contacto.",
                     "arreglo_propuesto": "Pedirle que explique por qué el tema le importa.",
                     "confianza": 85, "requiere_humano": False}
        elif re.search(r"office hours|alguien sabe", consulta, re.I):
            datos = {"categoria": "fuera_de_alcance", "regla_guia": None,
                     "evidencia": "El texto es una consulta interna, no un mensaje de prospección.",
                     "arreglo_propuesto": None, "confianza": 0.95, "requiere_humano": True}
        else:
            datos = {"categoria": "buena_practica", "regla_guia": "R16",
                     "evidencia": "Usa una frase prohibida por la guía en la apertura del mensaje.",
                     "arreglo_propuesto": "Agregar al prompt: Never use the phrase 'I noticed that'.",
                     "confianza": 0.8, "requiere_humano": False}
        texto = json.dumps(datos, ensure_ascii=False)
        largo_entrada = len(sistema) + sum(len(m["content"]) for m in mensajes)
        return Respuesta(texto, largo_entrada // 4, len(texto) // 4)


def crear_proveedor(nombre: str, modelo: str):
    nombre = (nombre or "").strip().lower()
    if nombre == "anthropic":
        return ProveedorAnthropic(modelo)
    if nombre == "openai":
        return ProveedorOpenAI(modelo)
    if nombre == "gemini":
        return ProveedorOpenAI(modelo, "gemini", "GEMINI_API_KEY",
                               "https://generativelanguage.googleapis.com/v1beta/openai/")
    if nombre == "groq":
        return ProveedorOpenAI(modelo, "groq", "GROQ_API_KEY", "https://api.groq.com/openai/v1")
    if nombre == "simulado":
        return ProveedorSimulado()
    raise ErrorProveedor("configuracion",
                         f"PROVEEDOR desconocido: '{nombre}'. Usá anthropic, openai, gemini, groq o simulado")
