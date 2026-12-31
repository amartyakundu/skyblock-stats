// SkyBlock Stats backend: holds the Hypixel key, only answers player lookups
// Routes:
//   GET /profiles?uuid=<player uuid>     -> Hypixel /v2/skyblock/profiles
//   GET /museum?profile=<profile id>     -> Hypixel /v2/skyblock/museum
//   GET /garden?profile=<profile id>     -> Hypixel /v2/skyblock/garden

const HYPIXEL = "https://api.hypixel.net/v2/skyblock/";
const CACHE_SECONDS = 5 * 60;   // same player within 5 min -> no new Hypixel call

// uuid: 32 hex chars, dashes optional
const UUID_PATTERN = /^[0-9a-f]{8}-?[0-9a-f]{4}-?[0-9a-f]{4}-?[0-9a-f]{4}-?[0-9a-f]{12}$/i;

// the only things this backend will ask Hypixel for
const ROUTES = {
  "/profiles": { param: "uuid", hypixelPath: "profiles" },
  "/museum": { param: "profile", hypixelPath: "museum" },
  "/garden": { param: "profile", hypixelPath: "garden" },
};

function reply(status, data, extraHeaders = {}) {
  return new Response(JSON.stringify(data), {
    status,
    headers: { "content-type": "application/json", ...extraHeaders },
  });
}

export default {
  async fetch(request, env, ctx) {
    if (request.method !== "GET") {
      return reply(405, { success: false, cause: "Only GET is allowed" });
    }

    const url = new URL(request.url);
    const route = ROUTES[url.pathname];
    if (!route) {
      return reply(404, { success: false, cause: "Unknown route" });
    }

    // anything that isn't a uuid gets rejected, so this can't be used as a general proxy
    const id = (url.searchParams.get(route.param) || "").replaceAll("-", "").toLowerCase();
    if (!UUID_PATTERN.test(id)) {
      return reply(400, { success: false, cause: `Missing or invalid ${route.param}` });
    }

    // cached answer first: costs no Hypixel request and no rate limit
    const cacheKey = new Request(`https://cache.skyblock-stats/${route.hypixelPath}/${id}`);
    const cache = caches.default;
    const cached = await cache.match(cacheKey);
    if (cached) {
      const hit = new Response(cached.body, cached);
      hit.headers.set("x-cache", "HIT");
      return hit;
    }

    // per-user limit (by IP), only for lookups that would reach Hypixel
    const ip = request.headers.get("cf-connecting-ip") || "unknown";
    const { success } = await env.USER_LIMIT.limit({ key: ip });
    if (!success) {
      return reply(429, { success: false, cause: "Too many lookups, try again in a minute" },
                   { "retry-after": "60" });
    }

    const hypixelResponse = await fetch(`${HYPIXEL}${route.hypixelPath}?${route.param}=${id}`, {
      headers: { "API-Key": env.HYPIXEL_KEY },
    });

    // Hypixel's own limit hit: tell the app to wait instead of retrying straight away
    if (hypixelResponse.status === 429) {
      const wait = hypixelResponse.headers.get("retry-after") || "60";
      return reply(429, { success: false, cause: "Server is busy, try again soon" },
                   { "retry-after": wait });
    }

    const body = await hypixelResponse.text();
    const response = new Response(body, {
      status: hypixelResponse.status,
      headers: { "content-type": "application/json", "x-cache": "MISS" },
    });

    // only good answers get cached
    if (hypixelResponse.ok) {
      const toCache = response.clone();
      toCache.headers.set("cache-control", `public, max-age=${CACHE_SECONDS}`);
      ctx.waitUntil(cache.put(cacheKey, toCache));
    }
    return response;
  },
};
