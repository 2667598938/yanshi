"""Prepare the candidate against the inspected upstream. Fails closed on any missing anchor.
Run only against a separate checked-out candidate tree. Does not commit or deploy.
"""
from pathlib import Path
import sys
base=Path(sys.argv[1]); here=Path(__file__).resolve().parent
home=base/'web/src/views/HomeView.vue'; school=base/'web/src/components/SchoolHero.vue'
h=home.read_text(); s=school.read_text()
def once(text, old, new):
    if text.count(old)!=1: raise ValueError('Unexpected source anchor: '+old[:100])
    return text.replace(old,new,1)
h=once(h,'<div class="page home-layout">','<div class="page home-layout unbound-home-r1">')
h=once(h,'    <div v-if="!app.heroCollapsed" id="home-dream-school"','    <div class="unbound-hero-grid">\n    <div v-if="!app.heroCollapsed" id="home-dream-school"')
h=once(h,'<SchoolHero compact :admission="admission" />','<SchoolHero compact home-presentation :admission="admission" />')
h=once(h,'    <NoticeBar />','    </div>\n    <NoticeBar />')
h+='\n<style scoped src="../assets/styles/home-redesign.css"></style>\n'
# Presentation class and manual pause use the existing album state machine.
# A separate prop is avoided: the wrapper class is passed through as a Vue class attribute.
h=once(h,'<SchoolHero compact home-presentation :admission="admission" />','<SchoolHero compact class="hero-home-presentation" :admission="admission" />')
s=once(s,'const albumPaused = ref(false)','const albumPaused = ref(false)\nconst albumManualPaused = ref(false)')
s=once(s,'      albumPaused.value ||','      albumPaused.value ||\n      albumManualPaused.value ||')
s=once(s,'v-if="albumImages.length > 1 && !compact"','v-if="albumImages.length > 1"')
s=once(s,'              <span class="album-count"','              <button type="button" class="album-nav" :aria-pressed="albumManualPaused" @click.stop="albumManualPaused = !albumManualPaused">{{ albumManualPaused ? \'播放\' : \'暂停\' }}</button>\n              <span class="album-count"')
s+='\n<style scoped src="../assets/styles/home-campus-redesign.css"></style>\n'
# All source anchors checked before writing anything.
for rel in ['web/src/assets/styles/home-redesign.css','web/src/assets/styles/home-campus-redesign.css']:
    target=base/rel
    if target.exists(): raise ValueError('Style already exists: '+rel)
for p,content in [(home,h),(school,s)]: p.write_text(content)
for rel in ['web/src/assets/styles/home-redesign.css','web/src/assets/styles/home-campus-redesign.css']:
    (base/rel).write_bytes((here/rel).read_bytes())
print('Prepared candidate: preserve existing HomeView and SchoolHero business handlers; run formatter, build, tests and real browser integration next.')
