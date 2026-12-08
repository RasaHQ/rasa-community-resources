# Prompt checks: see and test what the model is given

Three offline checks on this tutorial's agent with Rasa Pro 3.22.3. A script
stands in for the model, so none needs a model, an API key or a license. Run all
three from the tutorial directory:

```bash
make prompt-checks
```

| Script | Question |
| --- | --- |
| `test_sign_in.py` | Can a test show that no balance reaches the model before sign-in, and fail when the check is removed? |
| `round_trips.py` | What do asking for two tools at once and merging them each save? |
| `tool_words.py` | Which words written in a Python tool reach the model? |

Each script ends with `unexpected results: 0` and exits with status 1 otherwise.
Token counts use the `o200k_base` encoding on the JSON of what the engine passes
to the model client; a provider's own count will differ somewhat. The scripts
use internal classes of this release. The first run may download the public
tokenizer file.
