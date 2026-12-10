/** Browser always calls same-origin /api; Next proxies to Django in dev, Nginx does it in production.
 * Django URLs end with "/", so Next must neither strip it (308 redirect) nor drop it when proxying:
 * a POST to a slash-less Django URL fails (APPEND_SLASH cannot redirect a POST). */
const backend = process.env.BACKEND_URL || "http://localhost:8000";
export default {
  reactStrictMode: true,
  skipTrailingSlashRedirect: true,
  async rewrites() {
    return [
      { source: "/api/:path*/", destination: `${backend}/api/:path*/` },
      { source: "/api/:path*", destination: `${backend}/api/:path*` },
    ];
  },
};
