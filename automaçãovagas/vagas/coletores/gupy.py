from __future__ import annotations

from .base import Coletor, data_iso, html_para_texto
from ..modelo import Vaga, limpar

URL = "https://portal.gupy.io/api/job-search/jobs"
POR_PAGINA = 50

MODALIDADE = {"remote": "remoto", "hybrid": "hibrido", "on-site": "presencial"}
TIPO = {
    "vacancy_type_effective": "Efetivo",
    "vacancy_type_internship": "Estágio",
    "vacancy_type_temporary": "Temporário",
    "vacancy_type_apprentice": "Jovem aprendiz",
    "vacancy_type_talent_pool": "Banco de talentos",
    "vacancy_legal_entity": "PJ",
    "vacancy_type_associate": "Associado",
    "vacancy_type_trainee": "Trainee",
    "vacancy_type_autonomous": "Autônomo",
    "vacancy_type_freelancer": "Freelancer",
    "vacancy_type_volunteer": "Voluntário",
    "vacancy_type_summer": "Summer",
}


class Gupy(Coletor):
    nome = "gupy"

    def buscar(self, termo):
        offset = 0
        for _ in range(self.max_paginas):
            dados = self.http.json(URL, {"jobName": termo, "limit": POR_PAGINA, "offset": offset})
            itens = dados.get("data") or []
            for j in itens:
                local = " - ".join(x for x in (j.get("city"), j.get("state")) if x)
                yield Vaga(
                    fonte=self.nome,
                    id_externo=str(j["id"]),
                    titulo=limpar(j.get("name")),
                    url=j.get("jobUrl") or "",
                    empresa=limpar(j.get("careerPageName")),
                    local=local,
                    modalidade=MODALIDADE.get(j.get("workplaceType") or "", ""),
                    contrato=TIPO.get(j.get("type") or "", ""),
                    descricao=html_para_texto(j.get("description") or ""),
                    publicada_em=data_iso(j.get("publishedDate")),
                )
            total = (dados.get("pagination") or {}).get("total", 0)
            offset += len(itens)
            if not itens or offset >= total:
                break
