"""HerEvo mark (seed -> woman -> flower): static and animated SVGs, app icon, PNG sizes. Shapes come from make.py."""
import importlib.util, json
spec = importlib.util.spec_from_file_location('m', 'make_mark.py'); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
S = {k: v[0] for k, v in m.shapes.items()}
PLUM, LIGHT = '#7B2D4B', '#FFF6F0'
def parts(ink, anim, uid):
    a = (lambda d: f' style="animation-delay:{d}s"') if anim else (lambda d: '')
    return (f'<g class="{uid}" fill="{ink}">'
            f'<g class="{uid}b"><path d="{S["body"]}"/></g>'
            f'<path class="{uid}lr" d="{S["anch"]}"{a(0.8)}/>'
            f'<path class="{uid}ll" d="{S["hem"]}"{a(1.0)}/>'
            f'<circle class="{uid}h" cx="64" cy="49" r="4.6"{a(1.05)}/>'
            f'<path class="{uid}al" d="{S["armL"]}"{a(1.3)}/>'
            f'<path class="{uid}ar" d="{S["armR"]}"{a(1.3)}/>'
            f'<path class="{uid}bd" d="{S["inner"]}"{a(1.7)}/>'
            f'<circle class="{uid}s" cx="66" cy="118" r="2.8"/></g>')
def css(uid):
    # same timing as the film: seed .0s, body rises .27-1.1s, leaves .8-1.4, head 1.05, arms open 1.3-2.1, bud 1.7-2.3
    E = 'cubic-bezier(.34,1.4,.64,1)'
    return (f'<style>'
      f'.{uid}s{{transform-box:fill-box;transform-origin:center;animation:{uid}pop .45s {E} both}}'
      f'.{uid}b{{clip-path:inset(100% 0 0 0);animation:{uid}grow .85s cubic-bezier(.45,0,.2,1) .27s both}}'
      f'.{uid}lr{{transform-origin:66px 72px;animation:{uid}leafR .6s {E} both}}'
      f'.{uid}ll{{transform-origin:66px 96px;animation:{uid}leafL .6s {E} both}}'
      f'.{uid}h{{transform-box:fill-box;transform-origin:center;animation:{uid}pop .4s {E} both}}'
      f'.{uid}al{{transform-origin:62px 54px;animation:{uid}armL .8s {E} both}}'
      f'.{uid}ar{{transform-origin:66px 54px;animation:{uid}armR .8s {E} both}}'
      f'.{uid}bd{{transform-origin:64px 44px;animation:{uid}bud .6s {E} both}}'
      f'@keyframes {uid}pop{{from{{transform:scale(0)}}to{{transform:scale(1)}}}}'
      f'@keyframes {uid}grow{{to{{clip-path:inset(0 0 0 0)}}}}'
      f'@keyframes {uid}leafR{{from{{transform:scale(0) rotate(-30deg)}}to{{transform:none}}}}'
      f'@keyframes {uid}leafL{{from{{transform:scale(0) rotate(30deg)}}to{{transform:none}}}}'
      f'@keyframes {uid}armL{{from{{transform:rotate(70deg) scale(.3);opacity:0}}30%{{opacity:1}}to{{transform:none}}}}'
      f'@keyframes {uid}armR{{from{{transform:rotate(-70deg) scale(.3);opacity:0}}30%{{opacity:1}}to{{transform:none}}}}'
      f'@keyframes {uid}bud{{from{{transform:translateY(8px) scale(0)}}to{{transform:none}}}}'
      f'@media (prefers-reduced-motion:reduce){{.{uid} *{{animation:none!important;clip-path:none!important}}}}'
      f'</style>')
def svg(ink=PLUM, anim=False, uid='hm', bg=None, rx=30):
    inner = parts(ink, anim, uid)
    ground = ''
    if bg:
        ground = ('<defs><linearGradient id="hvg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#9A4565"/>'
                  '<stop offset="1" stop-color="#5E1F38"/></linearGradient></defs>'
                  f'<rect width="128" height="128" rx="{rx}" fill="url(#hvg)"/>')
        inner = f'<g transform="translate(64 66) scale(.84) translate(-64 -66)">{inner}</g>'
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128" role="img" aria-label="HerEvo">'
            + (css(uid) if anim else '') + ground + inner + '</svg>')
open('herevo-mark.svg', 'w').write(svg())
open('herevo-mark-light.svg', 'w').write(svg(ink=LIGHT))
open('herevo-mark-animated.svg', 'w').write(svg(anim=True))
open('herevo-logo.svg', 'w').write(svg(ink=LIGHT, bg=True))
open('herevo-logo-animated.svg', 'w').write(svg(ink=LIGHT, bg=True, anim=True, uid='hma'))
open('herevo-app-icon.svg', 'w').write(svg(ink=LIGHT, bg=True, rx=0))
print('ok')
