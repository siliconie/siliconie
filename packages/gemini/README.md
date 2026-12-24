# siliconie-gemini

Gemini, by Google, as a provider for `siliconie-ai`. It calls the API over HTTPS with Python's own library: no SDK to install.

- **Key:** the secret `gemini/api_key` (setting `gemini.api_key` points at it), on the platform or a place's own.
  Without one the provider isn't ready and ai moves on to the next. A key the API refuses counts the same.
- **Model:** gemini-2.5-flash (gemini.model).
- **Answers** come back as text with tokens used. A refusal, an answer cut short and a failure (busy, down,
  timed out) are told apart; ai tries the next provider on a failure. The key and the text are never logged.
- Check the model name against Google's current list before going live.
- `gemini.base_url` sends calls to another address, such as a company gateway.
