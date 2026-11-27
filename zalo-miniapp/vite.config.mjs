import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import zaloMiniApp from 'zmp-vite-plugin';

export default defineConfig({
  root: '.',
  envDir: '.',
  base: '',
  plugins: [zaloMiniApp(), react()],
  server: {
    proxy: {
      '/api': {
        target: process.env.MEDIGUARD_DEV_API_PROXY || 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
    },
  },
  build: { assetsInlineLimit: 0 },
});
