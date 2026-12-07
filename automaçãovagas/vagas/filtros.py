from __future__ import annotations

from collections.abc import Collection
from datetime import datetime, timedelta

from .modelo import Vaga, normalizar


def casa_termo(vaga: Vaga, termo: str) -> bool:
    """Todas as palavras do termo aparecem no título, nível, tags ou descrição."""
    alvo = normalizar(" ".join([vaga.titulo, vaga.nivel, " ".join(vaga.tags), vaga.descricao]))
    return all(p in alvo for p in normalizar(termo).split())


def aceitar(
    vaga: Vaga,
    filtros: dict,
    exigir_termo: bool = False,
    niveis: Collection[str] = (),
    categorias: Collection[str] | None = None,
) -> bool:
    """Decide se a vaga entra no banco.

    niveis: níveis desejados (vazio = qualquer). Vaga sem nível no título entra se
            filtros.aceitar_sem_nivel (padrão: sim).
    categorias: se informado, a vaga precisa ter sido classificada numa delas.
    Espera `vaga.categoria` e `vaga.senioridade` já preenchidos (classificacao.py).
    """
    titulo = normalizar(vaga.titulo)
    for proibido in filtros.get("excluir") or []:
        if normalizar(proibido) in titulo:
            return False

    modalidades = [normalizar(m) for m in filtros.get("modalidades") or []]
    if modalidades and vaga.modalidade and vaga.modalidade not in modalidades:
        return False

    dias = filtros.get("max_idade_dias") or 0
    if dias and vaga.publicada_em and vaga.publicada_em < datetime.now() - timedelta(days=dias):
        return False

    if exigir_termo and vaga.termo and not casa_termo(vaga, vaga.termo):
        return False

    if categorias is not None and vaga.categoria not in categorias:
        return False

    if niveis:
        if vaga.senioridade:
            if not set(vaga.senioridade.split(",")) & set(niveis):
                return False
        elif not filtros.get("aceitar_sem_nivel", True):
            return False
    return True
