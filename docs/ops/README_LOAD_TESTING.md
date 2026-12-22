# Load testing

## Done

- Single large table: see the results in [README_SCALING.md](README_SCALING.md).
- 100 blockchain entries at once, with all nodes and with one down.

## Not done yet

- Many people working at the same time
- Files near the 2 GB upload limit
- Several app servers behind a load balancer
- A run of several hours

Do these on your production hardware before launch, because the results depend on its memory.

## Suggested test

1. Use a copy of production with made-up data.
2. Upload your largest expected file, and watch memory while unlocking, filtering and saving.
3. Have 20 people, or a script using the [API](../api/README_API.md), unlock and filter at the same time.
4. Pass if pages answer within 3 seconds, memory stays below 80%, and `enhancex-admin status` stays clean.
