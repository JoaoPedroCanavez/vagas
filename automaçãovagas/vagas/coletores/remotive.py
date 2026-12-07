from __future__ import annotations

from .base import Coletor, data_iso, html_para_texto
from ..modelo import Vaga, limpar

URL = "https://remotive.com/api/remote-jobs"


class Remotive(Coletor):
    """API pública de vagas remotas (internacionais). Pede para manter o link de volta."""

    nome = "remotive"
    filtra_no_site = False  # a busca do Remotive é solta; o termo é conferido no texto
    idioma = "en"           # recebe os termos_en das categorias (vagas internacionais)

    def buscar(self, termo):
        dados = self.http.json(URL, {"search": termo, "limit": 100})
        for j in dados.get("jobs") or []:
            yield Vaga(
                fonte=self.nome,
                id_externo=str(j["id"]),
                titulo=limpar(j.get("title")),
                url=j.get("url") or "",
                empresa=limpar(j.get("company_name")),
                local=limpar(j.get("candidate_required_location")),
                modalidade="remoto",
                salario=limpar(j.get("salary")),
                contrato=limpar((j.get("job_type") or "").replace("_", " ")),
                tags=list(j.get("tags") or [])[:15],
                descricao=html_para_texto(j.get("description") or ""),
                publicada_em=data_iso(j.get("publication_date")),
            )
