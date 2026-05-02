#!/bin/bash
# Example: Scan the PetStore API for drift

# With OpenAI (requires OPENAI_API_KEY)
driftspec scan tests/fixtures/petstore_stale.yaml \
  --base-url https://petstore3.swagger.io/api/v3 \
  --model gpt-4o-mini \
  --provider openai \
  --severity info \
  --verbose

# With Ollama (free, requires Ollama running locally)
# driftspec scan tests/fixtures/petstore_stale.yaml \
#   --base-url https://petstore3.swagger.io/api/v3 \
#   --provider ollama \
#   --model llama3.2
