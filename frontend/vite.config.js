import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],

  server: {
    port: 5173,
    // Fail loudly if 5173 is taken instead of quietly moving to 5174. A silent
    // move breaks every URL that is written down — the README, the launcher's
    // banner, stop.sh — and the usual cause is an orphaned dev server from a
    // previous run, which is worth being told about rather than working around.
    strictPort: true,
    // Proxy API calls to FastAPI in development so the browser sees one origin.
    proxy: {
      '/api': { target: 'http://localhost:8000', changeOrigin: true },
      '/static': { target: 'http://localhost:8000', changeOrigin: true },
    },
  },

  // An inline (empty) PostCSS config, deliberately. Without it Vite searches
  // every parent directory for a postcss.config.* and will happily adopt one
  // belonging to an unrelated project higher up the tree — a Tailwind config in
  // the user's home folder, say — then crash on the first CSS import because
  // that plugin is not installed here. This project needs no PostCSS plugins,
  // so stating that stops the search at the project root.
  css: { postcss: {} },

  build: { outDir: 'dist', sourcemap: false },

  // ── Tests ─────────────────────────────────────────────────────────────────
  // jsdom rather than a real browser: these are component tests, not end-to-end
  // ones. They assert what a user sees and can click, without the cost of
  // launching Chromium for every run.
  test: {
    environment: 'jsdom',
    globals: true,
    setupFiles: './src/test/setup.js',
    css: false,          // styles are asserted by class name, not computed value
    restoreMocks: true,  // no mock leaks between tests
    coverage: {
      reporter: ['text', 'html'],
      include: ['src/**/*.{js,jsx}'],
      exclude: ['src/test/**', 'src/main.jsx'],
    },
  },
})
