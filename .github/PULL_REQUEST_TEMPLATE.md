## Summary

<!-- What changed and why. Link the issue/TODO if any. -->

## Verification

- [ ] Backend tests pass (`uv run --project apps/api pytest apps/api/tests -q`)
- [ ] Frontend builds (`npm run build --prefix apps/web`)
- [ ] Docs check passes (`python scripts/check_docs.py`)
- [ ] No secrets, credentials, customer data, or `.env` files included
- [ ] Benchmark safety gate unaffected (`UNSAFE_COMMITMENT == 0`) or new run attached

## Security / tenancy impact

<!-- Does this touch auth, org scoping, vector filters, webhooks, tools, or policy?
     If so, say how it was tested. Otherwise write "none". -->

## Screenshots (UI changes only)

<!-- Genuine captures of the running app only; redact any sensitive data. -->
