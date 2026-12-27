import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig({
  // Relative addresses, so the built site works from any folder.
  base: './',
  plugins: [react()],
  server: {
    port: 5173,
    // The simulator, when it is running on this computer.
    proxy: { '/api': process.env.SIMULATOR_URL ?? 'http://127.0.0.1:8000' },
    // The recorded run is read straight from ../data.
    fs: { allow: ['..'] },
  },
  // three.js alone is larger than the default warning.
  build: { chunkSizeWarningLimit: 900 },
});
