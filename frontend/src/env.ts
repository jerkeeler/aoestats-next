import { defineEnvVars } from '@sveltejs/kit/env';
export const variables = defineEnvVars({
  DATABASE_URL: {},
  REDIS_URL: {},
  ADMIN_STEAM_ID: { schema: (value) => value ?? '' },
  SITE_ORIGIN: { schema: (value) => value ?? 'https://aoestats.io' },
});
