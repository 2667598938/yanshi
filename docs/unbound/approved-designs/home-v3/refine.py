from pathlib import Path
p=Path(__file__).parent
s=(p.parent/'unbound-redesign-home-r2/preview-fixture.html').read_text()
s=s.replace('</style></head>',(p/'motion.css').read_text()+'</style></head>')
s=s.replace('<div class="shade"></div><div class="herotop">','<div class="shade"></div><div class="hero-progress" aria-hidden="true"><i></i></div><div class="herotop">',1)
s=s.replace('<h1>番茄钟</h1><p>专注页面入口演示，完整计时工作台将在下一阶段单独设计。</p>','<h1>番茄钟</h1><p>仅验证首页进入、返回与计时连续性；完整物件设计另行验收。</p>')
s=s.replace('</script></body>',(p/'web/src/utils/homeMotion.mjs').read_text().replace('export function','function')+(p/'refinement.js').read_text()+'</script></body>')
(p/'preview-fixture.html').write_text(s)
