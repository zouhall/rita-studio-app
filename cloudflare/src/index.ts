import { DurableObject, WorkerEntrypoint } from "cloudflare:workers";

export interface Env {
  MEDIA_BUCKET: R2Bucket;
  RITA_CONTAINER: DurableObjectNamespace<RitaStudioContainer>;
  CF_VERSION_METADATA?: { id: string; tag?: string; timestamp?: string };

  // Public runtime vars (wrangler.jsonc)
  OH_HOSTED?: string;
  OH_DEFAULT_PROVIDER?: string;
  RITA_REQUIRE_AUTH?: string;
  RITA_SIGNUP_MODE?: string;
  RITA_DAILY_LIMIT_USD?: string;
  RITA_GLOBAL_DAILY_LIMIT_USD?: string;
  RITA_RPM_LIMIT?: string;
  CONTAINER_INSTANCE?: string;
  CONTAINER_IDLE_SECONDS?: string;

  // Worker secrets (`wrangler secret put ...`)
  DATABASE_URL?: string;
  RITA_ENGINE_API_KEY?: string;
  OH_TENANT_SECRET?: string;
  RITA_ADMIN_EMAIL?: string;
  RITA_ADMIN_PASSWORD?: string;
  RITA_ADMIN_TOKEN?: string;
  RITA_ADMIN_INVITE_CODE?: string;
  RITA_ACCESS_CODES?: string;
}

const CONTAINER_PORT = 8787;
const R2_BRIDGE_HOST = "rita.r2";
const MEDIA_NAME_RE = /^[a-f0-9]{32}\.[a-z0-9]{1,8}$/;
const VALID_INSTANCES = new Set([
  "lite",
  "basic",
  "standard-1",
  "standard-2",
  "standard-3",
  "standard-4",
]);

const DB_KEY_RE = /^_db\/[A-Za-z0-9_.\-\/]+\.db$/;

/**
 * Outbound HTTP bridge intercepted from inside the container (`http://rita.r2/<key>`).
 * Gives Python `storage.py` and `db.py` direct zero-credential access to Cloudflare R2.
 */
export class R2Gateway extends WorkerEntrypoint<Env> {
  async fetch(request: Request): Promise<Response> {
    const url = new URL(request.url);
    const key = decodeURIComponent(url.pathname.replace(/^\/+/, ""));

    if (request.method === "GET" && key === "_db_list") {
      const keys: string[] = [];
      let cursor: string | undefined;
      do {
        const listed = await this.env.MEDIA_BUCKET.list({
          prefix: "_db/",
          cursor,
        });
        for (const obj of listed.objects) {
          if (DB_KEY_RE.test(obj.key)) {
            keys.push(obj.key);
          }
        }
        cursor = listed.truncated ? listed.cursor : undefined;
      } while (cursor);
      return Response.json({ keys });
    }

    const isDbKey = DB_KEY_RE.test(key) && !key.includes("..");
    const isMediaKey = Boolean(key) && !key.includes("..") && !key.includes("/");
    if (!isDbKey && !isMediaKey) {
      return new Response("Invalid key", { status: 400 });
    }

    if (request.method === "GET" || request.method === "HEAD") {
      const obj = await this.env.MEDIA_BUCKET.get(key);
      if (!obj) {
        return new Response("Not found", { status: 404 });
      }
      const headers = new Headers();
      obj.writeHttpMetadata(headers);
      headers.set("etag", obj.httpEtag);
      headers.set("content-length", String(obj.size));
      if (request.method === "HEAD") {
        return new Response(null, { status: 200, headers });
      }
      return new Response(obj.body, { status: 200, headers });
    }

    if (request.method === "PUT") {
      const contentType =
        request.headers.get("content-type") || "application/octet-stream";
      await this.env.MEDIA_BUCKET.put(key, request.body, {
        httpMetadata: {
          contentType,
          cacheControl: isDbKey
            ? "private, no-store"
            : "public, max-age=31536000, immutable",
        },
      });
      return new Response("ok", { status: 200 });
    }

    if (request.method === "DELETE") {
      await this.env.MEDIA_BUCKET.delete(key);
      return new Response(null, { status: 204 });
    }

    return new Response("Method not allowed", { status: 405 });
  }
}

/**
 * Durable Object controller for the RITA STUDIO Python container.
 * Uses native `ctx.container` API with PlanetScale Postgres + R2 outbound bridge.
 */
export class RitaStudioContainer extends DurableObject<Env> {
  private starting?: Promise<void>;
  private activeConfigHash?: string;

  constructor(ctx: DurableObjectState, env: Env) {
    super(ctx, env);
    if (ctx.container?.running) {
      void ctx.blockConcurrencyWhile(() =>
        ctx.container!.setInactivityTimeout(this.inactivityTimeoutMs()),
      );
    }
  }

  private inactivityTimeoutMs(): number {
    const raw = Number(this.env.CONTAINER_IDLE_SECONDS || "900");
    const secs = Number.isFinite(raw) && raw >= 60 ? raw : 900;
    return secs * 1000;
  }

  private containerEnv(): Record<string, string> {
    const out: Record<string, string> = {
      HOST: "0.0.0.0",
      PORT: String(CONTAINER_PORT),
      DATA_DIR: "/tmp/rita-data",
      OH_HOSTED: this.env.OH_HOSTED || "1",
      OH_BASE_PATH: "",
      OH_DEFAULT_PROVIDER: this.env.OH_DEFAULT_PROVIDER || "rita",
      RITA_REQUIRE_AUTH: this.env.RITA_REQUIRE_AUTH || "1",
      RITA_SIGNUP_MODE: this.env.RITA_SIGNUP_MODE || "open",
      RITA_DAILY_LIMIT_USD: this.env.RITA_DAILY_LIMIT_USD || "5.0",
      RITA_GLOBAL_DAILY_LIMIT_USD:
        this.env.RITA_GLOBAL_DAILY_LIMIT_USD || "100.0",
      RITA_RPM_LIMIT: this.env.RITA_RPM_LIMIT || "30",
      R2_BRIDGE_URL: `http://${R2_BRIDGE_HOST}`,
    };

    const optionalSecrets: Array<keyof Env> = [
      "DATABASE_URL",
      "RITA_ENGINE_API_KEY",
      "OH_TENANT_SECRET",
      "RITA_ADMIN_EMAIL",
      "RITA_ADMIN_PASSWORD",
      "RITA_ADMIN_TOKEN",
      "RITA_ADMIN_INVITE_CODE",
      "RITA_ACCESS_CODES",
    ];
    for (const key of optionalSecrets) {
      const val = this.env[key];
      if (typeof val === "string" && val.length > 0) {
        out[key] = val;
      }
    }
    return out;
  }

  private async desiredConfigHash(
    version: string,
    image: string,
    instance: string,
    env: Record<string, string>,
  ): Promise<string> {
    const payload = JSON.stringify({ version, image, instance, env });
    const buf = await crypto.subtle.digest(
      "SHA-256",
      new TextEncoder().encode(payload),
    );
    return Array.from(new Uint8Array(buf))
      .map((b) => b.toString(16).padStart(2, "0"))
      .join("");
  }

  private async startAndWaitForPort(): Promise<void> {
    const container = this.ctx.container;
    if (!container) {
      throw new Error("Container binding unavailable on Durable Object");
    }

    const requestedInstance = (
      this.env.CONTAINER_INSTANCE || "standard-1"
    ).trim();
    const instance = VALID_INSTANCES.has(requestedInstance)
      ? requestedInstance
      : "standard-1";
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    const imageRef = (container as any).images.app;
    const version = this.env.CF_VERSION_METADATA?.id || "";
    const env = this.containerEnv();
    const desiredHash = await this.desiredConfigHash(
      version,
      String(imageRef),
      instance,
      env,
    );

    if (container.running && this.activeConfigHash === desiredHash) {
      await container.setInactivityTimeout(this.inactivityTimeoutMs());
      return;
    }

    const storedHash =
      this.activeConfigHash ??
      (await this.ctx.storage.get<string>("runningConfigHash"));

    if (container.running && storedHash !== desiredHash) {
      try {
        await container.destroy();
      } catch {
        // Container may already be stopping
      }
      for (let i = 0; i < 40 && container.running; i++) {
        await scheduler.wait(100);
      }
    }

    if (!container.running) {
      // Intercept http://rita.r2/... directly to R2Gateway with zero S3 credentials
      await container.interceptOutboundHttp(
        R2_BRIDGE_HOST,
        // eslint-disable-next-line @typescript-eslint/no-explicit-any
        (this.ctx.exports as any).R2Gateway({ props: {} }),
      );

      // enableInternet: true is REQUIRED for PlanetScale Postgres (TCP 5432) & RITA Engine HTTPS
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      (container as any).start({
        image: imageRef,
        instance,
        enableInternet: true,
        env,
      });
      await this.ctx.storage.put("runningConfigHash", desiredHash);
    }

    this.activeConfigHash = desiredHash;
    await container.setInactivityTimeout(this.inactivityTimeoutMs());

    const port = container.getTcpPort(CONTAINER_PORT);
    for (let i = 0; i < 120; i++) {
      try {
        const res = await port.fetch("http://container/health");
        if (res.ok) return;
      } catch {
        // Container process still booting
      }
      await scheduler.wait(250);
    }
    throw new Error(
      `RITA STUDIO container did not become ready on port ${CONTAINER_PORT}`,
    );
  }

  async fetch(request: Request): Promise<Response> {
    this.starting ??= this.startAndWaitForPort().finally(() => {
      this.starting = undefined;
    });
    await this.starting;

    const origUrl = new URL(request.url);
    const targetUrl = new URL(request.url);
    targetUrl.protocol = "http:";
    targetUrl.host = "container";

    const headers = new Headers(request.headers);
    headers.set("x-forwarded-host", origUrl.host);
    headers.set("x-forwarded-proto", origUrl.protocol.replace(":", ""));
    headers.delete("host");

    const forwarded = new Request(targetUrl.toString(), {
      method: request.method,
      headers,
      body:
        request.method === "GET" || request.method === "HEAD"
          ? undefined
          : request.body,
      redirect: "manual",
    });

    return this.ctx.container!.getTcpPort(CONTAINER_PORT).fetch(forwarded);
  }
}

/**
 * Serve immutable media files (`/files/<hex>.<ext>`) directly from Cloudflare R2 at the edge
 * with Range + ETag + 1-year immutable caching — zero container wake-up, zero egress fee.
 */
async function tryServeMediaFromEdge(
  request: Request,
  env: Env,
): Promise<Response | null> {
  if (request.method !== "GET" && request.method !== "HEAD") {
    return null;
  }
  const url = new URL(request.url);
  if (!url.pathname.startsWith("/files/")) {
    return null;
  }
  const name = url.pathname.slice("/files/".length);
  if (!MEDIA_NAME_RE.test(name)) {
    return null;
  }

  const rangeHeader = request.headers.get("range");
  const obj = await env.MEDIA_BUCKET.get(name, {
    range: rangeHeader ? request.headers : undefined,
    onlyIf: request.headers,
  });
  if (!obj) {
    return null;
  }

  const headers = new Headers();
  obj.writeHttpMetadata(headers);
  headers.set("etag", obj.httpEtag);
  headers.set("accept-ranges", "bytes");
  headers.set(
    "cache-control",
    headers.get("cache-control") || "public, max-age=31536000, immutable",
  );
  headers.set("x-served-by", "rita-r2-edge");

  // Conditional 304 (body absent when onlyIf failed)
  if (!("body" in obj) || obj.body === null) {
    return new Response(null, { status: 304, headers });
  }

  if (request.method === "HEAD") {
    headers.set("content-length", String(obj.size));
    return new Response(null, { status: 200, headers });
  }

  if (rangeHeader && obj.range && "offset" in obj.range) {
    const start = obj.range.offset ?? 0;
    const len = obj.range.length ?? obj.size - start;
    const end = start + len - 1;
    headers.set("content-range", `bytes ${start}-${end}/${obj.size}`);
    headers.set("content-length", String(len));
    return new Response(obj.body, { status: 206, headers });
  }

  headers.set("content-length", String(obj.size));
  return new Response(obj.body, { status: 200, headers });
}

const ALLOWED_HOSTS = new Set([
  "app.rita.studio",
  "rita-origin.comrad.work",
  "rita.comrad.ai",
]);

export default {
  async fetch(request: Request, env: Env): Promise<Response> {
    const host = new URL(request.url).hostname.toLowerCase();
    if (!ALLOWED_HOSTS.has(host) && !host.endsWith(".workers.dev")) {
      return fetch(request);
    }
    const edgeMedia = await tryServeMediaFromEdge(request, env);
    if (edgeMedia) {
      return edgeMedia;
    }
    const stub = env.RITA_CONTAINER.getByName("primary");
    return stub.fetch(request);
  },
} satisfies ExportedHandler<Env>;
