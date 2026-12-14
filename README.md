# Invoice Extractor

Aplicação Python que transforma faturas XML e PDF em dados consultáveis. O fluxo vai do envio em lote à extração de campos e itens, ao armazenamento dos resultados e à consulta por API REST ou pelo painel.

**Stack** · Python 3.12 · FastAPI · Pydantic · SQLAlchemy · PostgreSQL · Streamlit · Docker Compose

## Demonstração do painel

As capturas mostram a execução local com duas faturas sintéticas.

**Visão geral.** Acompanhe documentos recebidos, processados e com falha, com a distribuição por formato e os totais separados por moeda.

![Visão geral com duas faturas processadas e total de R$ 600,00](docs/dashboard.png)

**Histórico.** Filtre por status, navegue entre páginas e selecione uma linha para ver os campos e itens extraídos. O botão de exportação baixa em CSV os registros da página exibida, respeitando o filtro aplicado.

![Histórico com filtro, paginação, exportação em CSV e detalhe da fatura selecionada](docs/historico.png)

## O que faz

- Processa em lote faturas XML, notas fiscais eletrônicas (NF-e) e PDFs textuais, incluindo DANFE simplificado.
- Extrai número, data, partes, moeda, total e itens quando o formato oferece esses dados.
- Registra o resultado de cada arquivo. Um documento corrompido pode falhar sem invalidar os outros arquivos do lote.
- Oferece listagem paginada, filtro por status, detalhe por seleção ou por ID e exportação em CSV pelo painel.
- Disponibiliza um painel Streamlit e documentação interativa da API.

## Arquitetura

O FastAPI valida o lote e entrega os arquivos ao serviço de processamento. Um registro seleciona o extrator por extensão. Cada extrator retorna o mesmo contrato Pydantic, que o serviço converte em registros relacionais. O painel consome a API por HTTP.

Essa separação permite evoluir a leitura de um formato sem mudar a forma de consultar os resultados. Cada tentativa é registrada separadamente, então o histórico mantém a falha original quando um arquivo é reenviado.

```text
Streamlit → FastAPI → serviço de processamento
                        ├─ extrator XML/PDF → contrato Pydantic
                        └─ SQLAlchemy → PostgreSQL ou SQLite
```

| Diretório | Responsabilidade |
| --- | --- |
| `app/api/` | Rotas e dependências HTTP |
| `app/parsers/` | Seleção, leitura e normalização dos formatos |
| `app/services.py` | Processamento e persistência dos resultados |
| `app/schemas/` e `app/models/` | Contratos Pydantic e modelos relacionais |
| `dashboard/` | Interface Streamlit |
| `tests/` | Testes automatizados de extração, API e painel, com arquivos sintéticos |

## Executar com Docker e PostgreSQL

Com Docker e Compose disponíveis, clone o repositório e entre na pasta do projeto.

```console
git clone https://github.com/thgcunha/invoice-extractor.git
cd invoice-extractor
```

No PowerShell, copie o arquivo de exemplo.

```powershell
Copy-Item .env.example .env
```

Em Linux ou macOS, use `cp .env.example .env`. Abra o novo `.env` e preencha `POSTGRES_PASSWORD`. Na variável `DATABASE_URL`, substitua `SUA_SENHA` pela mesma senha. Para evitar codificação adicional na URL, use uma senha aleatória composta de letras e números.

```console
docker compose up --build --wait
```

- Painel: <http://127.0.0.1:8501>
- Swagger: <http://127.0.0.1:8000/docs>
- Saúde da API e do banco: <http://127.0.0.1:8000/health>

O Compose inicia três serviços no mesmo grupo: `db` (PostgreSQL), `api` (FastAPI) e `dashboard` (Streamlit). Com os três em execução, basta abrir o painel no navegador. A API e o painel ficam disponíveis apenas no endereço local, e o banco fica na rede interna do Compose.

`docker compose stop` pausa os serviços e `docker compose start` retoma os contêineres existentes. `docker compose down` remove os contêineres e preserva o volume local com o histórico.

## Executar sem Docker

Use Python 3.12. Em PowerShell:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload
```

Em Linux ou macOS, use `python3.12 -m venv .venv` e `source .venv/bin/activate`. Em um segundo terminal com o mesmo ambiente ativado:

```console
python -m streamlit run dashboard/main.py
```

Sem `DATABASE_URL`, a API cria um banco SQLite local. Caso já tenha configurado o `.env` para o Compose, defina a URL abaixo antes de iniciar a API diretamente no PowerShell.

```powershell
$env:DATABASE_URL = "sqlite+aiosqlite:///./invoice-extractor.sqlite3"
```

Em Linux ou macOS, use `export DATABASE_URL="sqlite+aiosqlite:///./invoice-extractor.sqlite3"`. O nome `db` presente na configuração do Compose só é resolvido na rede dos contêineres.

## Exemplo com faturas sintéticas

1. Em **Enviar arquivos**, selecione [um XML](tests/fixtures/sample_invoice.xml) e [um PDF](tests/fixtures/sample_invoice.pdf) da pasta de testes e clique em **Processar documentos**.
2. Em **Visão geral**, confira dois documentos processados e **R$ 600,00** se o banco estava vazio. Cada amostra vale R$ 300,00.
3. Em **Histórico**, selecione uma linha para conferir a fatura e os itens. Use **Baixar esta página em CSV** para exportar a página filtrada.

A mesma operação pelo terminal no Windows:

```powershell
curl.exe -F "files=@tests/fixtures/sample_invoice.xml" -F "files=@tests/fixtures/sample_invoice.pdf" http://127.0.0.1:8000/api/documents/upload
curl.exe "http://127.0.0.1:8000/api/documents?status=processed&limit=10&offset=0"
curl.exe http://127.0.0.1:8000/api/documents/stats
```

Em Linux ou macOS, use `curl`. Uma resposta de upload bem-sucedido contém, por arquivo:

```json
{
  "filename": "sample_invoice.xml",
  "status": "processed",
  "document_id": 1,
  "error_message": null
}
```

| Método e rota | O que retorna |
| --- | --- |
| `GET /health` | Disponibilidade da API e do banco |
| `POST /api/documents/upload` | Um resultado por arquivo |
| `GET /api/documents` | Lista com filtro `status`, `limit` e `offset` |
| `GET /api/documents/{id}` | Documento e itens |
| `GET /api/documents/stats` | Contagens e totais por moeda |

## Desenvolvimento e qualidade

Com o ambiente Python ativado e Node.js 22 ou superior:

```console
python -m pip install -r requirements-dev.txt
npm ci
python -m pytest -q
python -m ruff check .
python -m ruff format --check .
npm run typecheck
npm run spellcheck
```

No VS Code, instale as extensões recomendadas pelo workspace e selecione o interpretador da `.venv`. O Pyright e o Pylance compartilham as regras de tipagem do `pyproject.toml`. O CSpell verifica português do Brasil e inglês. O dicionário do terminal é instalado por `npm ci` e o editor usa a extensão de português recomendada. Node.js é necessário apenas para as verificações de desenvolvimento.

O fluxo de CI do GitHub Actions executa testes e verificações no Linux e no Windows. Uma etapa adicional inicia a aplicação com PostgreSQL e verifica upload, consulta e disponibilidade dos serviços. Com o Compose em execução, você pode repetir essa verificação com `python tests/smoke_compose.py`. Ela insere duas faturas sintéticas no banco.

## Decisões e limites

- O upload aceita por padrão até 10 arquivos de até 10 MiB cada. A API exige `Content-Length` para limitar o corpo antes do processamento e mantém os arquivos em um diretório temporário.
- O XML rejeita DTD e entidades externas. O extrator suporta os formatos demonstrados nas amostras, com e sem namespace. O banco guarda os dados extraídos e metadados como o formato detectado ou o número de páginas. Os arquivos temporários são removidos após o processamento.
- PDFs de até 30 páginas são interpretados por rótulos e tabelas, incluindo o leiaute de DANFE simplificado com produtos em colunas de texto. Outros leiautes podem resultar em campos vazios ou falhas. PDFs escaneados exigiriam OCR.
- Valores monetários são tratados como decimais. Quando a moeda não é identificada, o documento fica fora dos totais por moeda.
- A aplicação é uma demonstração local. Para disponibilizá-la na internet seriam necessários autenticação, controles de acesso, limites de tráfego, migrações e uma política de retenção. Use dados sintéticos.

Licença [MIT](LICENSE).
