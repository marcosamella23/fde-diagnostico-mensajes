"""Tests de permisos del RAG: uno por cada rol de la ficha (SDR, team lead y producto) y dos generales.

Corren sin red ni clave: usan embeddings y modelo simulados sobre una base temporal de ChromaDB.
El modelo "espía" guarda cada prompt que se le manda, para comprobar que un documento restringido
no aparece ni en los resultados ni dentro del prompt.

    python -m pytest -v tests
"""

import pytest

import rag
from motor import Entrada


class ModeloEspia(rag.ProveedorSimuladoRAG):
    def __init__(self):
        self.prompts = []

    def generar(self, sistema, mensajes):
        self.prompts.append(sistema + "\n" + "\n".join(m["content"] for m in mensajes))
        return super().generar(sistema, mensajes)


@pytest.fixture(scope="module")
def base(tmp_path_factory):
    ruta = tmp_path_factory.mktemp("chroma")
    embeddings = rag.EmbeddingsSimulado()
    rag.ingestar(rag.CARPETA_DOCS, "secciones", embeddings, ruta_db=ruta)
    return {"embeddings": embeddings, "ruta_db": ruta}


def documentos(fragmentos):
    return {f["documento"] for f in fragmentos}


# Textos que solo están en los documentos restringidos para un SDR como Tomás (y no en las preguntas):
# el identificador de sus fragmentos y frases propias de cada documento.
MARCAS_PROBLEMAS = ["problemas_conocidos#", "Nick Varga", "Documento interno de producto"]
MARCAS_CONECTA = ["cliente_conecta#", "detrás del login de la empresa", "Alan Price sobre cómo asegurar"]


def test_rol_sdr_no_recibe_documentos_restringidos_ni_en_resultados_ni_en_el_prompt(base):
    """Tomás (SDR de Nubaria y Brújula AI) no puede ver los problemas conocidos ni la ficha de Conecta."""
    for consulta in ["¿Qué pasó con el follow up PC-02 que salió con los datos de otro contacto?",
                     "¿Cuál es la propuesta de valor de Faro para Conecta y el webinar de Alan Price?"]:
        fragmentos = rag.buscar(consulta, "tomas", k=20, **base)
        assert fragmentos, "debería recibir fragmentos de los documentos que sí puede ver"
        assert "problemas_conocidos.md" not in documentos(fragmentos)
        assert "cliente_conecta.md" not in documentos(fragmentos)

        espia = ModeloEspia()
        resultado = rag.preguntar(consulta, "tomas", k=20, proveedor=espia, **base)
        assert resultado["estado"] == "ok"
        prompt = espia.prompts[0]
        for marca in MARCAS_PROBLEMAS + MARCAS_CONECTA:
            assert marca not in prompt, f"'{marca}' llegó al prompt de un SDR sin permiso"


def test_rol_sdr_diagnostico_de_un_cliente_ajeno_solo_usa_la_guia_general(base):
    """Si Tomás diagnostica un mensaje de Conecta, el prompt solo lleva documentos generales."""
    entrada = Entrada(id_mensaje="MSG-0099", cliente="conecta", paso=1,
                      mensaje="Hi Dan, would a short walkthrough of the platform be useful before year-end?",
                      prompt_campania="Present the product to people who registered for the webinar.")
    espia = ModeloEspia()
    resultado = rag.responder(entrada, "tomas", proveedor=espia, **base)
    recuperados = resultado["fragmentos_recuperados"]
    assert recuperados and all(f.startswith("guia_") for f in recuperados)
    for marca in MARCAS_CONECTA + MARCAS_PROBLEMAS:
        assert marca not in espia.prompts[0]


def test_rol_team_lead_ve_los_problemas_conocidos_y_todos_los_clientes(base):
    """Carla (team lead) recupera el documento interno y la ficha de un cliente que no es de Tomás."""
    assert "problemas_conocidos.md" in documentos(
        rag.buscar("¿Qué pasó con el follow up PC-02 que salió con los datos de otro contacto?", "carla", k=5, **base))
    assert "cliente_conecta.md" in documentos(
        rag.buscar("¿Qué hace Faro, el producto de Conecta?", "carla", k=5, **base))


def test_rol_producto_ve_los_problemas_conocidos(base):
    """Iván (producto) recupera los problemas conocidos y los recibe en el prompt."""
    espia = ModeloEspia()
    resultado = rag.preguntar("¿Qué es el problema PC-03 de los cierres con día y hora?", "ivan", k=5,
                              proveedor=espia, **base)
    assert any(f.startswith("problemas_conocidos#") for f in resultado["fragmentos_recuperados"])
    assert "problemas_conocidos#" in espia.prompts[0]


def test_usuario_desconocido_no_recibe_nada_y_no_se_llama_al_modelo(base):
    espia = ModeloEspia()
    assert rag.buscar("reglas de la guía", "desconocido", k=5, **base) == []
    resultado = rag.preguntar("¿Qué dice la regla R05?", "desconocido", proveedor=espia, **base)
    assert resultado["requiere_humano"] is True and resultado["estado"] == "sin_evidencia"
    assert espia.prompts == []


def test_el_filtro_de_permisos_va_dentro_de_la_consulta_a_chromadb(base, monkeypatch):
    """Cada consulta a la base (vectorial y la que arma el índice BM25) lleva el `where` del usuario."""
    llamadas = []
    original = rag.obtener_coleccion

    class ColeccionEspia:
        def __init__(self, coleccion):
            self._c = coleccion

        def get(self, **kw):
            llamadas.append(("get", kw.get("where")))
            return self._c.get(**kw)

        def query(self, **kw):
            llamadas.append(("query", kw.get("where")))
            return self._c.query(**kw)

    monkeypatch.setattr(rag, "obtener_coleccion", lambda *a, **kw: ColeccionEspia(original(*a, **kw)))
    rag.buscar("¿Qué dice la regla R12?", "tomas", k=3, **base)
    esperado = rag.filtro_permisos("tomas")
    assert {tipo for tipo, _ in llamadas} == {"get", "query"}
    assert all(where == esperado for _, where in llamadas)
    assert {"rol_sdr": True} in esperado["$and"]
