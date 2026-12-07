from __future__ import annotations

from .base import Coletor, sopa, texto_de
from ..modelo import Vaga, detectar_modalidade

BASE = "https://br.indeed.com"


class Indeed(Coletor):
    """O Indeed bloqueia clientes automatizados (HTTP 403).

    Este coletor faz só uma requisição comum; se for bloqueado, registra o erro e segue.
    Não há contorno de proteção anti-bot. Alternativa: importar os alertas de vaga por e-mail.
    """

    nome = "indeed"

    def buscar(self, termo):
        for pagina in range(self.max_paginas):
            html = self.http.texto(f"{BASE}/jobs", {"q": termo, "start": pagina * 10})
            cards = sopa(html).select("a[data-jk]")
            if not cards:
                break
            for a in cards:
                card = a.find_parent("div", class_="job_seen_beacon") or a
                titulo = texto_de(a)
                local = texto_de(card.select_one("[data-testid='text-location']"))
                yield Vaga(
                    fonte=self.nome,
                    id_externo=a["data-jk"],
                    titulo=titulo,
                    url=f"{BASE}/viewjob?jk={a['data-jk']}",
                    empresa=texto_de(card.select_one("[data-testid='company-name']")),
                    local=local,
                    modalidade=detectar_modalidade(local, titulo),
                )
