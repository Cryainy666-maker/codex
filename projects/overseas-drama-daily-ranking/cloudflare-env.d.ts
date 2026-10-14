declare namespace Cloudflare {
  interface Env {
    DB?: D1Database;
    BUCKET?: R2Bucket;
    RANKING_OWNER_EMAIL?: string;
    RANKING_SERVICE_TOKEN_HASH?: string;
  }
}
