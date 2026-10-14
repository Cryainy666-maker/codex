import { sqliteTable, text } from 'drizzle-orm/sqlite-core';
export const rankingState = sqliteTable('ranking_state', {
  key: text('key').primaryKey(),
  value: text('value').notNull(),
});
