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
