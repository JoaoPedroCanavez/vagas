from __future__ import annotations

import re
from urllib.parse import urljoin

from .base import Coletor, sopa, texto_de
from ..filtros import casa_termo
from ..modelo import Vaga, detectar_modalidade

BASE = "https://programathor.com.br"

# Ícone (classe Font Awesome) -> campo da vaga
ICONES = {
    "fa-briefcase": "empresa",
    "fa-map-marker-alt": "local",
    "fa-chart-bar": "nivel",
    "fa-file-alt": "contrato",
    "fa-money-bill-alt": "salario",
    "fa-money-bill": "salario",
    "fa-money-bill-wave": "salario",
}


class Programathor(Coletor):
    """Não tem busca livre: lê a listagem geral e casa os termos localmente."""

    nome = "programathor"
    filtra_no_site = False

    def coletar(self, termos):
        vistos = set()
        paginas = self.max_paginas * 2
        try:
            for pagina in range(1, paginas + 1):
                self.avisar(pagina - 1, paginas, f"listagem, página {pagina}")
                html = self.http.texto(f"{BASE}/jobs", {"page": pagina})
                cards = sopa(html).select("div.cell-list > a[href^='/jobs/']")
                if not cards:
                    break
                for a in cards:
                    vaga = self._ler(a)
                    if vaga.id_externo in vistos:
                        continue
                    vistos.add(vaga.id_externo)
                    termo = next((t for t in termos if casa_termo(vaga, t)), None)
                    if termo:
                        vaga.termo = termo
                        yield vaga
        except Exception as e:
            self.erros.append(f"{type(e).__name__}: {e}")

    def _ler(self, a) -> Vaga:
        href = a["href"]
        m = re.match(r"/jobs/(\d+)", href)
        campos: dict[str, str] = {}
        for span in a.select(".cell-list-content-icon span"):
            icone = span.find("i")
            classes = icone.get("class", []) if icone else []
            campo = next((ICONES[c] for c in classes if c in ICONES), None)
            if campo:
                campos[campo] = texto_de(span)
        titulo = texto_de(a.select_one("h3"))
        local = campos.get("local", "")
        return Vaga(
            fonte=self.nome,
            id_externo=m.group(1) if m else href,
            titulo=titulo,
            url=urljoin(BASE, href),
            empresa=campos.get("empresa", ""),
            local=local,
            modalidade=detectar_modalidade(local, titulo),
            salario=campos.get("salario", ""),
            nivel=campos.get("nivel", ""),
            contrato=campos.get("contrato", ""),
            tags=[texto_de(t) for t in a.select(".tag-list")],
        )
