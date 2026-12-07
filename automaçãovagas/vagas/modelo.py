from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class Vaga:
    fonte: str
    id_externo: str
    titulo: str
    url: str
    empresa: str = ""
    local: str = ""
    modalidade: str = ""  # remoto | hibrido | presencial | ""
    salario: str = ""
    nivel: str = ""
    contrato: str = ""
    tags: list[str] = field(default_factory=list)
    descricao: str = ""
    publicada_em: datetime | None = None
    termo: str = ""
    categoria: str = ""    # chave de config.yaml > categorias ("" = fora das categorias)
    senioridade: str = ""  # "junior", "pleno", "senior" ou combinação "junior,pleno"; "" = não informado


def normalizar(texto: str) -> str:
    """Minúsculas, sem acentos e com espaços simples: usado em comparações."""
    texto = unicodedata.normalize("NFKD", texto or "")
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", texto).strip().lower()


def limpar(texto: str | None) -> str:
    return re.sub(r"\s+", " ", texto or "").strip()


def detectar_modalidade(*textos: str) -> str:
    t = normalizar(" ".join(x for x in textos if x))
    if re.search(r"\bhibrid|\bhybrid", t):
        return "hibrido"
    if re.search(r"\bremot|home ?office|\bremote|100% remoto|anywhere", t):
        return "remoto"
    if re.search(r"\bpresencial|on-?site", t):
        return "presencial"
    return ""
