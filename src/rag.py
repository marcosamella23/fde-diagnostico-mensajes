"""Módulo RAG del motor de diagnóstico (Pre-entrega 3).

Le da al motor conocimiento propio: los documentos del caso (la guía de buenas prácticas,
las fichas de cada cliente, los prompts de referencia y los problemas conocidos de la
herramienta) se fragmentan, se guardan en ChromaDB con sus metadatos y se buscan de forma
híbrida (vectorial + BM25, fusionadas con Reciprocal Rank Fusion).

Regla de oro: cada usuario solo recibe lo que le corresponde. El filtro por rol y por
cliente va dentro de la consulta a ChromaDB (parámetro `where`), así que lo que el usuario
no puede ver nunca sale de la base: ni en los resultados ni en el prompt que va al modelo.

Piezas (contrato de la consigna):
    ingestar(carpeta, config)            -> colección de ChromaDB
    buscar(consulta, usuario, k)         -> fragmentos con documento, fragmento_id, texto y puntaje
    responder(entrada, usuario)          -> Salida de la Pre-entrega 2 más la lista de fuentes
    preguntar(pregunta, usuario)         -> respuesta en texto con sus fuentes (para las preguntas de prueba)

Caso real con seudónimos: Brújula AI, Piloto, Radar, sus clientes y las personas son nombres cambiados.
"""

import argparse
import hashlib
import json
import math
import os
import re
import sys
import time
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

from pydantic import BaseModel, Field, ValidationError, ValidationInfo, field_validator, model_validator

from motor import (RAIZ, UMBRAL_REVISION_HUMANA, Categoria, Entrada, Salida, armar_entrada,
                   cargar_consultas, describir_errores, extraer_json, llamar_con_espera, precios)
from proveedores import ErrorProveedor, Respuesta, crear_proveedor

CARPETA_DOCS = RAIZ / "docs"
RUTA_DB = Path(os.getenv("RAG_DB", str(RAIZ / "chroma_db")))
ARCHIVO_USUARIOS = RAIZ / "datos" / "usuarios.json"

ROLES = ("sdr", "team_lead", "producto")

# Dos configuraciones de fragmentado para comparar en la medición top-k.
CONFIGS = {
    # Un fragmento por sección del documento (cada regla R01 a R18 queda sola). Si una
    # sección pasa el máximo, se corta por párrafos.
    "secciones": {"maximo": 1200},
    # Ventanas de tamaño fijo con solapamiento, sin mirar la estructura del documento.
    "fijo": {"tamanio": 500, "solape": 75},
}
CONFIG_POR_DEFECTO = os.getenv("RAG_CONFIG", "secciones")

K_VECTORIAL = 10   # candidatos que aporta la búsqueda vectorial antes de fusionar
K_BM25 = 10        # candidatos que aporta BM25 antes de fusionar
RRF_K = 60         # constante de Reciprocal Rank Fusion


def log(texto: str) -> None:
    print(f"[rag] {texto}", file=sys.stderr, flush=True)


# ---------------------------------------------------------------------------
# 1. DOCUMENTOS: lectura, limpieza y fragmentado
# ---------------------------------------------------------------------------

def leer_documento(ruta: Path) -> dict:
    """Lee un .md con encabezado (titulo, cliente, roles) y devuelve el documento limpio."""
    crudo = ruta.read_text(encoding="utf-8").replace("\r\n", "\n")
    partes = re.match(r"^---\n(.*?)\n---\n(.*)$", crudo, re.S)
    if not partes:
        raise ValueError(f"{ruta.name}: falta el encabezado con titulo, cliente y roles")
    meta = {}
    for linea in partes.group(1).splitlines():
        if ":" in linea:
            clave, valor = linea.split(":", 1)
            meta[clave.strip()] = valor.strip()
    roles = [r.strip() for r in meta.get("roles", "").split(",") if r.strip()]
    if not roles or any(r not in ROLES for r in roles):
        raise ValueError(f"{ruta.name}: roles inválidos {roles}; tienen que ser de {ROLES}")
    if not meta.get("cliente") or not meta.get("titulo"):
        raise ValueError(f"{ruta.name}: faltan titulo o cliente en el encabezado")
    texto = partes.group(2)
    texto = re.sub(r"[ \t]+\n", "\n", texto)        # espacios al final de línea
    texto = re.sub(r"\n{3,}", "\n\n", texto).strip()  # líneas vacías de más
    return {"documento": ruta.name, "titulo": meta["titulo"], "cliente": meta["cliente"],
            "roles": roles, "texto": texto}


def _secciones(texto: str) -> List[dict]:
    """Corta el texto en bloques por título de Markdown, guardando el título de cada bloque."""
    bloques, actual, titulo = [], [], None
    for linea in texto.splitlines():
        m = re.match(r"^(#{1,6})\s+(.*)$", linea)
        if m:
            if any(l.strip() for l in actual):
                bloques.append({"seccion": titulo or "Inicio", "texto": "\n".join(actual).strip()})
            titulo, actual = m.group(2).strip(), [m.group(2).strip()]
        else:
            actual.append(linea)
    if any(l.strip() for l in actual):
        bloques.append({"seccion": titulo or "Inicio", "texto": "\n".join(actual).strip()})
    return bloques


def fragmentar_secciones(doc: dict, maximo: int = 1200) -> List[dict]:
    fragmentos = []
    for bloque in _secciones(doc["texto"]):
        # Un título solo, sin texto debajo, no aporta: se descarta.
        if bloque["texto"].strip() == bloque["seccion"]:
            continue
        if len(bloque["texto"]) <= maximo:
            fragmentos.append(bloque)
            continue
        actual = ""
        for parrafo in bloque["texto"].split("\n\n"):
            if actual and len(actual) + len(parrafo) + 2 > maximo:
                fragmentos.append({"seccion": bloque["seccion"], "texto": actual.strip()})
                actual = ""
            actual += parrafo + "\n\n"
        if actual.strip():
            fragmentos.append({"seccion": bloque["seccion"], "texto": actual.strip()})
    return fragmentos


def fragmentar_fijo(doc: dict, tamanio: int = 500, solape: int = 75) -> List[dict]:
    """Ventanas de `tamanio` caracteres con `solape` de superposición, cortando entre palabras."""
    lineas, posiciones, titulo, plano = [], [], "Inicio", ""
    for linea in doc["texto"].splitlines():
        m = re.match(r"^#{1,6}\s+(.*)$", linea)
        if m:
            titulo = m.group(1).strip()
            linea = m.group(1).strip()
        posiciones.append((len(plano), titulo))
        plano += linea + "\n"
    fragmentos, inicio = [], 0
    while inicio < len(plano):
        fin = min(inicio + tamanio, len(plano))
        if fin < len(plano):
            corte = plano.rfind(" ", inicio + tamanio // 2, fin)
            fin = corte if corte != -1 else fin
        texto = plano[inicio:fin].strip()
        seccion = [t for p, t in posiciones if p <= inicio][-1] if posiciones else "Inicio"
        if texto:
            fragmentos.append({"seccion": seccion, "texto": texto})
        if fin >= len(plano):
            break
        siguiente = fin - solape
        espacio = plano.find(" ", siguiente, fin)
        inicio = espacio + 1 if espacio != -1 else siguiente
    return fragmentos


def fragmentar(doc: dict, config: str) -> List[dict]:
    if config == "secciones":
        return fragmentar_secciones(doc, **CONFIGS["secciones"])
    if config == "fijo":
        return fragmentar_fijo(doc, **CONFIGS["fijo"])
    raise ValueError(f"Configuración de fragmentado desconocida: {config}")


def texto_indexado(meta: dict, texto: str) -> str:
    """Lo que se vectoriza y se indexa en BM25: el título del documento y la sección dan contexto."""
    return f"{meta['titulo']} | {meta['seccion']}\n{texto}"


# ---------------------------------------------------------------------------
# 2. EMBEDDINGS: Gemini (por defecto), modelo local de ChromaDB o simulado
# ---------------------------------------------------------------------------

class EmbeddingsGemini:
    """gemini-embedding-001 por la API compatible con OpenAI (multilingüe, plan gratis)."""

    nombre = "gemini"

    def __init__(self):
        try:
            import openai
        except ImportError as e:
            raise ErrorProveedor("configuracion", "Falta instalar el paquete openai") from e
        clave = os.getenv("GEMINI_API_KEY")
        if not clave:
            raise ErrorProveedor("configuracion", "Falta GEMINI_API_KEY en el archivo .env")
        self._sdk = openai
        self._cliente = openai.OpenAI(api_key=clave, max_retries=0, timeout=60,
                                      base_url="https://generativelanguage.googleapis.com/v1beta/openai/")
        self.modelo = os.getenv("MODELO_EMBEDDINGS", "gemini-embedding-001")

    def __call__(self, textos: List[str]) -> List[List[float]]:
        vectores = []
        for i in range(0, len(textos), 20):  # de a 20 textos por pedido
            lote = textos[i:i + 20]
            for intento in range(4):
                try:
                    r = self._cliente.embeddings.create(model=self.modelo, input=lote)
                    vectores += [d.embedding for d in r.data]
                    break
                except self._sdk.RateLimitError as e:
                    if intento == 3:
                        raise ErrorProveedor("limite_de_uso", "Gemini rechazó los embeddings por límite de uso") from e
                    log("límite de uso de embeddings; espero 30 segundos y pruebo de nuevo")
                    time.sleep(30)
                except (self._sdk.APIConnectionError, self._sdk.APITimeoutError) as e:
                    raise ErrorProveedor("sin_conexion", "No se pudo conectar con la API de embeddings de Gemini") from e
                except self._sdk.APIStatusError as e:
                    raise ErrorProveedor("api", f"La API de embeddings devolvió el estado {e.status_code}") from e
        return vectores


class EmbeddingsLocal:
    """Modelo local de ChromaDB (all-MiniLM-L6-v2). No usa clave; lo baja la primera vez."""

    nombre = "local"

    def __init__(self):
        from chromadb.utils.embedding_functions import DefaultEmbeddingFunction
        self._ef = DefaultEmbeddingFunction()

    def __call__(self, textos: List[str]) -> List[List[float]]:
        return [list(map(float, v)) for v in self._ef(textos)]


class EmbeddingsSimulado:
    """Vectores por hashing de palabras y trigramas. Sin red ni clave: sirve para los tests."""

    nombre = "simulado"
    dimension = 512

    def __call__(self, textos: List[str]) -> List[List[float]]:
        vectores = []
        for texto in textos:
            v = [0.0] * self.dimension
            for token in tokenizar(texto):
                piezas = [token] + [token[j:j + 3] for j in range(max(len(token) - 2, 0))]
                for pieza in piezas:
                    h = int(hashlib.md5(pieza.encode("utf-8")).hexdigest(), 16)
                    v[h % self.dimension] += 1.0 if pieza == token else 0.3
            norma = math.sqrt(sum(x * x for x in v)) or 1.0
            vectores.append([x / norma for x in v])
        return vectores


def crear_embeddings(nombre: Optional[str] = None):
    nombre = (nombre or os.getenv("EMBEDDINGS", "gemini")).strip().lower()
    if nombre == "gemini":
        return EmbeddingsGemini()
    if nombre == "local":
        return EmbeddingsLocal()
    if nombre == "simulado":
        return EmbeddingsSimulado()
    raise ErrorProveedor("configuracion", f"EMBEDDINGS desconocido: '{nombre}'. Usá gemini, local o simulado")


_CACHE_CONSULTAS: Dict[tuple, List[float]] = {}


def vector_consulta(embeddings, consulta: str) -> List[float]:
    clave = (embeddings.nombre, consulta)
    if clave not in _CACHE_CONSULTAS:
        _CACHE_CONSULTAS[clave] = embeddings([consulta])[0]
    return _CACHE_CONSULTAS[clave]


# ---------------------------------------------------------------------------
# 3. CHROMADB: ingesta
# ---------------------------------------------------------------------------

def cliente_chroma(ruta_db: Optional[Path] = None):
    import chromadb
    from chromadb.config import Settings
    return chromadb.PersistentClient(path=str(ruta_db or RUTA_DB), settings=Settings(anonymized_telemetry=False))


def nombre_coleccion(config: str, embeddings) -> str:
    return f"fragmentos_{config}_{embeddings.nombre}"


def ingestar(carpeta: Path = CARPETA_DOCS, config: str = CONFIG_POR_DEFECTO, embeddings=None,
             ruta_db: Optional[Path] = None):
    """Lee la carpeta de documentos, fragmenta, vectoriza y guarda en ChromaDB. Devuelve la colección."""
    embeddings = embeddings or crear_embeddings()
    ids, textos, metadatos, indexados = [], [], [], []
    for ruta in sorted(Path(carpeta).glob("*.md")):
        doc = leer_documento(ruta)
        for n, frag in enumerate(fragmentar(doc, config), start=1):
            meta = {
                "documento": doc["documento"],
                "titulo": doc["titulo"],
                "seccion": frag["seccion"],
                "cliente": doc["cliente"],
                "roles": ",".join(doc["roles"]),
                # Un campo booleano por rol, para filtrar en la consulta a la base.
                **{f"rol_{r}": r in doc["roles"] for r in ROLES},
                "config": config,
                "orden": n,
            }
            ids.append(f"{ruta.stem}#{n:02d}")
            textos.append(frag["texto"])
            metadatos.append(meta)
            indexados.append(texto_indexado(meta, frag["texto"]))
    vectores = embeddings(indexados)
    cliente = cliente_chroma(ruta_db)
    nombre = nombre_coleccion(config, embeddings)
    try:
        cliente.delete_collection(nombre)
    except Exception:
        pass
    coleccion = cliente.create_collection(nombre, metadata={"hnsw:space": "cosine"}, embedding_function=None)
    coleccion.add(ids=ids, documents=textos, metadatas=metadatos, embeddings=vectores)
    return coleccion


def obtener_coleccion(config: str, embeddings, ruta_db: Optional[Path] = None):
    nombre = nombre_coleccion(config, embeddings)
    try:
        return cliente_chroma(ruta_db).get_collection(nombre, embedding_function=None)
    except Exception as e:
        raise ErrorProveedor("configuracion", f"No existe la colección {nombre}: corré primero "
                             "python src/ingestar.py") from e


# ---------------------------------------------------------------------------
# 4. PERMISOS: el filtro va dentro de la consulta a la base
# ---------------------------------------------------------------------------

class PermisoDenegado(Exception):
    pass


def cargar_usuarios() -> dict:
    return json.loads(ARCHIVO_USUARIOS.read_text(encoding="utf-8"))


def filtro_permisos(usuario: str, cliente: Optional[str] = None) -> dict:
    """Arma el `where` de ChromaDB: el rol tiene que poder leer el documento y, si el usuario
    tiene clientes asignados, el documento tiene que ser general ("todos") o de uno de ellos."""
    datos = cargar_usuarios().get(usuario)
    if not datos or datos.get("rol") not in ROLES:
        raise PermisoDenegado(f"El usuario '{usuario}' no existe o no tiene un rol válido")
    condiciones = [{f"rol_{datos['rol']}": True}]
    if datos.get("clientes") != "todos":
        condiciones.append({"cliente": {"$in": ["todos"] + list(datos.get("clientes") or [])}})
    if cliente:
        condiciones.append({"cliente": {"$in": ["todos", cliente]}})
    return condiciones[0] if len(condiciones) == 1 else {"$and": condiciones}


# ---------------------------------------------------------------------------
# 5. BÚSQUEDA HÍBRIDA: vectorial + BM25, fusionadas con RRF
# ---------------------------------------------------------------------------

PALABRAS_VACIAS = set("""a al algo como con cual cuales cuando de del el en es esta este esto la las le lo los
mas me mi muy no o para pero por que qué se si sin sobre su sus tiene tienen un una uno y ya the of to and
in a is for on with""".split())


def tokenizar(texto: str) -> List[str]:
    """Minúsculas, sin acentos, y conserva códigos como R05, PC-03 o NUB-EVT-1209 enteros."""
    t = unicodedata.normalize("NFKD", texto.lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return [w for w in re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", t) if w not in PALABRAS_VACIAS]


def buscar(consulta: str, usuario: str, k: int = 3, config: str = CONFIG_POR_DEFECTO, modo: str = "hibrida",
           cliente: Optional[str] = None, embeddings=None, ruta_db: Optional[Path] = None) -> List[dict]:
    """Devuelve hasta k fragmentos que el usuario puede ver, con documento, fragmento_id, texto y puntaje.

    modo: "hibrida" (vectorial + BM25 con RRF), "vectorial" o "bm25".
    Un usuario desconocido no recibe nada.
    """
    try:
        where = filtro_permisos(usuario, cliente)
    except PermisoDenegado as e:
        log(str(e))
        return []
    embeddings = embeddings or crear_embeddings()
    coleccion = obtener_coleccion(config, embeddings, ruta_db)

    # Lo que el usuario puede leer sale de la base ya filtrado: con esto se arma el índice BM25.
    permitidos = coleccion.get(where=where, include=["documents", "metadatas"])
    if not permitidos["ids"]:
        return []
    por_id = {i: (d, m) for i, d, m in zip(permitidos["ids"], permitidos["documents"], permitidos["metadatas"])}

    ranking_vectorial, similitudes = [], {}
    if modo in ("hibrida", "vectorial"):
        r = coleccion.query(query_embeddings=[vector_consulta(embeddings, consulta)],
                            n_results=min(K_VECTORIAL, len(por_id)), where=where,
                            include=["distances"])
        ranking_vectorial = r["ids"][0]
        similitudes = {i: round(1 - d, 4) for i, d in zip(r["ids"][0], r["distances"][0])}

    ranking_bm25, puntajes_bm25 = [], {}
    if modo in ("hibrida", "bm25"):
        from rank_bm25 import BM25Okapi
        ids = list(por_id)
        corpus = [tokenizar(texto_indexado(por_id[i][1], por_id[i][0])) for i in ids]
        bm25 = BM25Okapi(corpus)
        puntajes = bm25.get_scores(tokenizar(consulta))
        orden = sorted(range(len(ids)), key=lambda j: puntajes[j], reverse=True)
        ranking_bm25 = [ids[j] for j in orden[:K_BM25] if puntajes[j] > 0]
        puntajes_bm25 = {ids[j]: round(float(puntajes[j]), 3) for j in orden[:K_BM25]}

    if modo == "vectorial":
        fusion = {i: similitudes[i] for i in ranking_vectorial}
    elif modo == "bm25":
        fusion = {i: puntajes_bm25[i] for i in ranking_bm25}
    else:
        fusion = {}
        for ranking in (ranking_vectorial, ranking_bm25):
            for posicion, i in enumerate(ranking, start=1):
                fusion[i] = fusion.get(i, 0.0) + 1.0 / (RRF_K + posicion)

    resultados = []
    for i in sorted(fusion, key=fusion.get, reverse=True)[:k]:
        texto, meta = por_id[i]
        resultados.append({
            "documento": meta["documento"],
            "fragmento_id": i,
            "seccion": meta["seccion"],
            "texto": texto,
            "puntaje": round(fusion[i], 4),
            "rank_vectorial": ranking_vectorial.index(i) + 1 if i in ranking_vectorial else None,
            "rank_bm25": ranking_bm25.index(i) + 1 if i in ranking_bm25 else None,
            "roles": meta["roles"],
            "cliente": meta["cliente"],
        })
    return resultados


# ---------------------------------------------------------------------------
# 6. RESPONDER CON FUENTES (contratos de salida y llamada al modelo)
# ---------------------------------------------------------------------------

def _normalizar_fuentes(v):
    """El modelo a veces cita "[guia_buenas_practicas#22]" con corchetes o con la sección al lado:
    se queda con el identificador."""
    if not isinstance(v, list):
        return v
    normalizadas = []
    for item in v:
        m = re.search(r"[a-z0-9_]+#\d+", str(item))
        normalizadas.append(m.group(0) if m else item)
    return normalizadas


def _solo_recuperadas(v: List[str], info: ValidationInfo) -> List[str]:
    recuperados = set((info.context or {}).get("ids", []))
    ajenas = [f for f in v if f not in recuperados]
    if ajenas:
        raise ValueError(f"cita fragmentos que no se recuperaron: {ajenas}")
    return v


class SalidaRAG(Salida):
    """La Salida de la Pre-entrega 2 más los fragmentos en que se apoya."""
    fuentes: List[str] = Field(default_factory=list)

    @field_validator("fuentes", mode="before")
    @classmethod
    def normalizar(cls, v):
        return _normalizar_fuentes(v)

    @field_validator("fuentes")
    @classmethod
    def fuentes_recuperadas(cls, v, info: ValidationInfo):
        v = _solo_recuperadas(v, info)
        regla = info.data.get("regla_guia")
        textos = (info.context or {}).get("textos", "")
        if regla and not re.search(rf"\b{regla}\b", textos):
            raise ValueError(f"la regla {regla} no aparece en ningún fragmento recuperado")
        if not v and not info.data.get("requiere_humano"):
            raise ValueError("tiene que citar al menos un fragmento recuperado si no deriva a una persona")
        return v


class RespuestaRAG(BaseModel):
    respuesta: Optional[str] = None
    fuentes: List[str] = Field(default_factory=list)
    confianza: float = Field(ge=0, le=1)
    requiere_humano: bool

    @field_validator("fuentes", mode="before")
    @classmethod
    def normalizar(cls, v):
        return _normalizar_fuentes(v)

    @field_validator("respuesta")
    @classmethod
    def respuesta_presente(cls, v):
        if v is not None and len(v.strip()) < 15:
            raise ValueError("si hay respuesta tiene que tener al menos 15 caracteres")
        return v

    @field_validator("fuentes")
    @classmethod
    def fuentes_recuperadas(cls, v, info: ValidationInfo):
        return _solo_recuperadas(v, info)

    @model_validator(mode="after")
    def coherencia(self):
        # Se valida con el objeto completo: requiere_humano viene después de fuentes en el JSON.
        if not self.requiere_humano and not self.respuesta:
            raise ValueError("sin respuesta tiene que derivar a una persona (requiere_humano = true)")
        if not self.requiere_humano and not self.fuentes:
            raise ValueError("tiene que citar al menos un fragmento recuperado si no deriva a una persona")
        return self


def bloque_fragmentos(fragmentos: List[dict]) -> str:
    return "\n\n".join(f"[{f['fragmento_id']}] (documento: {f['documento']} | sección: {f['seccion']})\n{f['texto']}"
                       for f in fragmentos)


def cargar_prompt(nombre: str) -> str:
    return (RAIZ / "prompts" / nombre).read_text(encoding="utf-8")


class ProveedorSimuladoRAG:
    """Modelo simulado para correr el RAG sin clave: cita el primer fragmento que recibe."""

    nombre = "simulado"
    modelo = "simulado"

    def generar(self, sistema: str, mensajes: List[dict]) -> Respuesta:
        contenido = mensajes[0]["content"]
        ids = re.findall(r"^\[([a-z0-9_]+#\d+)\]", contenido, re.M)
        primero = ids[:1]
        if "PREGUNTA:" in contenido:
            datos = {"respuesta": "Según el fragmento citado, la respuesta está en ese documento." if primero else None,
                     "fuentes": primero, "confianza": 0.7 if primero else 0.2, "requiere_humano": not primero}
        else:
            regla = re.search(r"\b(R(?:0[1-9]|1[0-8]))\b", contenido.split("MENSAJE A REVISAR")[0])
            datos = {"categoria": "buena_practica" if regla else "prompt",
                     "regla_guia": regla.group(1) if regla else None,
                     "evidencia": "El mensaje se aparta de lo que pide el fragmento citado de la guía.",
                     "arreglo_propuesto": "Agregar al prompt la instrucción del fragmento citado, con un ejemplo.",
                     "confianza": 0.7, "requiere_humano": False, "fuentes": primero}
        texto = json.dumps(datos, ensure_ascii=False)
        return Respuesta(texto, (len(sistema) + len(contenido)) // 4, len(texto) // 4)


def crear_modelo(proveedor=None):
    if proveedor is not None:
        return proveedor
    nombre = os.getenv("PROVEEDOR", "gemini")
    if nombre.strip().lower() == "simulado":
        return ProveedorSimuladoRAG()
    return crear_proveedor(nombre, os.getenv("MODELO", "gemini-3.1-flash-lite"))


def _llamar_validando(proveedor, sistema: str, contenido: str, esquema, contexto: dict) -> dict:
    """Llama al modelo, valida contra el esquema y reintenta una vez con el detalle del error."""
    metricas = {"intentos": 0, "tokens_entrada": 0, "tokens_salida": 0, "latencia_ms": 0.0}
    mensajes = [{"role": "user", "content": contenido}]
    errores = []
    for intento in (1, 2):
        metricas["intentos"] = intento
        inicio = time.perf_counter()
        r = llamar_con_espera(proveedor, sistema, mensajes)
        metricas["latencia_ms"] += (time.perf_counter() - inicio) * 1000
        metricas["tokens_entrada"] += r.tokens_entrada
        metricas["tokens_salida"] += r.tokens_salida
        try:
            objeto = esquema.model_validate_json(extraer_json(r.texto), context=contexto)
            return {"objeto": objeto, "errores": [], **metricas}
        except ValidationError as e:
            errores = describir_errores(e)
            log(f"intento {intento}: la salida no cumplió el contrato en: "
                + ", ".join(f"{x['campo']} ({x['regla']})" for x in errores))
            mensajes += [{"role": "assistant", "content": r.texto},
                         {"role": "user", "content": "Tu respuesta no cumplió el formato pedido. Errores: "
                          + json.dumps(errores, ensure_ascii=False, default=str)
                          + ". Devolvé solo el objeto JSON corregido."}]
    return {"objeto": None, "errores": errores, **metricas}


SIN_LLAMADA = {"intentos": 0, "tokens_entrada": 0, "tokens_salida": 0, "latencia_ms": 0.0}


def _cerrar(resultado: dict, metricas: dict, modelo: Optional[str]) -> dict:
    """Completa métricas y costo, y deja el resultado en registros/rag.jsonl. modelo=None: no se llamó al modelo."""
    entrada_usd, salida_usd = precios(modelo) if modelo else (0.0, 0.0)
    resultado.update({k: metricas[k] for k in ("intentos", "tokens_entrada", "tokens_salida")})
    resultado["latencia_ms"] = round(metricas["latencia_ms"], 1)
    resultado["costo_usd"] = round(metricas["tokens_entrada"] / 1e6 * entrada_usd
                                   + metricas["tokens_salida"] / 1e6 * salida_usd, 6)
    resultado["modelo"] = modelo or "(sin llamada al modelo)"
    carpeta = RAIZ / "registros"
    carpeta.mkdir(exist_ok=True)
    with open(carpeta / "rag.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps({"momento": datetime.now(timezone.utc).isoformat(), **resultado},
                           ensure_ascii=False, default=str) + "\n")
    return resultado


def _fuentes(fragmentos: List[dict], citadas: List[str]) -> List[dict]:
    return [{"documento": f["documento"], "fragmento_id": f["fragmento_id"], "seccion": f["seccion"]}
            for f in fragmentos if f["fragmento_id"] in citadas]


def responder(entrada: Entrada, usuario: str, k: int = 4, config: str = CONFIG_POR_DEFECTO,
              proveedor=None, embeddings=None, ruta_db: Optional[Path] = None) -> dict:
    """Diagnostica el mensaje de la Entrada usando solo los fragmentos que el usuario puede ver.

    Devuelve la Salida de la Pre-entrega 2 más la lista de fuentes. Si no hay fragmentos, no llama
    al modelo y devuelve requiere_humano = true.
    """
    # Dos búsquedas, las dos con el filtro de permisos del usuario:
    # 1) con el mensaje, solo en los documentos generales (cliente "todos"): trae las reglas de la guía;
    # 2) con el prompt de la campaña, en los documentos de ese cliente: trae su ficha y los prompts de referencia.
    fragmentos = buscar(entrada.mensaje, usuario, k, config, cliente="todos", embeddings=embeddings, ruta_db=ruta_db)
    vistos = {f["fragmento_id"] for f in fragmentos}
    fragmentos += [f for f in buscar((entrada.prompt_campania or entrada.mensaje)[:1500], usuario, 2, config,
                                     cliente=entrada.cliente.value, embeddings=embeddings, ruta_db=ruta_db)
                   if f["fragmento_id"] not in vistos]
    resultado = {"id_mensaje": entrada.id_mensaje, "usuario": usuario, "config": config,
                 "fragmentos_recuperados": [f["fragmento_id"] for f in fragmentos]}
    if not fragmentos:
        resultado.update({"estado": "sin_evidencia", "requiere_humano": True, "salida": None, "fuentes": [],
                          "detalle": "No hay fragmentos que este usuario pueda ver para este mensaje"})
        return _cerrar(resultado, SIN_LLAMADA, None)
    modelo_llm = crear_modelo(proveedor)
    datos = entrada.model_dump(mode="json")
    contenido = cargar_prompt("consulta_rag_v1.txt").format(
        fragmentos=bloque_fragmentos(fragmentos), id_mensaje=datos["id_mensaje"], cliente=datos["cliente"],
        paso=datos["paso"], prompt_campania=datos["prompt_campania"] or "(no disponible)",
        datos_contacto=datos["datos_contacto"] or "(no disponible)", mensaje=datos["mensaje"])
    contexto = {"ids": [f["fragmento_id"] for f in fragmentos], "textos": bloque_fragmentos(fragmentos)}
    try:
        r = _llamar_validando(modelo_llm, cargar_prompt("diagnostico_rag_v1.txt"), contenido, SalidaRAG, contexto)
    except ErrorProveedor as e:
        resultado.update({"estado": "error", "tipo_error": e.tipo, "detalle": e.detalle, "requiere_humano": True})
        return _cerrar(resultado, {"intentos": 1, "tokens_entrada": 0, "tokens_salida": 0, "latencia_ms": 0.0},
                       modelo_llm.modelo)
    salida = r["objeto"]
    if salida is None:
        resultado.update({"estado": "error", "tipo_error": "salida_invalida", "requiere_humano": True,
                          "campos_fallidos": r["errores"],
                          "detalle": "La salida no cumplió el contrato después del reintento; se deriva a revisión humana"})
    else:
        if salida.confianza < UMBRAL_REVISION_HUMANA:
            salida.requiere_humano = True
        resultado.update({"estado": "ok", "requiere_humano": salida.requiere_humano,
                          "salida": salida.model_dump(mode="json", exclude={"fuentes"}),
                          "fuentes": _fuentes(fragmentos, salida.fuentes)})
    return _cerrar(resultado, r, modelo_llm.modelo)


def preguntar(pregunta: str, usuario: str, k: int = 4, config: str = CONFIG_POR_DEFECTO,
              proveedor=None, embeddings=None, ruta_db: Optional[Path] = None) -> dict:
    """Responde una pregunta solo con los fragmentos que el usuario puede ver, citando las fuentes."""
    fragmentos = buscar(pregunta, usuario, k, config, embeddings=embeddings, ruta_db=ruta_db)
    resultado = {"pregunta": pregunta, "usuario": usuario, "config": config,
                 "fragmentos_recuperados": [f["fragmento_id"] for f in fragmentos]}
    if not fragmentos:
        resultado.update({"estado": "sin_evidencia", "requiere_humano": True, "respuesta": None, "fuentes": [],
                          "detalle": "No hay fragmentos que este usuario pueda ver"})
        return _cerrar(resultado, SIN_LLAMADA, None)
    modelo_llm = crear_modelo(proveedor)
    contenido = cargar_prompt("pregunta_rag_v1.txt").format(fragmentos=bloque_fragmentos(fragmentos),
                                                             pregunta=pregunta)
    contexto = {"ids": [f["fragmento_id"] for f in fragmentos]}
    try:
        r = _llamar_validando(modelo_llm, cargar_prompt("sistema_pregunta_rag_v1.txt"), contenido,
                              RespuestaRAG, contexto)
    except ErrorProveedor as e:
        resultado.update({"estado": "error", "tipo_error": e.tipo, "detalle": e.detalle, "requiere_humano": True})
        return _cerrar(resultado, {"intentos": 1, "tokens_entrada": 0, "tokens_salida": 0, "latencia_ms": 0.0},
                       modelo_llm.modelo)
    obj = r["objeto"]
    if obj is None:
        resultado.update({"estado": "error", "tipo_error": "salida_invalida", "requiere_humano": True,
                          "campos_fallidos": r["errores"]})
    else:
        requiere = obj.requiere_humano or obj.confianza < UMBRAL_REVISION_HUMANA
        resultado.update({"estado": "ok", "respuesta": obj.respuesta, "confianza": obj.confianza,
                          "requiere_humano": requiere, "fuentes": _fuentes(fragmentos, obj.fuentes)})
    return _cerrar(resultado, r, modelo_llm.modelo)


# ---------------------------------------------------------------------------
# Línea de comandos
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Busca y responde con los documentos del caso")
    parser.add_argument("--usuario", required=True, help="tomas (SDR), carla (team lead) o ivan (producto)")
    parser.add_argument("--config", default=CONFIG_POR_DEFECTO, choices=list(CONFIGS))
    grupo = parser.add_mutually_exclusive_group(required=True)
    grupo.add_argument("--buscar", help="consulta para ver los fragmentos que devuelve la búsqueda")
    grupo.add_argument("--preguntar", help="pregunta para responder con fuentes")
    grupo.add_argument("--responder", metavar="ID", help="diagnosticar un mensaje de datos/consultas.json con fuentes")
    parser.add_argument("--modo", default="hibrida", choices=["hibrida", "vectorial", "bm25"])
    parser.add_argument("-k", type=int, default=3)
    args = parser.parse_args()
    try:
        if args.buscar:
            salida = buscar(args.buscar, args.usuario, args.k, args.config, args.modo)
            for f in salida:
                f["texto"] = f["texto"][:160] + ("…" if len(f["texto"]) > 160 else "")
        elif args.preguntar:
            salida = preguntar(args.preguntar, args.usuario, config=args.config)
        else:
            datos = next((c for c in cargar_consultas(RAIZ / "datos" / "consultas.json")
                          if c.get("id_mensaje") == args.responder), None)
            if datos is None:
                sys.exit(f"No encontré el mensaje {args.responder}")
            entrada, error = armar_entrada(datos)
            salida = error or responder(entrada, args.usuario, config=args.config)
    except ErrorProveedor as e:
        salida = {"estado": "error", "tipo_error": e.tipo, "detalle": e.detalle}
    print(json.dumps(salida, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
