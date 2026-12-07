from __future__ import annotations

from urllib.parse import urljoin

from .base import Coletor, data_relativa, slug, sopa, texto_de
from ..modelo import Vaga, detectar_modalidade, limpar

BASE = "https://www.catho.com.br"


class Catho(Coletor):
    nome = "catho"

    def buscar(self, termo):
        url = f"{BASE}/vagas/{slug(termo)}/"
        for pagina in range(1, self.max_paginas + 1):
            html = self.http.texto(url, {"page": pagina} if pagina > 1 else None)
            itens = sopa(html).select("li[data-offer-item]")
            if not itens:
                break
            for li in itens:
                link = li.select_one("h2 a[href]")
                if link is None:
                    continue
                titulo = texto_de(link)
                local = ""
                salario = ""
                for p in li.select("article p"):
                    if p.select_one(".i_job_location"):
                        # "<strong>1 vaga</strong> - Belo Horizonte"
                        forte = p.find("strong")
                        if forte:
                            forte.extract()
                        local = limpar(texto_de(p).lstrip("- "))
                    elif p.select_one(".i_salary"):
                        salario = texto_de(p)
                empresa = texto_de(li.select_one("article p.mb-2 span"))
                yield Vaga(
                    fonte=self.nome,
                    id_externo=li["data-offer-item"],
                    titulo=titulo,
                    url=urljoin(BASE, link["href"]),
                    empresa=empresa,
                    local=local,
                    modalidade=detectar_modalidade(titulo, local),
                    salario=salario,
                    publicada_em=data_relativa(texto_de(li.select_one("span.tag"))),
                )
