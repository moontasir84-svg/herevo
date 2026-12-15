"""HerEvo mark: a five-petal blossom in one fine line, that opens from a dot (Let Her Bloom).
Writes the static mark, the animated mark (plays once in any browser), and the wordmark lock-ups."""
import math
PLUM, ROSE, PAPER, INK = '#7B2D4B', '#E9B8C8', '#F6EFE6', '#1E1A22'

def petal(rot, k):
    # an open, slightly ruffled petal: narrow at the heart, widest two-thirds out, a soft wavy rim
    j = [0.0, 1.5, -1.0, 2.0, -1.5][k]
    d = (f"M0 -7 C-6 -14 -20 -24 -22 -36 "
         f"C-24 -46 -19 -54 -13 {-58+j} "
         f"C-9 {-61+j} -5 -58 -2 -60 "
         f"C2 {-63-j} 7 -61 10 {-58-j} "
         f"C16 -55 23 -48 22 -36 "
         f"C21 -24 6 -14 0 -7")
    veins = [f"M0 -13 C-1 -27 -1 -40 -1 -51", f"M-2 -18 C-7 -26 -11 -34 -13 -44", f"M2 -18 C7 -26 11 -34 13 -43"]
    return d, veins

def stamens():
    out = []
    for i in range(7):
        a = math.radians(i * 51.4 + 36); r = 12 + 3 * (i % 2)
        x, y = r * math.sin(a), -r * math.cos(a)
        out.append((f"M{2*math.sin(a):.1f} {-2*math.cos(a):.1f} L{x:.1f} {y:.1f}", x, y))
    return out

def mark(stroke=PLUM, fill=ROSE, sw=1.5, animated=False, size=None, uid='hvb'):
    P = []
    css = ''
    if animated:
        # timing: dot 0-.35s, stamens .3-.9s, petals .55-1.9s staggered, soft colour 1.5-2.3s, a gentle settle
        css = f"""<style>
.{uid} .dot{{transform-box:fill-box;transform-origin:center;animation:{uid}dot .5s cubic-bezier(.34,1.56,.64,1) both}}
.{uid} .st{{stroke-dasharray:30;stroke-dashoffset:30;animation:{uid}draw .55s cubic-bezier(.16,1,.3,1) both}}
.{uid} .sd{{transform-box:fill-box;transform-origin:center;animation:{uid}dot .4s cubic-bezier(.34,1.56,.64,1) both}}
.{uid} .pe{{stroke-dasharray:240;stroke-dashoffset:240;animation:{uid}draw 1.05s cubic-bezier(.65,0,.35,1) both}}
.{uid} .ve{{stroke-dasharray:70;stroke-dashoffset:70;animation:{uid}draw .7s cubic-bezier(.16,1,.3,1) both}}
.{uid} .fi{{opacity:0;animation:{uid}fade .8s ease-out both}}
.{uid} .all{{transform-origin:64px 64px;animation:{uid}settle 2.6s cubic-bezier(.16,1,.3,1) both}}
@keyframes {uid}dot{{from{{transform:scale(0)}}to{{transform:scale(1)}}}}
@keyframes {uid}draw{{to{{stroke-dashoffset:0}}}}
@keyframes {uid}fade{{to{{opacity:1}}}}
@keyframes {uid}settle{{from{{transform:rotate(-18deg) scale(.86)}}to{{transform:rotate(0) scale(1)}}}}
@media (prefers-reduced-motion:reduce){{.{uid} *{{animation:none!important;stroke-dashoffset:0!important;opacity:1!important}}}}
</style>"""
    order = [0, 2, 4, 1, 3]
    fills, lines, veins = [], [], []
    for k in range(5):
        d, vs = petal(k * 72, k)
        delay = 0.55 + order.index(k) * 0.17
        a = lambda dl: f' style="animation-delay:{dl:.2f}s"' if animated else ''
        fills.append(f'<path class="fi" d="{d}" transform="rotate({k*72})" fill="{fill}" fill-opacity=".22" stroke="none"{a(1.45 + k*0.05)}/>')
        lines.append(f'<path class="pe" d="{d}" transform="rotate({k*72})"{a(delay)}/>')
        for j, v in enumerate(vs):
            veins.append(f'<path class="ve" d="{v}" transform="rotate({k*72})" stroke-width="{sw*0.6:.2f}" opacity=".7"{a(delay + 0.45 + j*0.06)}/>')
    st = []
    for i, (d, x, y) in enumerate(stamens()):
        dl = 0.3 + i * 0.045
        a1 = f' style="animation-delay:{dl:.2f}s"' if animated else ''
        a2 = f' style="animation-delay:{dl+0.3:.2f}s"' if animated else ''
        st.append(f'<path class="st" d="{d}" stroke-width="{sw*0.6:.2f}"{a1}/><circle class="sd" cx="{x:.1f}" cy="{y:.1f}" r="{max(1.3, sw*0.9):.1f}" fill="{stroke}" stroke="none"{a2}/>')
    body = (f'<g class="all" transform="translate(64 64) scale(.92)" fill="none" stroke="{stroke}" stroke-width="{sw}" stroke-linecap="round" stroke-linejoin="round">'
            + ''.join(fills) + ''.join(lines) + ''.join(veins) + ''.join(st)
            + f'<circle class="dot" r="3.4" fill="{stroke}" stroke="none"/></g>')
    # the outer group carries the translate; the settle animation goes on an inner wrapper so they do not fight
    body = body.replace('<g class="all" transform="translate(64 64) scale(.92)"', '<g transform="translate(64 64) scale(.92)"><g class="all-in"', 1) + '</g>'
    body = body.replace('.all{', '.all-in{').replace('transform-origin:64px 64px', 'transform-origin:0 0')
    css = css.replace(f'.{uid} .all{{', f'.{uid} .all-in{{').replace('transform-origin:64px 64px', 'transform-origin:0 0')
    sz = f' width="{size}" height="{size}"' if size else ''
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128"{sz} class="{uid}" role="img" aria-label="HerEvo">{css}{body}</svg>'

open('herevo-mark.svg', 'w').write(mark())
open('herevo-mark-animated.svg', 'w').write(mark(animated=True))
open('herevo-mark-light.svg', 'w').write(mark(stroke='#FFF6F0', fill='#F3C9D6'))
open('herevo-mark-light-animated.svg', 'w').write(mark(stroke='#FFF6F0', fill='#F3C9D6', animated=True))
# app icon: plum ground, light blossom (no green)
inner = mark(stroke='#FFF6F0', fill='#F3C9D6', sw=2.2).split('>', 1)[1].rsplit('</svg>', 1)[0]
icon = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128"><defs><linearGradient id="hvbg" x1="0" y1="0" x2="1" y2="1">'
        '<stop offset="0" stop-color="#9A4565"/><stop offset="1" stop-color="#5E1F38"/></linearGradient></defs>'
        '<rect width="128" height="128" fill="url(#hvbg)"/><g transform="translate(64 64) scale(.78) translate(-64 -64)">' + inner + '</g></svg>')
open('herevo-app-icon.svg', 'w').write(icon)
icon_r = icon.replace('<rect width="128" height="128"', '<rect width="128" height="128" rx="30"')
open('herevo-logo.svg', 'w').write(icon_r)
ia = mark(stroke='#FFF6F0', fill='#F3C9D6', sw=2.2, animated=True, uid='hvba')
style = ia[ia.index('<style>'):ia.index('</style>')+8]; inner_a = ia.split('</style>',1)[1].rsplit('</svg>',1)[0]
anim_icon = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128" class="hvba" role="img" aria-label="HerEvo">' + style +
   '<defs><linearGradient id="hvbg2" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#9A4565"/><stop offset="1" stop-color="#5E1F38"/></linearGradient></defs>'
   '<rect width="128" height="128" rx="30" fill="url(#hvbg2)"/><g transform="translate(64 64) scale(.78) translate(-64 -64)">' + inner_a + '</g></svg>')
open('herevo-logo-animated.svg', 'w').write(anim_icon)
open('herevo-favicon.svg','w').write(mark(sw=3.4, fill=ROSE))
print('ok')
