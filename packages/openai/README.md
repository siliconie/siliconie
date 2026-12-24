# siliconie-openai

OpenAI's GPT models, the ones behind ChatGPT, as a provider for `siliconie-ai`. It calls the API over HTTPS with Python's own library: no SDK to install.

- **Key:** the secret `openai/api_key` (setting `openai.api_key` points at it), on the platform or a place's own.
  Without one the provider isn't ready and ai moves on to the next. A key the API refuses counts the same.
- **Model:** gpt-5 (openai.model).
- **Answers** come back as text with tokens used. A refusal, an answer cut short and a failure (busy, down,
  timed out) are told apart; ai tries the next provider on a failure. The key and the text are never logged.
- Check the model name against OpenAI's current list before going live.
- `openai.base_url` sends calls to another address, such as a company gateway.
