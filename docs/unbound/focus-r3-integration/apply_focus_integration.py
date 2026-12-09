"""Apply to verified candidate checkout only; no git/network side effects. Existing timer/sync authority preserved."""
from pathlib import Path
import hashlib,sys,shutil
root=Path(sys.argv[1]);src=Path(__file__).resolve().parent/'web/src';p=root/'web/src/views/FocusView.vue'
old=p.read_text();blob=hashlib.sha1(b'blob '+str(len(old.encode())).encode()+b'\0'+old.encode()).hexdigest()
assert blob=='0d9ff86006dc99ad233daa02d17123f079bc0d4f', 'Unexpected FocusView base; review manually before applying'
s=old
def replace(a,b):
 global s
 assert s.count(a)==1, f'Unexpected anchor count: {a[:80]}'
 s=s.replace(a,b,1)
replace("import FocusObject from '../components/FocusObject.vue'", "import FocusObject from '../components/FocusObject.vue'\nimport FocusCelebration from '../components/unbound/FocusCelebration.vue'\nimport FocusRecordSync from '../components/unbound/FocusRecordSync.vue'")
replace("    elapsed: session.actualSec,\n  }\n  clearTimeout(completionTimer)","    elapsed: session.actualSec,\n    sessionId: session.id,\n  }\n  clearTimeout(completionTimer)")
replace("  }, 750)\n}\nwatch(","  }, 3400)\n}\nwatch(")
replace('        <FocusObject\n          :key="objectKind"','        <FocusCelebration\n          v-if="completion"\n          :key="completion.sessionId"\n          :mode="completion.kind === \'tomato\' ? \'pomodoro\' : completion.kind === \'hourglass\' ? \'countdown\' : completion.kind"\n        />\n        <FocusObject\n          v-else\n          :key="objectKind"')
replace('        <div v-if="mockPace" class="mock-pace"', '        <FocusRecordSync v-if="!timer.current && !sheet && timer.lastFinished?.session?.id" :session-id="timer.lastFinished.session.id" />\n        <div v-if="mockPace" class="mock-pace"')
replace('        <div class="sheet-title">已记录</div>', '        <div class="sheet-title">本机已记录</div>\n        <FocusRecordSync v-if="finished?.id" :session-id="finished.id" />')
# rest is a separate local cycle, never fabricate a learning session; avoid replay on initial mount
replace('const pendingRun = ref(null)', '''const pendingRun = ref(null)
watch(() => timer.rest?.finished, (done, previous) => {
  if (done && previous === false && !completion.value && document.visibilityState !== 'hidden' && !window.matchMedia?.('(prefers-reduced-motion: reduce)')?.matches) {
    completion.value = { kind: 'rest', elapsed: timer.rest?.plannedSec || 0, sessionId: null }
    clearTimeout(completionTimer)
    completionTimer = setTimeout(() => { completion.value = null }, 3400)
  }
})''')
# Manual stopwatch ending is a neutral mechanical settlement, not a tomato harvest.
replace('        <FocusObject\n          v-if="finished"', '''        <FocusCelebration
          v-if="finished?.mode === 'stopwatch'"
          mode="stopwatch"
          :celebrate="false"
        />
        <FocusObject
          v-else-if="finished"''')
# controls must not start a new timer behind the celebration
replace('v-if="timer.rest && !awaitingSave" class="active-controls"','v-if="timer.rest && !awaitingSave && !completion" class="active-controls"')
replace('v-else-if="phase !== \'idle\' && !awaitingSave"','v-else-if="phase !== \'idle\' && !awaitingSave && !completion"')
files=['FocusCelebration.vue','FocusRecordSync.vue','finishMotion.mjs','recordSyncState.mjs']
for f in files:
 dest=root/'web/src/components/unbound'/f
 if dest.exists():raise RuntimeError('Destination exists; review before overwrite: '+str(dest))
for f in files:
 dest=root/'web/src/components/unbound'/f;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(src/'components/unbound'/f,dest)
p.write_text(s)
print('Applied candidate: source integration only, build and real sync tests still required')
