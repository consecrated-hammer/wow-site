import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';

// Synthetic client evidence, never a player's captured export.
export function largeAchievementSnapshot(capturedAt) {
  const achievements = JSON.parse(readFileSync(new URL('./hammerlink-achievements.json', import.meta.url), 'utf8'));
  const template = achievements.entries[0];
  achievements.capturedAt = capturedAt;
  achievements.collectionStartedAt = capturedAt;
  achievements.collectionFinishedAt = capturedAt;
  achievements.entries = Array.from({ length: 8192 }, (_, index) => ({
    ...template,
    achievementID: index + 1,
    name: `Synthetic achievement ${index + 1}`,
    description: Array.from({ length: 4 }, (_, part) => createHash('sha256').update(`${index}:${part}`).digest('hex')).join(''),
    criteriaTotal: 4,
    criteria: Array.from({ length: 4 }, (_, part) => ({
      ...template.criteria[0], index: part + 1, criteriaID: index * 4 + part + 1,
      description: 'Synthetic criterion progress. '.repeat(16),
    })),
  }));
  Object.assign(achievements.summary, { exported: 8192, incomplete: 8192, criteriaExported: 32768 });
  return {
    format: 3, capturedAt,
    character: { name: 'Test', realm: 'Test Realm', region: 1, class: 'PALADIN', level: 90 },
    exportOptions: { achievements: true }, achievements,
  };
}
