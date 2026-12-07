# Automação de vagas de TI

Busca vagas de **programador, analista, gestor e consultor de TI** (júnior e pleno por padrão)
em vários sites, guarda num PostgreSQL sem duplicar e mostra num painel web com filtros, links,
detalhes e uma página só para as **vagas em que você já se candidatou**.
Planejamento e decisões: [PLANEJAMENTO.md](PLANEJAMENTO.md).

Sites: Gupy, Nerdin, Programathor, Catho, InfoJobs, Remotive, LinkedIn (e Indeed, desligado
porque bloqueia acesso automatizado).

## Como abrir (o jeito fácil)
Dê dois cliques em **`Iniciar Vagas.exe`** (na pasta do projeto). Ele:
1. abre o Docker Desktop, se ainda não estiver rodando;
2. sobe o banco PostgreSQL e a aplicação (`docker compose up -d --build`);
3. espera o painel responder e abre http://127.0.0.1:8050 no navegador.

**`Parar Vagas.exe`** desliga tudo. Os dados ficam salvos no volume do Docker
(`automacao-vagas_banco`). Os containers têm `restart: unless-stopped`: se você não parar,
eles voltam sozinhos quando o Docker Desktop abrir.

Pode criar um atalho dos `.exe` na Área de Trabalho. Se mudar o código do lançador
([scripts/launcher/Lancador.cs](scripts/launcher/Lancador.cs)), gere de novo:
```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\gerar_exe.ps1
```

## No painel
- **Coletar agora** abre a escolha da coleta: tipos de vaga (Programador/Dev, Analista de TI,
  Gestão de TI, Consultor de TI), níveis (Júnior, Pleno, Sênior), sites e termos extras.
  Cada tipo é buscado combinado com cada nível ("analista de sistemas pleno"...), em todos os
  sites ao mesmo tempo. A coleta padrão (4 tipos × júnior e pleno × 7 sites) leva uns 3 minutos;
  a barra no topo mostra o andamento.
- Filtros por tipo, nível, fonte, modalidade, status e data; busca por texto.
- Cada vaga mostra o tipo e o nível detectados pelo título.
- **Aplicada** salva a vaga na página **Aplicadas** e a tira da lista padrão (*Pendentes*).
- **Aplicadas** (`/aplicadas`): etapa do processo (aplicada, em análise, entrevista, teste
  técnico, proposta, contratado, não aprovado, desisti), data, anotações, filtro por etapa,
  **+ Registrar candidatura** para vagas em que você aplicou fora do painel e **Exportar CSV**.

## Tipos de vaga, níveis e filtros
Tudo em [config.yaml](config.yaml); o painel relê o arquivo a cada coleta:
- `busca.categorias` / `busca.niveis` / `busca.termos_extras`: o padrão da coleta.
- `categorias.<tipo>.termos`: o que é buscado nos sites (combinado com o nível).
  `termos_en`: o que é buscado no Remotive (vagas internacionais).
- `categorias.<tipo>.cargos`: palavras do **título** que colocam a vaga naquele tipo.
  Analista, gestor e consultor também existem fora de TI, então o título precisa ter uma
  palavra de `palavras_ti` ("Analista de Sistemas" entra, "Analista Financeiro" não).
- O nível vem do título (Júnior/Jr, Pleno/Pl, Sênior/Sr, I/II/III). Vaga que não diz o nível
  entra (`filtros.aceitar_sem_nivel`); vaga explicitamente sênior fica de fora se você
  pediu só júnior e pleno.
- `filtros.excluir`: termos que descartam a vaga pelo título (estágio, vendas...).

Mudou os `cargos` ou `palavras_ti`? As vagas já salvas são reclassificadas sozinhas na próxima
coleta ou ao reiniciar o painel.

## Linha de comando (opcional)
Para rodar fora do Docker (usa o mesmo banco do Docker, em `127.0.0.1:5435`):
```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
```
```powershell
.\.venv\Scripts\python -m vagas coletar                        # padrão do config.yaml
.\.venv\Scripts\python -m vagas coletar -c analista -n pleno   # só analistas plenos
.\.venv\Scripts\python -m vagas coletar -t "power bi" -f gupy  # um termo avulso, num site
.\.venv\Scripts\python -m vagas testar catho "consultor sap pleno"  # mostra sem gravar
.\.venv\Scripts\python -m vagas dashboard --porta 8051         # painel local de desenvolvimento
.\.venv\Scripts\python -m vagas reclassificar                  # refaz tipo/nível de todas
.\.venv\Scripts\python -m vagas importar data\vagas.db         # copia um banco SQLite antigo
```
Dentro do Docker: `docker compose exec app python -m vagas coletar`.

Para voltar ao SQLite sem Docker, troque `banco:` no config.yaml por `data/vagas.db`.

## Agendamento (Windows)
```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\agendar.ps1            # a cada 6 h
powershell -ExecutionPolicy Bypass -File .\scripts\agendar.ps1 -Horas 3   # outro intervalo
powershell -ExecutionPolicy Bypass -File .\scripts\agendar.ps1 -Remover   # desfaz
```
A tarefa `AutomacaoVagas-Coleta` roda a coleta padrão com o Python do `.venv` e grava no
PostgreSQL do Docker, então o Docker Desktop precisa estar aberto nesse horário.
Logs em `logs/coleta.log`; histórico de cada coleta na tabela `execucoes` e no painel.

## Estrutura
```
Iniciar Vagas.exe / Parar Vagas.exe   lançadores (fonte em scripts/launcher/)
docker-compose.yml, Dockerfile        PostgreSQL + aplicação
config.yaml                           tipos de vaga, níveis, filtros, fontes, banco
vagas/coleta.py                       monta as buscas e coleta os sites em paralelo
vagas/classificacao.py                tipo de vaga e nível pelo título
vagas/coletores/*.py                  um arquivo por site
vagas/db.py                           PostgreSQL ou SQLite; vagas, execucoes, candidaturas
vagas/dashboard/                      painel Flask (páginas Painel e Aplicadas)
scripts/agendar.ps1                   Agendador de Tarefas
```

## Adicionar um site
1. Crie `vagas/coletores/<site>.py` com uma classe herdando `Coletor` e implementando
   `buscar(termo)`, que gera objetos `Vaga` (veja `nerdin.py` como modelo de HTML e `gupy.py` de JSON).
   Site internacional: `idioma = "en"` (recebe os `termos_en`).
2. Registre a classe em `vagas/coletores/__init__.py` e ative em `config.yaml`.
3. Teste com `python -m vagas testar <site> <termo>`.

## Quando um site muda o layout
Os coletores de HTML dependem da estrutura das páginas. Se uma fonte começar a trazer 0 vagas
ou erro no painel ("Última coleta por fonte"), rode `testar` para essa fonte e ajuste os
seletores CSS no arquivo do coletor.

## Avisos
- **LinkedIn** proíbe coleta automatizada nos termos de uso e limita requisições (HTTP 429).
  O coletor usa só a listagem pública, 1 página por termo e intervalos maiores. Use por sua
  conta e risco, ou desative em `config.yaml`.
- **Remotive** permite a API, mas pede para não republicar as vagas e manter o link de volta.
- O projeto não contorna proteções anti-bot nem CAPTCHA.
- O banco do Docker só aceita conexões desta máquina (porta 5435 em 127.0.0.1), com usuário e
  senha `vagas`. Não exponha essa porta na rede.
