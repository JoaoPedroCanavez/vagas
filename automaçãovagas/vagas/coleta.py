from __future__ import annotations

import logging
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

from . import db, filtros
from .classificacao import NIVEIS, Classificador
from .coletores import COLETORES
from .http import Http

log = logging.getLogger(__name__)

# progresso(fonte, dados): dados tem feito/total/termo durante a coleta e o resultado no fim.
Progresso = Callable[[str, dict], None]


@dataclass
class Resultado:
    fonte: str
    encontradas: int = 0
    aceitas: int = 0
    novas: int = 0
    erro: str | None = None


@dataclass
class PlanoBusca:
    """O que buscar: termos já combinados com os níveis, para sites em português e em inglês."""

    categorias: list[str]
    niveis: list[str]
    termos: list[str] = field(default_factory=list)
    termos_en: list[str] = field(default_factory=list)
    # termo -> categoria. Vaga achada por termo de categoria só entra se for de uma das
    # categorias escolhidas; termos avulsos (termos_extras) não têm essa exigência.
    termo_categoria: dict[str, str] = field(default_factory=dict)


def _unicos(itens) -> list[str]:
    vistos, saida = set(), []
    for i in itens:
        i = " ".join(str(i).split())
        if i and i.lower() not in vistos:
            vistos.add(i.lower())
            saida.append(i)
    return saida


def montar_busca(cfg: dict, categorias: list[str] | None = None, niveis: list[str] | None = None,
                 termos_extras: list[str] | None = None) -> PlanoBusca:
    """None = usar o padrão de config.yaml > busca."""
    busca = cfg["busca"]
    cls = Classificador(cfg)
    categorias = [c for c in (busca["categorias"] if categorias is None else categorias)
                  if c in cls.categorias]
    niveis = [n for n in (busca["niveis"] if niveis is None else niveis) if n in NIVEIS]
    extras = _unicos(busca["termos_extras"] if termos_extras is None else termos_extras)

    plano = PlanoBusca(categorias=categorias, niveis=niveis)

    def com_niveis(termo: str) -> list[str]:
        return [f"{termo} {n}" for n in niveis] if niveis else [termo]

    for chave in categorias:
        cat = cls.categorias[chave]
        for termo in _unicos(cat.termos):
            for t in com_niveis(termo):
                plano.termo_categoria.setdefault(t.lower(), chave)
                plano.termos.append(t)
        # Sites internacionais: termo em inglês sem nível; o nível é filtrado pelo título.
        for termo in _unicos(cat.termos_en):
            plano.termo_categoria.setdefault(termo.lower(), chave)
            plano.termos_en.append(termo)
    for termo in extras:
        plano.termos.extend(com_niveis(termo))
        plano.termos_en.append(termo)
    plano.termos = _unicos(plano.termos)
    plano.termos_en = _unicos(plano.termos_en)
    return plano


def criar_http(cfg: dict) -> Http:
    h = cfg.get("http", {})
    return Http(
        atraso=float(h.get("atraso_segundos", 1.5)),
        timeout=float(h.get("timeout", 30)),
        tentativas=int(h.get("tentativas", 3)),
    )


def fontes_ativas(cfg: dict, escolhidas: list[str] | None = None) -> list[str]:
    if escolhidas:
        desconhecidas = [f for f in escolhidas if f not in COLETORES]
        if desconhecidas:
            raise SystemExit(f"Fonte desconhecida: {', '.join(desconhecidas)}. "
                             f"Disponíveis: {', '.join(COLETORES)}")
        return escolhidas
    return [nome for nome in COLETORES if (cfg["fontes"].get(nome) or {}).get("ativo", False)]


def coletar(cfg: dict, fontes: list[str] | None = None, *, categorias: list[str] | None = None,
            niveis: list[str] | None = None, termos_extras: list[str] | None = None,
            progresso: Progresso | None = None) -> list[Resultado]:
    """Coleta todas as fontes ao mesmo tempo (uma thread por site; cada site respeita seu
    próprio intervalo entre requisições)."""
    plano = montar_busca(cfg, categorias, niveis, termos_extras)
    if not plano.termos and not plano.termos_en:
        raise SystemExit("Nada para buscar: escolha ao menos uma categoria ou um termo.")
    nomes = fontes_ativas(cfg, fontes)
    cls = Classificador(cfg)
    with db.conectar(cfg["banco"]) as con:  # cria o esquema antes das threads
        db.atualizar_classificacao(con, cls)
    log.info("coleta: %d termos x %d fontes (categorias=%s, niveis=%s)", len(plano.termos),
             len(nomes), ",".join(plano.categorias) or "-", ",".join(plano.niveis) or "todos")
    with ThreadPoolExecutor(max_workers=max(1, len(nomes)), thread_name_prefix="coleta") as ex:
        futuros = [ex.submit(_coletar_fonte, cfg, nome, plano, cls, progresso) for nome in nomes]
        return [f.result() for f in futuros]


def _coletar_fonte(cfg, nome, plano: PlanoBusca, cls: Classificador,
                   progresso: Progresso | None) -> Resultado:
    res = Resultado(nome)
    opcoes = cfg["fontes"].get(nome) or {}
    http = criar_http(cfg)
    coletor = COLETORES[nome](http, opcoes, cfg["busca"]["max_paginas"])
    termos = plano.termos_en if coletor.idioma == "en" else plano.termos
    avisar = (lambda dados: progresso(nome, dados)) if progresso else (lambda dados: None)
    if not termos:
        avisar({"feito": 0, "total": 0, "fim": True, "encontradas": 0, "novas": 0, "erro": None})
        http.fechar()
        return res
    coletor.ao_avancar = lambda feito, total, termo: avisar(
        {"feito": feito, "total": total, "termo": termo})

    escolhidas = set(plano.categorias)
    try:
        con = db.conectar(cfg["banco"])
    except Exception as e:
        res.erro = f"banco indisponível: {e}"
        log.error("[%s] %s", nome, res.erro)
        avisar({"fim": True, "feito": 0, "total": len(termos), "erro": res.erro})
        http.fechar()
        return res

    id_exec = db.iniciar_execucao(con, nome, ", ".join(termos))
    log.info("[%s] coletando %d termos", nome, len(termos))
    vistos = set()
    try:
        for vaga in coletor.coletar(termos):
            if not vaga.id_externo or not vaga.titulo or not vaga.url or vaga.id_externo in vistos:
                continue
            vistos.add(vaga.id_externo)
            res.encontradas += 1
            cls.classificar(vaga)
            exigir = escolhidas if (vaga.termo or "").lower() in plano.termo_categoria else None
            if not filtros.aceitar(vaga, cfg["filtros"], exigir_termo=not coletor.filtra_no_site,
                                   niveis=plano.niveis, categorias=exigir):
                continue
            res.aceitas += 1
            if db.salvar(con, vaga):
                res.novas += 1
            con.commit()  # commit a cada vaga: as outras threads também gravam
    except Exception as e:  # erro inesperado fora do coletor
        coletor.erros.append(f"{type(e).__name__}: {e}")
        log.exception("[%s] falhou", nome)
        try:
            con.rollback()
        except Exception:
            pass
    finally:
        http.fechar()
    res.erro = "; ".join(coletor.erros) or None
    try:
        db.finalizar_execucao(con, id_exec, res.encontradas, res.novas, res.erro)
    finally:
        con.close()
    log.info("[%s] encontradas=%d aceitas=%d novas=%d%s", nome, res.encontradas, res.aceitas,
             res.novas, f" ERRO: {res.erro}" if res.erro else "")
    avisar({"feito": len(termos), "total": len(termos), "fim": True,
            "encontradas": res.encontradas, "novas": res.novas, "erro": res.erro})
    return res
