"""Registro dos coletores. Para adicionar um site: crie o módulo e inclua a classe aqui."""

from .base import Coletor
from .catho import Catho
from .gupy import Gupy
from .indeed import Indeed
from .infojobs import InfoJobs
from .linkedin import LinkedIn
from .nerdin import Nerdin
from .programathor import Programathor
from .remotive import Remotive

COLETORES: dict[str, type[Coletor]] = {
    c.nome: c for c in (Gupy, Nerdin, Programathor, Catho, InfoJobs, Remotive, LinkedIn, Indeed)
}
