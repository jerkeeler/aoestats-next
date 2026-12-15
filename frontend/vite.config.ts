import { defineConfig, loadEnv } from 'vite';
import { sveltekit } from '@sveltejs/kit/vite';
import adapter from '@sveltejs/adapter-node';
import { plausibleEndpoint, plausibleScript } from './src/lib/analytics.ts';
export default defineConfig(({ mode }) => {
  const admin = mode === 'admin' || process.env.AOE_ADMIN_CHECK === '1';
  const host = loadEnv(mode, process.cwd(), 'AOE_DEV_HOST').AOE_DEV_HOST;
  return {
    server: { allowedHosts: host ? [host] : [] },
    plugins: [
      sveltekit({
        appDir: admin ? '_owner' : '_app',
        csp: {
          mode: 'nonce',
          directives: {
            'default-src': ['self'],
            'script-src': admin ? ['self'] : ['self', plausibleScript],
            'connect-src': admin ? ['self'] : ['self', plausibleEndpoint],
            'style-src': ['self', 'unsafe-inline'],
            'object-src': ['none'],
            'base-uri': ['self'],
            'form-action': ['self'],
            'frame-ancestors': ['none'],
          },
        },
        adapter: adapter({ out: admin ? 'build/admin' : 'build/public' }),
        files: admin ? { routes: 'src/owner', hooks: { server: 'src/owner.server' } } : {},
      }),
    ],
  };
});
