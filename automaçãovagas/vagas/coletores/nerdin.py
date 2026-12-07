from __future__ import annotations

import re
from urllib.parse import urljoin

from .base import Coletor, data_iso, sopa, texto_de
from ..modelo import Vaga, detectar_modalidade

BASE = "https://www.nerdin.com.br/"


class Nerdin(Coletor):
    nome = "nerdin"

    def buscar(self, termo):
        for pagina in range(1, self.max_paginas + 1):
            html = self.http.texto(urljoin(BASE, "vagas.php"), {"busca": termo, "pagina": pagina})
            cards = sopa(html).select("div.vaga-card[data-href]")
            if not cards:
                break
            for card in cards:
                href = card["data-href"]
                m = re.search(r"-(\d+)\.php", href)
                titulo_el = card.select_one(".vaga-titulo")
                for extra in titulo_el.select("span, i") if titulo_el else []:
                    extra.decompose()  # remove selos "Nova", "Urgente"
                titulo = texto_de(titulo_el)
                nivel = texto_de(card.select_one(".vaga-resumo-linha"))
                local = texto_de(card.select_one(".vaga-local-linha"))
                tempo = card.select_one(".vaga-meta-extra time[datetime]")
                yield Vaga(
                    fonte=self.nome,
                    id_externo=m.group(1) if m else href,
                    titulo=titulo,
                    url=urljoin(BASE, href),
                    empresa=texto_de(card.select_one(".vaga-empresa-nome")),
                    local=local,
                    modalidade=detectar_modalidade(titulo, local, nivel),
                    salario=texto_de(card.select_one(".vaga-salario-destaque")),
                    nivel=nivel,
                    tags=[texto_de(a).lstrip("#") for a in card.select(".vaga-hashtags a")],
                    publicada_em=data_iso(tempo["datetime"]) if tempo else None,
                )
