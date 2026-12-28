# Question Bot

A text-only general question answering app. React and Vite provide the chat interface. FastAPI and LangGraph handle requests, and LiteLLM calls hosted models using your provider credentials. No local models or database are required.

## Setup on Windows PowerShell

Install Python 3.14 (the version in .python-version) and a Node.js version supported by your installed Vite release. From the repository root, open a terminal for the backend.

~~~powershell
Set-Location backend
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
~~~

Edit backend/.env and add an API key for each provider you intend to use. Set CHAT_MODELS to a comma-separated list of model IDs available to your accounts, in preferred order. The example IDs are placeholders for provider-hosted models and availability varies. Use only models for which you have keys. Configure the token limits and conservative input and output prices to cover every configured model.

Start the backend from the backend directory.

~~~powershell
.\.venv\Scripts\python.exe -m uvicorn questionanswerbot.api:app --app-dir src --host 127.0.0.1 --port 8000
~~~

In a second terminal, from the repository root, start the frontend.

~~~powershell
Set-Location frontend
npm install
npm run dev
~~~

Open the local URL printed by Vite, usually http://localhost:5173. If Vite selects another port, set FRONTEND_ORIGINS in backend/.env to that origin and restart the backend.

## Configuration and behavior

- POST /chat accepts a messages array of user and assistant messages and returns an answer string. GET /health reports process availability.
- CHAT_MODELS specifies ordered LiteLLM model IDs. The backend tries the next model when a call fails. Provider keys are supplied through environment variables.
- MAX_INPUT_BYTES limits the estimated input size, including message overhead. MAX_OUTPUT_TOKENS limits each completion. REQUESTS_PER_MINUTE applies per client address.
- DAILY_BUDGET_USD caps estimated daily spend using INPUT_USD_PER_MILLION and OUTPUT_USD_PER_MILLION. Each attempt reserves estimated cost. Failed attempts retain the reservation when usage is unknown. Set prices at or above the highest applicable provider rates. This is an estimate, and provider billing can differ.
- Limits and spend are held in process memory and reset on restart. Use one backend worker for consistent local accounting. Multiple workers or instances do not share limits.
- Enable LangSmith with LANGSMITH_TRACING=true and LANGSMITH_API_KEY. Set LANGSMITH_PROJECT as desired. Enable Langfuse by providing LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY and setting LANGFUSE_BASE_URL for your region. Traces can include chat content. Only enable tracing when appropriate for your data.
- Chats live in browser memory and disappear on refresh. The most recent messages are sent with each request. Model providers receive the text needed to generate the answer.

The backend installation instructions use requirements.txt. The existing uv.lock and pyproject.toml describe the original starter environment and have not been regenerated.

Set DAILY_TOKEN_BUDGET to cap estimated daily input and output tokens across all attempts.
