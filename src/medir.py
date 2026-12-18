"""Corre el motor sobre las consultas de prueba y arma la tabla de medición.

Uso:
    python src/medir.py

Imprime la tabla en la terminal y la guarda en resultados/medicion.md y resultados/medicion.csv.
"""

import csv
import json
import os
from pathlib import Path

from motor import RAIZ, armar_entrada, cargar_consultas, motor

# KPI técnico de la Pre-entrega 1: cobertura de revisión del 100% antes de lanzar una campaña.
# Para que esa cobertura sea viable, revisar una campaña completa (200 mensajes, el tope que usan
# los SDRs) tiene que tardar menos de 10 minutos y costar menos de 1 USD.
MENSAJES_POR_CAMPANIA = 200
META_MINUTOS_POR_CAMPANIA = 10
META_USD_POR_CAMPANIA = 1.0


def main():
    consultas = cargar_consultas(RAIZ / "datos" / "consultas.json")
    filas = []
    for i, datos in enumerate(consultas, start=1):
        entrada, error = armar_entrada(datos)
        r = error or motor(entrada)
        salida = r.get("salida") or {}
        esperado = datos.get("esperado", "-")
        if esperado == "revision_humana":
            coincide = salida.get("requiere_humano") is True
        else:
            coincide = salida.get("categoria") == esperado
        filas.append({
            "n": i,
            "id": datos.get("id_mensaje"),
            "consulta": datos.get("descripcion", ""),
            "valido": "sí" if r.get("estado") == "ok" else f"no ({r.get('tipo_error')})",
            "intentos": r.get("intentos", 0),
            "categoria": salida.get("categoria", "-"),
            "esperado": esperado,
            "coincide": "sí" if coincide else "no",
            "regla": salida.get("regla_guia") or "-",
            "confianza": salida.get("confianza", "-"),
            "humano": salida.get("requiere_humano", "-"),
            "tokens_entrada": r.get("tokens_entrada", 0),
            "tokens_salida": r.get("tokens_salida", 0),
            "costo_usd": r.get("costo_usd", 0.0),
            "latencia_ms": r.get("latencia_ms", 0.0),
        })

    n = len(filas)
    prom = {k: sum(f[k] for f in filas) / n for k in ("tokens_entrada", "tokens_salida", "costo_usd", "latencia_ms")}
    validas = sum(1 for f in filas if f["valido"] == "sí")
    minutos_campania = prom["latencia_ms"] * MENSAJES_POR_CAMPANIA / 1000 / 60
    usd_campania = prom["costo_usd"] * MENSAJES_POR_CAMPANIA
    modelo = os.getenv("MODELO", "gemini-3.1-flash-lite") if os.getenv("PROVEEDOR", "gemini") != "simulado" else "simulado"

    lineas = [
        f"Modelo: {modelo}",
        "",
        "| # | Consulta | ¿Validó? | Intentos | Categoría | Esperado | ¿Coincide? | Regla | Confianza | Humano | Tokens (entrada / salida) | Costo USD | Latencia ms |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for f in filas:
        lineas.append(f"| {f['n']} | {f['consulta']} | {f['valido']} | {f['intentos']} | {f['categoria']} | {f['esperado']} | "
                      f"{f['coincide']} | {f['regla']} | "
                      f"{f['confianza']} | {f['humano']} | {f['tokens_entrada']} / {f['tokens_salida']} | "
                      f"{f['costo_usd']:.6f} | {f['latencia_ms']:.0f} |")
    coinciden = sum(1 for f in filas if f["coincide"] == "sí")
    lineas.append(f"| Prom. | | {validas} de {n} | | | | {coinciden} de {n} | | | | {prom['tokens_entrada']:.0f} / {prom['tokens_salida']:.0f} | "
                  f"{prom['costo_usd']:.6f} | {prom['latencia_ms']:.0f} |")
    lineas += [
        "",
        f"Coincide con la revisión humana en {coinciden} de {n} consultas (\"esperado\" sale de la revisión de cada mensaje; "
        "\"revision_humana\" significa que lo correcto era derivarlo a una persona).",
        f"Revisar una campaña de {MENSAJES_POR_CAMPANIA} mensajes, uno por uno: "
        f"{minutos_campania:.1f} minutos y {usd_campania:.4f} USD.",
        f"Meta para que la cobertura del 100% sea viable: menos de {META_MINUTOS_POR_CAMPANIA} minutos "
        f"y menos de {META_USD_POR_CAMPANIA:.2f} USD por campaña.",
        f"Resultado: tiempo {'cumple' if minutos_campania < META_MINUTOS_POR_CAMPANIA else 'no cumple'}, "
        f"costo {'cumple' if usd_campania < META_USD_POR_CAMPANIA else 'no cumple'}.",
    ]
    texto = "\n".join(lineas)
    print(texto)

    carpeta = RAIZ / "resultados"
    carpeta.mkdir(exist_ok=True)
    (carpeta / "medicion.md").write_text(texto + "\n", encoding="utf-8")
    with open(carpeta / "medicion.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(filas[0].keys()))
        w.writeheader()
        w.writerows(filas)


if __name__ == "__main__":
    main()
