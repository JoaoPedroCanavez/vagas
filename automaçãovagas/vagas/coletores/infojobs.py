from __future__ import annotations

from urllib.parse import urljoin

from .base import Coletor, data_iso, sopa, texto_de
from ..modelo import Vaga, detectar_modalidade

BASE = "https://www.infojobs.com.br"


class InfoJobs(Coletor):
    nome = "infojobs"

    def buscar(self, termo):
        vistos: set[str] = set()
        for pagina in range(1, self.max_paginas + 1):
            html = self.http.texto(f"{BASE}/empregos.aspx", {"palabra": termo, "page": pagina})
            cards = sopa(html).select("div.js_rowCard")
            novos = 0
            for card in cards:
                alvo = card.select_one(".js_vacancyLoad[data-id]")
                if alvo is None or alvo["data-id"] in vistos:
                    continue
                vistos.add(alvo["data-id"])
                novos += 1
                yield self._ler(card, alvo)
            if not novos:  # página vazia ou repetida: acabou
                break

    def _ler(self, card, alvo) -> Vaga:
        titulo = texto_de(card.select_one(".js_vacancyTitle"))
        data = card.select_one(".js_date[data-value]")

        empresa = ""
        bloco_empresa = card.select_one(".d-flex.align-items-baseline")
        if bloco_empresa:
            nomes = bloco_empresa.select("div.text-body")
            empresa = texto_de(nomes[-1]) if nomes else ""

        local = ""
        for div in card.select("div.mb-8"):
            if div.find("svg") is None:
                for extra in div.select("[hidden]"):
                    extra.decompose()
                local = texto_de(div)
                break

        salario, modalidade_txt, outros = "", "", []
        for item in card.select("div.d-inline-flex > div"):
            uso = item.select_one("use")
            icone = (uso.get("xlink:href") or uso.get("href") or "") if uso else ""
            valor = texto_de(item)
            if icone == "#money":
                salario = valor
            elif icone == "#buildings":
                modalidade_txt = valor
            elif valor:
                outros.append(valor)

        resumo = texto_de(card.select_one(".text-medium.small:not(.text-nowrap)"))
        return Vaga(
            fonte=self.nome,
            id_externo=alvo["data-id"],
            titulo=titulo,
            url=urljoin(BASE, alvo.get("data-href") or ""),
            empresa=empresa,
            local=local,
            modalidade=detectar_modalidade(modalidade_txt) or detectar_modalidade(titulo, local),
            salario=salario,
            tags=outros,
            descricao=resumo,
            publicada_em=data_iso(data["data-value"]) if data else None,
        )
