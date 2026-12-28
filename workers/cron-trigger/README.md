# Free clock for the Phase 6 demo recorder (Cloudflare Worker)

GitHub's own `schedule` trigger is not reliable for small or new public
repositories. In December 2026, many such repositories got runs hours late or
only a small part of their scheduled slots. A manual trigger (`workflow_dispatch`)
starts in seconds.

This small Worker uses the **Cloudflare Workers Free plan** (no card, no charge):

- One Cron Trigger every 5 minutes: `2-59/5 * * * *` (UTC).
- The `scheduled()` handler sends one `workflow_dispatch` request to
  `2345678muhd/signal-ai-pro-phase6-demo` workflow `phase6-demo.yml`.
- GitHub Actions then does the scan and GitHub Pages serves the page.
- The Worker has no trigger endpoint. Its health URL only returns JSON status.

## One-time setup (about 5 minutes)

1. Create a free Cloudflare account (no card): https://dash.cloudflare.com/sign-up
2. Create a GitHub fine-grained token: https://github.com/settings/personal-access-tokens/new
   - Token name: `phase6-demo-clock`
   - Expiration: 7 days or 30 days (choose a date after the test)
   - Repository access: Only select repositories -> `2345678muhd/signal-ai-pro-phase6-demo`
   - Repository permissions: **Actions: Read and write** (Metadata: Read-only is automatic)
3. Save these three values as Freebuff project secrets (Settings -> Project settings -> Secrets):
   - `CLOUDFLARE_API_TOKEN`
   - `CLOUDFLARE_ACCOUNT_ID`
   - `GH_DISPATCH_TOKEN`
4. Deploy from the project folder:

   ```
   cd phase6_public_demo/workers/cron-trigger
   npx wrangler deploy
   npx wrangler secret put GH_DISPATCH_TOKEN
   ```

## Stop the clock

Delete the Worker in the Cloudflare dashboard, or remove its Cron Trigger.
Nothing else needs to change.

## Verify

- Cloudflare dashboard -> Workers & Pages -> `phase6-demo-clock` -> Logs.
  You should see `dispatch  status 204` about every 5 minutes.
- GitHub repo -> Actions tab: new runs with event `workflow_dispatch`.
- Page: https://2345678muhd.github.io/signal-ai-pro-phase6-demo/
  The "Last scan" time should be at most about 10 minutes old.
