import type { HandleServerError } from '@sveltejs/kit/hooks';

// SvelteKit's default logger prints exception messages and their causes.
// Only the route template is safe here. Keep the framework's response defaults.
export const handleError: HandleServerError = ({ kind, event }) => {
  if (kind === 'unknown') console.error('Unexpected server error', event.route.id ?? '(unmatched)');
};
