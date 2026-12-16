import { fileURLToPath } from 'node:url';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';
import { defineConfig } from 'vite';

const r = (p: string) => fileURLToPath(new URL(p, import.meta.url));

// Builds one JS + one CSS file into _site/assets/. scripts/build_site.py writes the HTML pages
// (with their data embedded) that load them, so every URL keeps working under /disklosed/.
export default defineConfig({
  base: './',
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: {
      cn: r('./src/lib/cn.ts'),
      '@animate-ui/react': r('./src/vendor/animate-ui'),
    },
  },
  build: {
    outDir: r('../_site/assets'),
    emptyOutDir: true,
    cssCodeSplit: false,
    rollupOptions: {
      input: r('./src/main.tsx'),
      output: { entryFileNames: 'app.js', chunkFileNames: 'app-[hash].js', assetFileNames: 'app.[ext]' },
    },
  },
});
