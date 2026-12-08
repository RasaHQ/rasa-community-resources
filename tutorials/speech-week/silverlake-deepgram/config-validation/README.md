# Check Deepgram speech settings in Mantle

From the SilverLake Deepgram tutorial directory, run `make config-test`. The
tutorial lock pins Rasa Pro 3.22.3. The checks use a small offline plant-shop
fixture, so you can run them without a bank connection or provider credentials.

- `settings_and_reconnect.py` checks the old and current imports, language
  settings and reconnect options for Nova, Flux and text to speech.
- `credential_reference.py` checks accepted environment-variable references
  and rejected literal values using synthetic credentials.
- `group_structure.py` checks model count and provider requirements.

Each check compares direct model-group validation with findings from the whole
Mantle project. It copies the fixture into a temporary directory, writes one
test case at a time and exits with status 1 on an unexpected result. These
checks validate configuration. They make no calls to a speech service.

## Check confirmation rules, reply variants, and release rules

| Run from the tutorial directory | What the check exercises |
| --- | --- |
| `make confirmation-test` | The project checker reads confirmation rules in a skill and checks the response names they use. |
| `make reply-variants-test` | The project checker reads response variants and reports which entries it rejects. |
| `make release-rules-test` | The acceptance-test reader parses release rules and reports the input it rejects. |

The first two commands verify the supplied quickstart archive and change a
temporary copy for each case. The last command writes its own test files.
Use the tutorial's locked dependencies for all three commands. The cases
use synthetic values and run without live provider calls.

## Check speech key variables before deployment

Run `make speech-key-test` to check how the Deepgram text-to-speech header
helper resolves environment variables. It also runs Mantle project validation
with and without a speech group. Both use synthetic values and call no
provider.

Run `make preflight-test` to check how `preflight.py` handles missing, empty
and whitespace-only values. For your deployment, pass the names of the
variables your configuration uses.

```sh
python3 config-validation/preflight.py DEEPGRAM_API_KEY ANTHROPIC_API_KEY
```

The script exits with status 1 and prints each missing or blank variable name
to stderr. When every variable has a value, it exits with status 0 and prints
nothing. Run without any names, it exits with status 2 and checks nothing.

## Check speech language maps

Run `make language-map-test` to check which language map entries Nova, Flux,
and text to speech accept. The probe checks each entry with the speech group
resolver and with Mantle project validation. It uses synthetic key values and
calls no provider. A `valid` result means the configuration check accepts the
entry; it does not show that the provider supports that model or language.

## Check speech tuning settings

Run `make tuning-settings-test` to check which tuning settings Nova, Flux,
and text to speech accept. The probe checks each case with the speech group
resolver and with Mantle project validation. It uses synthetic key values and
calls no provider. A `valid` result means the configuration check accepts the
setting; it does not show that the provider honors it.

Cases marked `valid` or `refused` are asserted: an unexpected result fails the
run. Cases marked `observed` print `OBSERVED` and record what the installed
release does without asserting an outcome. An error other than a speech group
refusal prints `ERROR` and fails the run in either kind of case.
