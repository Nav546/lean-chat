# Lean Chat

A small public chat assistant built to use as few tokens as possible, with hard limits so it can't produce a surprise bill.

Live demo: https://lean-chat.happysmoke-679e33e9.australiaeast.azurecontainerapps.io/ (20 messages per day per visitor)

## How it keeps tokens low

- **Short system prompt.** Two lines, no long instructions.
- **Capped answers.** Replies are limited to 300 tokens by default.
- **Rolling summary.** Only the last 4 messages are sent word for word. Once a chat passes 8 messages, older turns are folded into a summary of under 80 words.
- **Small model.** Defaults to Claude Haiku. Change it with the `MODEL` environment variable.
- **Visible cost.** Each reply shows its input and output token counts.

## Cost protection

| Setting | Default | What it does |
|---|---|---|
| `DAILY_LIMIT` | 20 | Messages per visitor per day |
| `GLOBAL_DAILY_LIMIT` | 500 | Messages per day across the whole site |
| `MAX_OUTPUT_TOKENS` | 300 | Maximum length of each answer |
| `MAX_INPUT_CHARS` | 1000 | Maximum length of each question |
| `MODEL` | `claude-haiku-5-5` | Which model answers |

Also set a monthly spend limit on the API key in the provider console.

## Run locally (Windows)

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
set ANTHROPIC_API_KEY=your-key-here
uvicorn app:app --reload
```

Open http://localhost:8000.

## Deploy to Azure Container Apps

```
az login
az extension add --name containerapp --upgrade
az provider register --namespace Microsoft.App
az provider register --namespace Microsoft.OperationalInsights
az group create -n rg-lean-chat -l australiaeast
az containerapp up --name lean-chat --resource-group rg-lean-chat --location australiaeast --source . --ingress external --target-port 8000
az containerapp secret set -n lean-chat -g rg-lean-chat --secrets anthropic-key=YOUR-KEY
az containerapp update -n lean-chat -g rg-lean-chat --set-env-vars ANTHROPIC_API_KEY=secretref:anthropic-key --min-replicas 0 --max-replicas 1
```

The app scales to zero when idle. Maximum replicas is 1 so the in-memory limits stay accurate.

To remove everything: `az group delete -n rg-lean-chat`.

## Security notes

- The API key is never stored in the code or the front end. It lives in an Azure secret (or an environment variable locally).
- `.env`, `.venv` and `__pycache__` are excluded from Git and from the container build.

## Known limitations

- Rate limits are kept in memory, so they reset when the app restarts.
- The per-visitor limit uses the request's forwarded IP address, which can be faked. The site-wide daily limit and the API spend limit are the real safety nets.
- Conversation history is held in the browser, not stored on the server.

## Stack

Python, FastAPI, Docker, Azure Container Apps, Claude Haiku.
