// Free clock for the Phase 6 demo recorder.
// Cloudflare Workers Free plan: Cron Trigger calls GitHub workflow_dispatch.
// No paid plan, no card. The GitHub token is a Worker secret (GH_DISPATCH_TOKEN).

async function dispatch(env, cron) {
  const url = `https://api.github.com/repos/${env.OWNER}/${env.REPO}/actions/workflows/${env.WORKFLOW}/dispatches`;
  for (let attempt = 1; attempt <= 2; attempt++) {
    try {
      const res = await fetch(url, {
        method: "POST",
        headers: {
          Authorization: `Bearer ${env.GH_DISPATCH_TOKEN}`,
          Accept: "application/vnd.github+json",
          "User-Agent": "phase6-demo-clock",
          "X-GitHub-Api-Version": "2022-11-28",
        },
        body: JSON.stringify({ ref: env.REF || "main" }),
      });
      console.log("dispatch", cron || "", "status", res.status);
      if (res.ok) return;
      if (res.status >= 400 && res.status < 500) return;
    } catch (e) {
      console.log("dispatch error", String(e));
    }
    await new Promise((r) => setTimeout(r, 5000));
  }
}

export default {
  async scheduled(event, env, ctx) {
    ctx.waitUntil(dispatch(env, event.cron));
  },
  async fetch(request, env) {
    // Health page only. Never triggers a run.
    return Response.json({
      ok: true,
      service: "phase6-demo-clock",
      repo: `${env.OWNER}/${env.REPO}`,
      workflow: env.WORKFLOW,
      note: "Cron Trigger only calls GitHub workflow_dispatch.",
    });
  },
};
