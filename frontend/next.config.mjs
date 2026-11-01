/** @type {import('next').NextConfig} */
const backend = process.env.BACKEND_URL || "http://localhost:8000";
const staticExport = process.env.STATIC_EXPORT === "1";

const nextConfig = {
  reactStrictMode: true,
  poweredByHeader: false,
  // Para Cloudflare Pages se genera un sitio estático (STATIC_EXPORT=1) y el navegador
  // llama directamente al backend en NEXT_PUBLIC_API_URL (mismo dominio raíz, HTTPS).
  ...(staticExport
    ? { output: "export", images: { unoptimized: true } }
    : {
        // En desarrollo, /api se reenvía al backend: misma origen, cookie de sesión httpOnly.
        async rewrites() {
          return [{ source: "/api/:path*", destination: `${backend}/api/:path*` }];
        },
      }),
};

export default nextConfig;
