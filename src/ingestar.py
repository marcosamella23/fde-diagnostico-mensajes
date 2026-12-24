"""Ingesta de los documentos del caso en ChromaDB (un solo comando).

Lee docs/, limpia y fragmenta cada documento con las dos configuraciones (por secciones y de
tamaño fijo), vectoriza los fragmentos y los guarda en ChromaDB con sus metadatos: documento,
sección, cliente y roles que pueden leerlo.

Uso:
    python src/ingestar.py                  # las dos configuraciones
    python src/ingestar.py --config fijo    # una sola
"""

import argparse
import json
import time
from collections import Counter

from proveedores import ErrorProveedor
from rag import CARPETA_DOCS, CONFIGS, crear_embeddings, ingestar, leer_documento


def main():
    parser = argparse.ArgumentParser(description="Ingesta los documentos del caso en ChromaDB")
    parser.add_argument("--config", choices=list(CONFIGS), help="por defecto, las dos")
    args = parser.parse_args()
    configs = [args.config] if args.config else list(CONFIGS)

    try:
        embeddings = crear_embeddings()
    except ErrorProveedor as e:
        raise SystemExit(f"Error de configuración: {e.detalle}")
    docs = sorted(CARPETA_DOCS.glob("*.md"))
    print(f"Documentos en {CARPETA_DOCS.name}/: {len(docs)}  |  embeddings: {embeddings.nombre}"
          + (f" ({embeddings.modelo})" if hasattr(embeddings, "modelo") else ""))
    for ruta in docs:
        d = leer_documento(ruta)
        print(f"  - {d['documento']:<34} cliente={d['cliente']:<11} roles={','.join(d['roles'])}")

    for config in configs:
        inicio = time.perf_counter()
        coleccion = ingestar(CARPETA_DOCS, config, embeddings)
        datos = coleccion.get(include=["metadatas", "documents"])
        por_doc = Counter(m["documento"] for m in datos["metadatas"])
        largos = [len(t) for t in datos["documents"]]
        print(f"\nConfiguración '{config}' {CONFIGS[config]}: {len(datos['ids'])} fragmentos en la colección "
              f"{coleccion.name} ({time.perf_counter() - inicio:.1f} s)")
        print(f"  largo de los fragmentos: mínimo {min(largos)}, promedio {sum(largos) // len(largos)}, "
              f"máximo {max(largos)} caracteres")
        for doc, n in sorted(por_doc.items()):
            print(f"  {doc:<34} {n:>3} fragmentos")

    # Ejemplo de metadatos de un fragmento (la regla R05 de la guía, configuración por secciones).
    if "secciones" in configs:
        from rag import obtener_coleccion
        col = obtener_coleccion("secciones", embeddings)
        todos = col.get(include=["metadatas", "documents"])
        for i, m, t in zip(todos["ids"], todos["metadatas"], todos["documents"]):
            if m["seccion"].startswith("R05"):
                print("\nEjemplo de fragmento y sus metadatos:")
                orden = ["documento", "seccion", "cliente", "roles", "rol_sdr", "rol_team_lead", "rol_producto",
                         "titulo", "config", "orden"]
                meta = {c: m[c] for c in orden if c in m}
                print(json.dumps({"fragmento_id": i, "metadatos": meta, "texto": t[:140] + "…"},
                                 ensure_ascii=False, indent=2))
                break


if __name__ == "__main__":
    main()
