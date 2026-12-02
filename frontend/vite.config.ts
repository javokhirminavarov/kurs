import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
export default defineConfig(({ mode }) => ({
  plugins: [react(), { name: 'telegram-sdk', transformIndexHtml(html) {
    return mode === 'development' || mode === 'production' ? html : html.replace('<head>', '<head><script async src="https://telegram.org/js/telegram-web-app.js?65" onload="window.dispatchEvent(new Event(\'kurs:telegram-ready\'))"></script>');
  } }],
  build: { target: 'es2022' },
  server: { proxy: { '/api': { target: mode === 'auth-test' ? 'http://127.0.0.1:8001' : 'http://127.0.0.1:8000', changeOrigin: false, rewrite: path => path.replace(/^\/api/, '') } } },
}));
