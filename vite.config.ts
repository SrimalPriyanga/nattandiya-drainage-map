import react from '@vitejs/plugin-react'
import { defineConfig, loadEnv, type Connect, type Plugin } from 'vite'

/** The app is served from this sub-path unless BASE_PATH says otherwise (e.g. BASE_PATH=/). */
const DEFAULT_BASE_PATH = '/nattandiya/'

/** "nattandiya", "/nattandiya" and "/nattandiya/" all become "/nattandiya/"; "" or "/" become "/". */
function normalizeBasePath(value: string): string {
  const trimmed = value.trim().replace(/^\/+|\/+$/g, '')
  return trimmed ? `/${trimmed}/` : '/'
}

/**
 * Mirrors vercel.json static insights & admins routing during `vite dev` and `vite preview`,
 * preventing Vite's SPA fallback from serving the main map for directory or `admin/` alias URLs.
 */
function insightsStaticRoutesPlugin(base: string): Plugin {
  const middleware: Connect.NextHandleFunction = (req, res, next) => {
    const rawUrl = req.url ?? '/'
    const qIdx = rawUrl.indexOf('?')
    const pathname = qIdx >= 0 ? rawUrl.slice(0, qIdx) : rawUrl
    const search = qIdx >= 0 ? rawUrl.slice(qIdx) : ''

    const redirect = (target: string) => {
      res.statusCode = 302
      res.setHeader('Location', `${target}${search}`)
      res.end()
    }

    if (pathname === `${base}insights` || pathname === `${base}insights/admins`) {
      redirect(`${pathname}/`)
      return
    }
    if (pathname === `${base}insights/admin`) {
      redirect(`${base}insights/admins/`)
      return
    }
    if (pathname.startsWith(`${base}insights/admin/`)) {
      const rest = pathname.slice(`${base}insights/admin/`.length)
      redirect(`${base}insights/admins/${rest}`)
      return
    }
    if (pathname === `${base}insights/` || pathname === `${base}insights/admins/`) {
      req.url = `${pathname}index.html${search}`
    }

    next()
  }

  return {
    name: 'insights-static-routes',
    configureServer(server) {
      server.middlewares.use(middleware)
    },
    configurePreviewServer(server) {
      server.middlewares.use(middleware)
    },
  }
}

// https://vite.dev/config/
export default defineConfig(({ mode }) => {
  // '' prefix: read BASE_PATH from the shell or any .env file (it is never exposed to the client).
  const env = loadEnv(mode, process.cwd(), '')
  const base = normalizeBasePath(env.BASE_PATH ?? DEFAULT_BASE_PATH)

  return {
    base,
    build: {
      // Mirror the URL path on disk (dist/nattandiya/…), so a host can serve dist/ as its web root
      // and every file resolves without prefix-stripping rewrites — see vercel.json.
      outDir: `dist${base}`.replace(/\/$/, ''),
    },
    plugins: [react(), insightsStaticRoutesPlugin(base)],
  }
})
