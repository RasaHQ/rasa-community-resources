# Prompt checks: see and test what the model is given

Three offline checks on this tutorial's agent with Rasa Pro 3.22.3. A script
stands in for the model, so none needs a model, an API key or a license. Run all
three from the tutorial directory:

```bash
make prompt-checks
```

| Script | Question |
| --- | --- |
| `first_message.py` | What is sent when the user only says "hi", and how large is each part? |
| `round_trips.py` | How much is sent for one balance question, and what does one fewer tool save? |
| `test_sign_in.py` | Can a test show that no balance reaches the model before sign-in, and fail when the check is removed? |

Each script ends with `unexpected results: 0` and exits with status 1 otherwise.
Token counts use the `o200k_base` encoding on the JSON of what the engine passes
to the model client; a provider's own count will differ somewhat. The scripts
use internal classes of this release. The first run may download the public
tokenizer file.
