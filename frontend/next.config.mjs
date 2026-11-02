/** @type {import('next').NextConfig} */
const backend = process.env.BACKEND_URL || "http://localhost:8000";
const staticExport = process.env.STATIC_EXPORT === "1";

const nextConfig = {
  reactStrictMode: true,
  poweredByHeader: false,
  // Publicación (Cloud Run): STATIC_EXPORT=1 genera la interfaz estática en /out y el backend la sirve
  // desde la misma dirección que la API, así la cookie de sesión funciona sin configuración extra.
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
