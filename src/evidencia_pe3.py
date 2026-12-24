"""Evidencia de la Pre-entrega 3: búsqueda híbrida contra vectorial, medición top-k y respuestas con fuentes.

Necesita las colecciones ya creadas (python src/ingestar.py). Escribe todo en resultados/pe3/:
    hibrida.md                 consultas exactas donde se compara la búsqueda híbrida con la solo vectorial
    medicion_topk.md / .json   las 10 preguntas de prueba con las dos configuraciones de fragmentado
    respuesta_con_fuentes.json diagnóstico de un mensaje real con sus fuentes
    requiere_humano.json       pregunta que los documentos que el usuario puede ver no responden

Uso:
    python src/evidencia_pe3.py
"""

import json

from motor import RAIZ, armar_entrada, cargar_consultas
from proveedores import ErrorProveedor
from rag import CONFIGS, buscar, crear_embeddings, preguntar, responder

SALIDA = RAIZ / "resultados" / "pe3"
K = 3

# Consultas con un código o un nombre exacto. "esperado" es el documento y el texto que tiene
# que estar en la sección del fragmento correcto.
CONSULTAS_EXACTAS = [
    # Códigos que están en el título de la sección
    {"consulta": "¿Qué dice la regla R05?", "usuario": "carla", "documento": "guia_buenas_practicas.md", "seccion": "R05"},
    {"consulta": "R14", "usuario": "carla", "documento": "guia_buenas_practicas.md", "seccion": "R14"},
    {"consulta": "¿Qué es el problema PC-03?", "usuario": "carla", "documento": "problemas_conocidos.md", "seccion": "PC-03"},
    {"consulta": "PC-04", "usuario": "carla", "documento": "problemas_conocidos.md", "seccion": "PC-04"},
    {"consulta": "¿Qué es la campaña NUB-EVT-1209?", "usuario": "carla", "documento": "cliente_nubaria.md", "seccion": "NUB-EVT-1209"},
    {"consulta": "¿Qué pide el paso 11 de la campaña BRJ-VPS-NA?", "usuario": "carla",
     "documento": "prompts_referencia_vp_sales.md", "seccion": "Paso 11"},
    # Nombres y frases exactas que solo aparecen dentro del texto
    {"consulta": "Nick Varga", "usuario": "carla", "documento": "problemas_conocidos.md", "seccion": "PC-02"},
    {"consulta": "¿Qué pasó con el mensaje de Nick Varga?", "usuario": "carla", "documento": "problemas_conocidos.md", "seccion": "PC-02"},
    {"consulta": "Brightlane", "usuario": "tomas", "documento": "prompts_referencia_vp_sales.md", "seccion": "Paso 5"},
    {"consulta": "Find Email", "usuario": "tomas", "documento": "guia_secuencia_email.md", "seccion": "operativas"},
    {"consulta": "ahumador", "usuario": "tomas", "documento": "cliente_nubaria.md", "seccion": "NUB-EVT-1209"},
    {"consulta": "The Yard", "usuario": "tomas", "documento": "cliente_nubaria.md", "seccion": "NUB-EVT-1209"},
    {"consulta": "Alan Price", "usuario": "carla", "documento": "cliente_conecta.md", "seccion": "CON-WEB-07"},
    {"consulta": "Tuesday at 2 p.m. ET", "usuario": "carla", "documento": "problemas_conocidos.md", "seccion": "PC-03"},
    {"consulta": "I'd love to connect", "usuario": "tomas", "documento": "guia_buenas_practicas.md", "seccion": "R16"},
    {"consulta": "end-to-end solution", "usuario": "tomas", "documento": "guia_secuencia_email.md", "seccion": "Paso 3"},
    {"consulta": "Scheduled", "usuario": "tomas", "documento": "guia_buenas_practicas.md", "seccion": "9."},
]


def es_correcto(fragmento: dict, caso: dict) -> bool:
    return fragmento["documento"] == caso["documento"] and (not caso["seccion"] or caso["seccion"] in fragmento["seccion"])


def posicion(fragmentos: list, caso: dict):
    for n, f in enumerate(fragmentos, start=1):
        if es_correcto(f, caso):
            return n
    return None


def demo_hibrida(embeddings) -> list:
    filas = []
    for caso in CONSULTAS_EXACTAS:
        vectorial = buscar(caso["consulta"], caso["usuario"], 10, "secciones", "vectorial", embeddings=embeddings)
        hibrida = buscar(caso["consulta"], caso["usuario"], 10, "secciones", "hibrida", embeddings=embeddings)
        pv, ph = posicion(vectorial, caso), posicion(hibrida, caso)
        filas.append({**caso, "posicion_vectorial": pv, "posicion_hibrida": ph,
                      "vectorial_top3": [f["fragmento_id"] + " (" + f["seccion"] + ")" for f in vectorial[:K]],
                      "hibrida_top3": [f["fragmento_id"] + " (" + f["seccion"] + ")" for f in hibrida[:K]],
                      "hibrida_acierta_y_vectorial_falla": bool(ph and ph <= K and not (pv and pv <= K))})
    return filas


def medir(embeddings) -> dict:
    preguntas = json.loads((RAIZ / "datos" / "preguntas_prueba.json").read_text(encoding="utf-8"))
    resultado = {"k": K, "preguntas": [], "totales": {}}
    for p in preguntas:
        fila = {k: p[k] for k in ("id", "tipo", "usuario", "pregunta", "documento_esperado")}
        for config in CONFIGS:
            hib = buscar(p["pregunta"], p["usuario"], K, config, "hibrida", embeddings=embeddings)
            docs = [f["documento"] for f in hib]
            celda = {"top3": [f["fragmento_id"] for f in hib]}
            if p["tipo"] == "normal":
                vec = buscar(p["pregunta"], p["usuario"], K, config, "vectorial", embeddings=embeddings)
                celda["acierto"] = p["documento_esperado"] in docs
                celda["posicion"] = docs.index(p["documento_esperado"]) + 1 if celda["acierto"] else None
                # Cobertura de la respuesta: qué parte de las frases clave llega en los 3 fragmentos.
                juntos = " ".join(" ".join(f["texto"].split()).lower() for f in hib)
                encontradas = [fr for fr in p["frases_clave"] if " ".join(fr.split()).lower() in juntos]
                celda["frases_encontradas"] = len(encontradas)
                celda["frases_totales"] = len(p["frases_clave"])
                celda["acierto_solo_vectorial"] = p["documento_esperado"] in [f["documento"] for f in vec]
            elif p["tipo"] == "restringida":
                # Para este usuario el documento correcto es "ninguno": acierta si el restringido no aparece.
                celda["acierto"] = p["documento_esperado"] not in docs
            else:
                r = preguntar(p["pregunta"], p["usuario"], k=4, config=config, embeddings=embeddings)
                # Cuenta solo si el sistema contestó bien y derivó; un error de formato no es un acierto.
                celda["acierto"] = r.get("estado") in ("ok", "sin_evidencia") and r.get("requiere_humano") is True
                celda["respuesta"] = r.get("respuesta")
                celda["estado"] = r.get("estado")
            fila[config] = celda
        resultado["preguntas"].append(fila)
    for config in CONFIGS:
        filas = resultado["preguntas"]
        resultado["totales"][config] = {
            "aciertos": sum(f[config]["acierto"] for f in filas),
            "normales": sum(f[config]["acierto"] for f in filas if f["tipo"] == "normal"),
            "normales_solo_vectorial": sum(f[config].get("acierto_solo_vectorial", False) for f in filas
                                           if f["tipo"] == "normal"),
            # Desempate 1: cobertura de la respuesta (frases clave que llegan en el top-3, sobre 18).
            "cobertura": sum(f[config].get("frases_encontradas", 0) for f in filas if f["tipo"] == "normal"),
            "cobertura_total": sum(f[config].get("frases_totales", 0) for f in filas if f["tipo"] == "normal"),
            # Desempate 2: cuántas normales tienen el documento correcto en el primer lugar, y el MRR.
            "top1": sum(1 for f in filas if f["tipo"] == "normal" and f[config].get("posicion") == 1),
            "mrr": round(sum(1 / f[config]["posicion"] for f in filas
                             if f["tipo"] == "normal" and f[config].get("posicion")) / 6, 3),
        }
    t = resultado["totales"]
    clave = lambda c: (t[c]["aciertos"], t[c]["cobertura"], t[c]["top1"], t[c]["mrr"])  # noqa: E731
    ganador = max(CONFIGS, key=clave)
    empate = len({clave(c) for c in CONFIGS}) == 1
    resultado["ganador"] = "empate" if empate else ganador
    return resultado


def marca(v) -> str:
    return "sí" if v else "no"


def escribir_markdown(hibrida: list, medicion: dict) -> None:
    lineas = ["# Búsqueda híbrida contra solo vectorial (configuración por secciones)", "",
              "Posición del fragmento correcto en cada ranking (— si no está entre los 10 primeros).", "",
              "| Consulta | Fragmento esperado | Solo vectorial | Híbrida | ¿Híbrida acierta en top-3 y vectorial no? |",
              "|---|---|---|---|---|"]
    for f in hibrida:
        esperado = f["documento"] + (f" ({f['seccion']})" if f["seccion"] else "")
        lineas.append(f"| {f['consulta']} | {esperado} | {f['posicion_vectorial'] or '—'} | "
                      f"{f['posicion_hibrida'] or '—'} | {marca(f['hibrida_acierta_y_vectorial_falla'])} |")
    lineas += ["", "Top-3 de cada búsqueda:", ""]
    for f in hibrida:
        lineas.append(f"- {f['consulta']}: vectorial {f['vectorial_top3']} / híbrida {f['hibrida_top3']}")
    (SALIDA / "hibrida.md").write_text("\n".join(lineas) + "\n", encoding="utf-8")

    t = medicion["totales"]
    lineas = [f"# Medición top-{K} con las 10 preguntas de prueba", "",
              "Normal: acierta si el documento esperado está entre los 3 primeros. Restringida: acierta si el "
              "documento restringido NO aparece. Sin respuesta: acierta si el sistema devuelve requiere_humano = true.", "",
              "| # | Tipo | Usuario | Pregunta | Documento esperado | Secciones | Fijo |", "|---|---|---|---|---|---|---|"]
    for f in medicion["preguntas"]:
        lineas.append(f"| {f['id']} | {f['tipo']} | {f['usuario']} | {f['pregunta']} | "
                      f"{f['documento_esperado'] or 'ninguno'} | {marca(f['secciones']['acierto'])} | "
                      f"{marca(f['fijo']['acierto'])} |")
    lineas += ["", "Cobertura de la respuesta por pregunta normal (frases clave que llegan en los 3 fragmentos):", ""]
    for f in medicion["preguntas"]:
        if f["tipo"] == "normal":
            lineas.append(f"- {f['id']}: secciones {f['secciones']['frases_encontradas']}/{f['secciones']['frases_totales']}, "
                          f"fijo {f['fijo']['frases_encontradas']}/{f['fijo']['frases_totales']}")
    lineas += ["", "| Configuración | Aciertos top-3 (de 10) | Cobertura de la respuesta | Normales en 1.er lugar (de 6) | MRR normales | Normales solo vectorial top-3 (de 6) |",
               "|---|---|---|---|---|---|"]
    for c in CONFIGS:
        lineas.append(f"| {c} {CONFIGS[c]} | {t[c]['aciertos']} | {t[c]['cobertura']}/{t[c]['cobertura_total']} | "
                      f"{t[c]['top1']} | {t[c]['mrr']} | {t[c]['normales_solo_vectorial']} |")
    lineas += ["", f"Ganador: {medicion['ganador']}"]
    (SALIDA / "medicion_topk.md").write_text("\n".join(lineas) + "\n", encoding="utf-8")


def main():
    SALIDA.mkdir(parents=True, exist_ok=True)
    try:
        embeddings = crear_embeddings()

        print("== Búsqueda híbrida contra solo vectorial ==")
        hibrida = demo_hibrida(embeddings)
        for f in hibrida:
            print(f"{f['consulta']:<50} vectorial: {str(f['posicion_vectorial'] or '—'):>2}  "
                  f"híbrida: {str(f['posicion_hibrida'] or '—'):>2}  "
                  f"{'HÍBRIDA ACIERTA, VECTORIAL FALLA' if f['hibrida_acierta_y_vectorial_falla'] else ''}")

        print(f"\n== Medición top-{K} ==")
        medicion = medir(embeddings)
        for f in medicion["preguntas"]:
            print(f"{f['id']} {f['tipo']:<13} {f['usuario']:<6} secciones: {marca(f['secciones']['acierto']):<3} "
                  f"fijo: {marca(f['fijo']['acierto']):<3} {f['pregunta']}")
        for c, t in medicion["totales"].items():
            print(f"{c}: {t['aciertos']}/10 aciertos top-3 ({t['normales']}/6 normales, cobertura de la respuesta "
                  f"{t['cobertura']}/{t['cobertura_total']}, {t['top1']}/6 en primer lugar, MRR {t['mrr']}; "
                  f"solo vectorial {t['normales_solo_vectorial']}/6)")
        print(f"Ganador: {medicion['ganador']}")
        (SALIDA / "medicion_topk.json").write_text(json.dumps(medicion, ensure_ascii=False, indent=2), encoding="utf-8")
        escribir_markdown(hibrida, medicion)

        print("\n== Respuesta con fuentes: MSG-0003 diagnosticado por Tomás (SDR) ==")
        datos = next(c for c in cargar_consultas(RAIZ / "datos" / "consultas.json") if c["id_mensaje"] == "MSG-0003")
        entrada, _ = armar_entrada(datos)
        r = responder(entrada, "tomas", config="secciones", embeddings=embeddings)
        print(json.dumps(r, ensure_ascii=False, indent=2))
        (SALIDA / "respuesta_con_fuentes.json").write_text(json.dumps(r, ensure_ascii=False, indent=2), encoding="utf-8")

        print("\n== requiere_humano: Tomás pregunta por la ficha de Conecta, que no puede ver ==")
        r = preguntar("¿Cuál es la propuesta de valor de Faro para la campaña de Conecta?", "tomas",
                      config="secciones", embeddings=embeddings)
        print(json.dumps(r, ensure_ascii=False, indent=2))
        (SALIDA / "requiere_humano.json").write_text(json.dumps(r, ensure_ascii=False, indent=2), encoding="utf-8")
    except ErrorProveedor as e:
        raise SystemExit(f"Error ({e.tipo}): {e.detalle}")


if __name__ == "__main__":
    main()
