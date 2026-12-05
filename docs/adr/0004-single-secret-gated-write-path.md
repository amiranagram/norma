# Every persisted byte passes one secret-gated write function

A persisted secret scores 0, so `store.persist` is the only writer in the plugin. It runs layered checks on the final serialised bytes:
- known values from `.env*` files and secret-named environment variables;
- token patterns and entropy;
- a restricted input schema.

It fails closed: when in doubt, nothing is written. Hooks themselves fail open, so a Precedent bug never blocks the user's work. Raw prompts, tool output and error text are never persisted.
