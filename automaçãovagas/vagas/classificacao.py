"""Classifica cada vaga por categoria (tipo de cargo) e senioridade, olhando o título.

- Categoria: a de config.yaml > categorias cujo cargo aparece primeiro no título
  ("Analista Desenvolvedor" é analista). Cargos que também existem fora de TI (analista,
  gerente, consultor) só contam se o título tiver alguma palavra de `palavras_ti`.
- Senioridade: júnior / pleno / sênior pelo título (Jr, Pl, Sr, I/II/III...); se o título
  não diz, usa o campo de nível que alguns sites informam. Nunca pela descrição, onde
  "pleno" costuma ser adjetivo ("pleno domínio").
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field

from .modelo import Vaga, normalizar

NIVEIS = {"junior": "Júnior", "pleno": "Pleno", "senior": "Sênior"}

_NIVEL = {
    "junior": re.compile(r"\b(?:junior|jr|entry[ -]level)\b"),
    "pleno": re.compile(r"\b(?:pleno|mid(?:[ -]level)?|middle)\b|\bpl\b(?!\s*/?\s*sql)"),
    "senior": re.compile(r"\b(?:senior|sr|especialista|specialist)\b"),
}
# "Analista de Sistemas II" = pleno
_ROMANO = {"i": "junior", "ii": "pleno", "iii": "senior", "iv": "senior"}
_RE_ROMANO = re.compile(r"(?<=\s)(i{1,3}|iv)(?=\s*(?:$|[-–|/,(:]))")


def detectar_senioridade(*textos: str) -> str:
    """Níveis citados no primeiro texto que cita algum, ex.: "junior,pleno". "" se nenhum."""
    for texto in textos:
        t = normalizar(texto)
        if not t:
            continue
        achados = {n for n, p in _NIVEL.items() if p.search(t)}
        achados |= {_ROMANO[m.group(1)] for m in _RE_ROMANO.finditer(t)}
        if achados:
            return ",".join(n for n in NIVEIS if n in achados)
    return ""


def compilar_palavras(palavras: list[str]) -> re.Pattern | None:
    """Lista de palavras/expressões -> regex com limites de palavra.

    Sem acento e sem maiúsculas; "*" no fim aceita continuação ("desenvolvedor*" casa
    "desenvolvedora"). Expressões com espaço casam com qualquer espaçamento.
    """
    partes = []
    for p in palavras or []:
        p = normalizar(str(p))
        prefixo = p.endswith("*")
        p = p.rstrip("*").strip()
        if not p:
            continue
        corpo = r"\s+".join(re.escape(w) for w in p.split())
        partes.append(r"(?<![a-z0-9])" + corpo + ("" if prefixo else r"(?![a-z0-9])"))
    return re.compile("|".join(partes)) if partes else None


@dataclass
class Categoria:
    chave: str
    nome: str
    termos: list[str] = field(default_factory=list)     # buscas em sites brasileiros
    termos_en: list[str] = field(default_factory=list)  # buscas em sites internacionais
    cargos: re.Pattern | None = None
    cargo_e_de_ti: bool = False                          # dispensa palavra de TI no título


class Classificador:
    def __init__(self, cfg: dict):
        self.categorias: dict[str, Categoria] = {}
        for chave, c in (cfg.get("categorias") or {}).items():
            c = c or {}
            self.categorias[chave] = Categoria(
                chave=chave,
                nome=c.get("nome") or chave.capitalize(),
                termos=[str(t) for t in c.get("termos") or []],
                termos_en=[str(t) for t in c.get("termos_en") or []],
                cargos=compilar_palavras(c.get("cargos") or []),
                cargo_e_de_ti=bool(c.get("cargo_e_de_ti")),
            )
        self._ti = compilar_palavras(cfg.get("palavras_ti") or [])
        # Muda quando o config muda: aí o banco é reclassificado.
        base = {
            "v": 1,
            "categorias": {k: [(c or {}).get("cargos"), (c or {}).get("cargo_e_de_ti")]
                           for k, c in (cfg.get("categorias") or {}).items()},
            "ti": cfg.get("palavras_ti"),
        }
        self.assinatura = hashlib.sha1(
            json.dumps(base, sort_keys=True, ensure_ascii=False).encode()).hexdigest()

    def categoria(self, titulo: str) -> str:
        t = normalizar(titulo)
        melhor: tuple[int, Categoria] | None = None
        for cat in self.categorias.values():
            m = cat.cargos.search(t) if cat.cargos else None
            if m and (melhor is None or m.start() < melhor[0]):
                melhor = (m.start(), cat)
        if melhor is None:
            return ""
        cat = melhor[1]
        if cat.cargo_e_de_ti or (self._ti is not None and self._ti.search(t)):
            return cat.chave
        return ""

    def classificar(self, vaga: Vaga) -> Vaga:
        vaga.categoria = self.categoria(vaga.titulo)
        vaga.senioridade = detectar_senioridade(vaga.titulo, vaga.nivel)
        return vaga
