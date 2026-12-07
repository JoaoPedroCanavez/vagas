from __future__ import annotations

import re
from urllib.parse import urlparse

from .base import Coletor, data_iso, sopa, texto_de
from ..modelo import Vaga, detectar_modalidade

URL = "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"
BRASIL = "106057199"
# f_WT do LinkedIn: 1 presencial, 2 remoto, 3 híbrido
MODALIDADE_WT = {"presencial": "1", "remoto": "2", "hibrido": "3"}


class LinkedIn(Coletor):
    """Listagem pública (sem login). O LinkedIn limita requisições: use poucas páginas."""

    nome = "linkedin"

    def __init__(self, http, opcoes, max_paginas):
        super().__init__(http, opcoes, max_paginas)
        http.definir_atraso("www.linkedin.com", float(self.opcoes.get("atraso_segundos", 4)))

    def buscar(self, termo):
        inicio = 0
        for _ in range(self.max_paginas):
            params = {
                "keywords": termo,
                "geoId": str(self.opcoes.get("geo_id", BRASIL)),
                "start": inicio,
            }
            if self.opcoes.get("ultimos_dias"):
                params["f_TPR"] = f"r{int(self.opcoes['ultimos_dias']) * 86400}"
            if self.opcoes.get("modalidades"):
                params["f_WT"] = ",".join(
                    MODALIDADE_WT[m] for m in self.opcoes["modalidades"] if m in MODALIDADE_WT
                )
            html = self.http.texto(URL, params)
            cards = sopa(html).select("div.base-card[data-entity-urn]")
            if not cards:
                break
            for card in cards:
                id_ = card["data-entity-urn"].rsplit(":", 1)[-1]
                link = card.select_one("a.base-card__full-link")
                url = link["href"] if link else f"https://www.linkedin.com/jobs/view/{id_}"
                url = urlparse(url)._replace(query="").geturl()
                local = texto_de(card.select_one(".job-search-card__location"))
                titulo = texto_de(card.select_one(".base-search-card__title"))
                tempo = card.select_one("time[datetime]")
                salario = texto_de(card.select_one(".job-search-card__salary-info"))
                yield Vaga(
                    fonte=self.nome,
                    id_externo=id_,
                    titulo=titulo,
                    url=url,
                    empresa=texto_de(card.select_one(".base-search-card__subtitle")),
                    local=local,
                    modalidade=detectar_modalidade(local, titulo),
                    salario=salario,
                    publicada_em=data_iso(tempo["datetime"]) if tempo else None,
                )
            inicio += len(cards)
