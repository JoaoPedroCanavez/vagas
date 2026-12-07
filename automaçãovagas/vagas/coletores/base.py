from __future__ import annotations

import logging
import re
from collections.abc import Callable, Iterator
from datetime import datetime, timedelta

from bs4 import BeautifulSoup

from ..http import Bloqueado, Http
from ..modelo import Vaga, limpar, normalizar

log = logging.getLogger(__name__)


class Coletor:
    """Base de todos os coletores.

    Subclasses implementam `buscar(termo)`, gerando as vagas de um termo página a página.
    Quem não tem busca por termo no site sobrescreve `coletar` e põe `filtra_no_site = False`,
    para o filtro local exigir o termo no título/tags/descrição.
    Sites internacionais põem `idioma = "en"` e recebem os termos em inglês das categorias.
    """

    nome = ""
    filtra_no_site = True
    idioma = "pt"

    def __init__(self, http: Http, opcoes: dict, max_paginas: int):
        self.http = http
        self.opcoes = opcoes or {}
        self.max_paginas = max(1, int(self.opcoes.get("max_paginas", max_paginas)))
        self.erros: list[str] = []
        # ao_avancar(feito, total, termo): chamado antes de cada termo (progresso no painel)
        self.ao_avancar: Callable[[int, int, str], None] | None = None

    def avisar(self, feito: int, total: int, termo: str) -> None:
        if self.ao_avancar:
            self.ao_avancar(feito, total, termo)

    def buscar(self, termo: str) -> Iterator[Vaga]:
        raise NotImplementedError

    def coletar(self, termos: list[str]) -> Iterator[Vaga]:
        for i, termo in enumerate(termos):
            self.avisar(i, len(termos), termo)
            try:
                for vaga in self.buscar(termo):
                    vaga.termo = vaga.termo or termo
                    yield vaga
            except Bloqueado as e:
                self.erros.append(str(e))
                log.error("%s bloqueou a coleta: %s", self.nome, e)
                return  # insistir só piora o bloqueio
            except Exception as e:  # um termo com problema não derruba os outros
                self.erros.append(f"{termo}: {type(e).__name__}: {e}")
                log.exception("%s falhou no termo %r", self.nome, termo)


# ---------- utilitários de parsing ----------

def sopa(html: str) -> BeautifulSoup:
    return BeautifulSoup(html, "lxml")


def texto_de(el) -> str:
    return limpar(el.get_text(" ", strip=True)) if el is not None else ""


def html_para_texto(html: str) -> str:
    if not html:
        return ""
    return limpar(BeautifulSoup(html, "lxml").get_text(" ", strip=True))


def slug(termo: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", normalizar(termo)).strip("-")


def data_iso(valor: str | None) -> datetime | None:
    """ISO 8601 (com ou sem fuso) ou 'AAAA/MM/DD HH:MM:SS' -> datetime local sem fuso."""
    if not valor:
        return None
    v = valor.strip().replace("/", "-").replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(v)
    except ValueError:
        return None
    return dt.astimezone().replace(tzinfo=None) if dt.tzinfo else dt


def data_dia_mes(dia: int, mes: int) -> datetime:
    """Data sem ano ('05/11'): assume o ano mais recente que não fica no futuro."""
    hoje = datetime.now()
    try:
        dt = datetime(hoje.year, mes, dia)
    except ValueError:
        return hoje
    return dt.replace(year=hoje.year - 1) if dt > hoje + timedelta(days=1) else dt


MESES = {"jan": 1, "fev": 2, "mar": 3, "abr": 4, "mai": 5, "jun": 6,
         "jul": 7, "ago": 8, "set": 9, "out": 10, "nov": 11, "dez": 12}


def data_relativa(texto: str) -> datetime | None:
    """Entende 'hoje', 'ontem', 'há 3 dias', '05/11', '30 nov'."""
    t = normalizar(texto)
    hoje = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    if "hoje" in t or re.search(r"\b(hora|minuto)", t):
        return hoje
    if "ontem" in t:
        return hoje - timedelta(days=1)
    if m := re.search(r"(\d+)\s*dias?", t):
        return hoje - timedelta(days=int(m.group(1)))
    if m := re.search(r"(\d{1,2})/(\d{1,2})(?:/(\d{4}))?", t):
        d, mth = int(m.group(1)), int(m.group(2))
        if m.group(3):
            return datetime(int(m.group(3)), mth, d)
        return data_dia_mes(d, mth)
    if m := re.search(r"(\d{1,2})\s+(jan|fev|mar|abr|mai|jun|jul|ago|set|out|nov|dez)", t):
        return data_dia_mes(int(m.group(1)), MESES[m.group(2)])
    return None
