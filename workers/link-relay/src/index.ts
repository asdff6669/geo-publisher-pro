interface Env {
  LINKS: KVNamespace;
  CF_WORKERS_TOKEN: string;
  PUBLIC_URL?: string;
}

interface LinkRecord {
  target: string;
  client_id?: string;
  created_at: string;
  hit_count: number;
  last_referrer?: string;
  last_ip?: string;
}

export default {
  async fetch(request: Request, env: Env): Promise<Response> {
    const url = new URL(request.url);

    if (request.method === "POST" && url.pathname === "/api/create") {
      if (request.headers.get("X-Tongwei-Token") !== env.CF_WORKERS_TOKEN) {
        return Response.json({ error: "unauthorized" }, { status: 401 });
      }
      const body = await request.json<Record<string, string>>();
      if (!body.target || !/^https?:\/\//i.test(body.target)) {
        return Response.json({ error: "target must be an HTTP(S) URL" }, { status: 400 });
      }
      const target = new URL(body.target);
      for (const key of ["utm_source", "utm_medium", "utm_campaign", "utm_content"]) {
        if (body[key]) target.searchParams.set(key, body[key]);
      }
      const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(`${target}|${body.client_id || ""}`));
      const shortId = Array.from(new Uint8Array(digest).slice(0, 6), b => b.toString(16).padStart(2, "0")).join("");
      const record: LinkRecord = { target: target.toString(), client_id: body.client_id, created_at: new Date().toISOString(), hit_count: 0 };
      await env.LINKS.put(shortId, JSON.stringify(record));
      const publicUrl = `${(env.PUBLIC_URL || url.origin).replace(/\/$/, "")}/${shortId}`;
      return Response.json({ short_id: shortId, public_url: publicUrl }, { status: 201 });
    }

    if (request.method === "GET") {
      const shortId = url.pathname.replace(/^\/+|\/+$/g, "");
      if (!shortId || shortId.includes("/")) return new Response("Not found", { status: 404 });
      const record = await env.LINKS.get<LinkRecord>(shortId, "json");
      if (!record) return new Response("Not found", { status: 404 });
      record.hit_count += 1;
      record.last_referrer = request.headers.get("Referer") || "";
      record.last_ip = request.headers.get("CF-Connecting-IP") || "";
      await env.LINKS.put(shortId, JSON.stringify(record));
      return Response.redirect(record.target, 302);
    }

    return new Response("Method not allowed", { status: 405 });
  },
};
