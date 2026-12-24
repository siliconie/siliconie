# siliconie-claude

Claude, by Anthropic, as a provider for `siliconie-ai`. It calls the API over HTTPS with Python's own library: no SDK to install.

- **Key:** the secret `claude/api_key` (setting `claude.api_key` points at it), on the platform or a place's own.
  Without one the provider isn't ready and ai moves on to the next. A key the API refuses counts the same.
- **Model:** claude-opus-5-6 (claude.model; claude-sonnet-5-6 is cheaper), effort medium (claude.effort).
- **Answers** come back as text with tokens used. A refusal, an answer cut short and a failure (busy, down,
  timed out) are told apart; ai tries the next provider on a failure. The key and the text are never logged.
- It asks Claude's API to answer with another model when Claude declines a request (server-side fallbacks). Claude Opus 5.6 needs the Anthropic account to keep data for 30 days; under zero data retention, choose claude-opus-5-5.
- `claude.base_url` sends calls to another address, such as a company gateway.
