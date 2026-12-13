import pg from 'pg';
import { DATABASE_URL } from '$app/env/private';

export const db = new pg.Pool({ connectionString: DATABASE_URL, max: 12, statement_timeout: 30000 });
