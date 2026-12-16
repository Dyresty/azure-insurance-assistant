# Insurance Self-Service Assistant on Azure

A GenAI self-service assistant for a fictitious insurer ("Musterversicherung AG"). Customers ask about their
coverage, file claims and check claim status in a chat. A LangGraph agent answers from the insurance terms
with clause-level citations and only files a claim after the customer confirms the details.

Runs on Azure with no keys or passwords anywhere: every service is accessed with a managed identity and
Entra ID role assignments. Infrastructure is Bicep, deployment is GitHub Actions with OIDC.

```
Browser chat UI ──> Azure Container Apps (FastAPI + LangGraph agent, scale 0-1)
                        │  managed identity (no secrets)
                        ├──> Azure OpenAI  gpt-4.1-mini (Global Standard), text-embedding-3-small
                        ├──> Azure AI Search  hybrid BM25 + vector, RRF fusion  (policy terms)
                        ├──> Azure Table Storage  policies, claims
                        └──> Application Insights / Log Analytics  (PII masked before logging)
Other agents ──MCP──> /mcp  (read-only: search_policy_terms)
GitHub Actions ──OIDC──> docker build, push to ACR ──> new Container App revision ──> smoke test
```

## Goals

1. Show a production-style GenAI service on Azure, not just a notebook: infrastructure as code, keyless auth,
   automated deployment, monitoring and cost control.
2. Answer insurance questions only from the terms and conditions, with a citation for every statement.
3. Automate a real self-service process (claim filing and status) with validation and explicit customer confirmation.
4. Meet data protection requirements by design: EU data residency, no stored secrets, PII kept out of logs.
5. Make the knowledge reusable by other agents through MCP.

## Status

- [x] Agent, tools, chat UI, MCP endpoint, offline mode, tests (20 passing)
- [x] Bicep template for all Azure resources and role assignments
- [x] GitHub Actions pipeline (test, Bicep build, Docker build and push, rollout, smoke test)
- [x] First deployment to Azure and data ingestion
- [x] Retrieval evaluation on 24 labelled questions (Hit@k, MRR, faithfulness)
- [x] Usage limits on `/chat` (20 per minute per client IP, 300 per day in total)
- [ ] Customer login (Entra External ID) in front of `/chat`

## Features

- **Agent tools:** `search_policy_terms`, `get_policy`, `file_claim`, `get_claim_status`.
  Inputs are validated (policy exists, ISO date not in the future, description length, claim type enum).
  A claim can only be read together with its own policy number.
- **Hybrid retrieval** in Azure AI Search: keyword (German analyzer) and vector search in one query, fused with
  Reciprocal Rank Fusion. One chunk per numbered clause, so every answer can cite document and section.
- **MCP server** at `/mcp` (streamable HTTP, stateless). It exposes only the read-only search tool; writing tools
  stay behind the chat flow.
- **Data protection:** EU region for all resources, IBAN/e-mail/phone masked before logs and
  telemetry, stateless API (the client keeps the chat history, nothing is stored except filed claims),
  local auth disabled on Azure OpenAI, AI Search and Storage.
- **Operations:** OpenTelemetry to Application Insights, liveness/readiness probes, scale to zero,
  budget alert in the same Bicep template.
- **Offline mode:** with empty Azure settings the app uses a local keyword search, an in-memory store and any
  OpenAI-compatible model server (e.g. Ollama). Tests always run offline.

## Evaluation

`eval/questions.json` holds 24 German customer questions, each labelled with the clause that answers it.

```bash
python -m scripts.evaluate_retrieval --k 3                  # Hit@3 and MRR
python -m scripts.evaluate_retrieval --k 3 --faithfulness   # plus LLM check that answers stick to the clauses
```

It uses whichever search backend is configured, so the same command compares the offline keyword search with
Azure AI Search hybrid retrieval.

| Backend | Hit@3 | MRR | Faithfulness |
|---|---|---|---|
| Local keyword search (offline) | 0.750 | 0.632 | not measured |
| Azure AI Search hybrid | 1.000 | 0.896 | 0.958 |

## Run locally

```bash
uv venv --python 3.12 .venv
uv pip install -r requirements.txt
cp .env.example .env          # leave Azure values empty for offline mode
pytest -q
uvicorn app.main:app --reload --port 8000   # http://localhost:8000
```

## Deploy to Azure

Needs the Azure CLI and an account with Owner on the subscription (role assignments are part of the template).

```bash
az login
az group create -n rg-insassist -l swedencentral
ME=$(az ad signed-in-user show --query id -o tsv)

# 1. Infrastructure without the app (registry, OpenAI, Search, Storage, monitoring, deploy identity)
az deployment group create -g rg-insassist -f infra/main.bicep \
  -p adminPrincipalId=$ME githubRepo=<owner>/<repo> budgetEmail=<you@example.com>

# 2. Load data (uses your own Entra login, no keys)
export AZURE_OPENAI_ENDPOINT=... AZURE_SEARCH_ENDPOINT=... AZURE_TABLES_ENDPOINT=...   # from the deployment outputs
python -m scripts.ingest_search
python -m scripts.seed_tables

# 3. First image and the Container App
az acr login -n <acrName>
docker build -t <acrName>.azurecr.io/assistant:v1 .
docker push <acrName>.azurecr.io/assistant:v1
# Fallback without Docker (az acr build is blocked on free trial subscriptions), from Linux wheels:
#   az acr import -n <acrName> --source docker.io/library/python:3.12-slim --image assistant:base
#   uv pip install -r requirements.txt --target build/site --python-platform x86_64-manylinux_2_28 --python-version 3.12
#   python scripts/push_image.py <acrName>.azurecr.io "$(az acr login -n <acrName> --expose-token --query accessToken -o tsv)" . build/site v1
az deployment group create -g rg-insassist -f infra/main.bicep \
  -p adminPrincipalId=$ME githubRepo=<owner>/<repo> budgetEmail=<you@example.com> \
     containerImage=<acrName>.azurecr.io/assistant:v1
```

After that, every push to `main` is tested, built with Docker on the runner, pushed to ACR and rolled out. Set these GitHub repository variables
(not secrets, nothing here is sensitive): `AZURE_CLIENT_ID` (output `deployClientId`), `AZURE_TENANT_ID`,
`AZURE_SUBSCRIPTION_ID`, `ACR_NAME`, `CONTAINER_APP`, `RESOURCE_GROUP`.

Tear down: `az group delete -n rg-insassist`.

## Limits

- Demo data and customers are fictitious. There is no customer login, so anyone with the URL can file a demo claim
  for a demo policy; a real deployment would put Entra External ID in front of `/chat`.
- The URL is public, so model usage is capped: 20 chats per minute per client IP, 300 chats per 24 hours in total
  (`CHAT_DAILY_LIMIT`), one replica so these in-memory limits cover all traffic, and a 10k tokens per minute ceiling
  on the chat model deployment. The Azure budget alert only sends an email, it does not stop spending.
- The chat model runs as a Global Standard deployment, so prompts may be processed outside the EU (stored data stays in the region). A subscription with regional or Data Zone quota would avoid that.
- The free AI Search tier allows one service per subscription and 50 MB of data.
