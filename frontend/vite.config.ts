import { defineConfig, loadEnv } from 'vite';
import { sveltekit } from '@sveltejs/kit/vite';
import adapter from '@sveltejs/adapter-node';
export default defineConfig(({ mode }) => {
  const host = loadEnv(mode, process.cwd(), 'AOE_DEV_HOST').AOE_DEV_HOST;
  return {
    server: { allowedHosts: host ? [host] : [] },
    plugins: [sveltekit({ adapter: adapter() })],
  };
});
