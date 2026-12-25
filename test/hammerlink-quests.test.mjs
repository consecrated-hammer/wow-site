import test from 'node:test';
import assert from 'node:assert/strict';
import {validateQuestHistory} from '../lib/hammerlink-quests.mjs';
const fixture = () => ({schemaVersion:1,available:true,truncated:false,absenceMeans:'unknown',scope:'client_reported_completed_quest_flags',coverage:'client_completion_flags_not_lifetime_history',completionBasis:'client_reported',completionDatesAvailable:false,repeatCountsAvailable:false,capturedAt:1792185394,truncationReasons:[],entries:[{questID:42,completed:true}],summary:{exported:1,titlesExported:0,titlesUnavailable:1}});
test('optional, empty, unavailable and title-free quest history',()=>{
  validateQuestHistory(undefined,1792185394);
  const s=fixture();validateQuestHistory(s,s.capturedAt);
  s.summary.titlesUnavailable=0;s.summary.titlesOmittedForSize=1;validateQuestHistory(s,s.capturedAt);
  s.entries=[];s.summary={exported:0};validateQuestHistory(s,s.capturedAt);
  s.available=false;validateQuestHistory(s,s.capturedAt);
});
test('reject malformed completion evidence',()=>{
  for (const mutate of [s=>s.entries[0].completed=false,s=>s.entries[0].questID=Number.MAX_SAFE_INTEGER+1,s=>s.entries.push(s.entries[0]),s=>s.absenceMeans='incomplete',s=>s.summary.exported=2,s=>s.entries[0].title='x'.repeat(1025)]) {
    const s=fixture();mutate(s);assert.throws(()=>validateQuestHistory(s,s.capturedAt));
  }
  assert.throws(()=>validateQuestHistory(null,1792185394));
});
