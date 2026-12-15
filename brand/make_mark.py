"""HerEvo mark v2: a seed becomes a woman, the woman becomes a flower. Tapered brush strokes (filled outlines)."""
import math
def bez(p0,p1,p2,p3,t):
    u=1-t; return (u**3*p0[0]+3*u*u*t*p1[0]+3*u*t*t*p2[0]+t**3*p3[0], u**3*p0[1]+3*u*u*t*p1[1]+3*u*t*t*p2[1]+t**3*p3[1])
def stroke(segs, w0, w1, wmid=None, n=60):
    """segs: list of cubic segments [(p0,p1,p2,p3),...] joined; width tapers w0 -> (wmid) -> w1. Returns a filled path."""
    pts=[]
    for k,s in enumerate(segs):
        for i in range(n+(1 if k==len(segs)-1 else 0)):
            pts.append(bez(*s,i/n))
    N=len(pts); L=[];R=[]
    for i,(x,y) in enumerate(pts):
        a=pts[max(i-1,0)]; b=pts[min(i+1,N-1)]; dx,dy=b[0]-a[0],b[1]-a[1]; d=math.hypot(dx,dy) or 1
        nx,ny=-dy/d,dx/d; t=i/(N-1)
        if wmid is None: w=w0+(w1-w0)*t
        else: w=(w0+(wmid-w0)*math.sin(t*math.pi/2) if t<.5 else wmid+(w1-wmid)*(1-math.cos((t-.5)*math.pi)))
        w*= (0.35+0.65*math.sin(math.pi*min(1,max(0,t))) ** .35)  # soft taper at both ends
        L.append((x+nx*w/2,y+ny*w/2)); R.append((x-nx*w/2,y-ny*w/2))
    poly=L+R[::-1]
    return "M"+" L".join(f"{x:.2f} {y:.2f}" for x,y in poly)+"Z", pts
C=lambda *p: tuple(p)
# figure, in a 128 box. Seed at the bottom, she rises, arms open overhead as petals.
body = [ C((66,116),(58,104),(74,92),(66,80)), C((66,80),(60,70),(58,62),(63,52)) ]          # stem = her body, an S
hem  = [ C((66,98),(56,104),(48,112),(40,114)) ]                                             # saree hem sweeping left (a leaf)
anch = [ C((67,86),(78,90),(88,98),(94,108)) ]                                               # anchal falling right (a leaf)
armL = [ C((62,56),(48,52),(36,40),(38,26)), C((38,26),(40,16),(52,16),(58,28)) ]            # left arm rises and curls: a petal
armR = [ C((66,56),(80,52),(92,40),(90,26)), C((90,26),(88,16),(76,16),(70,28)) ]            # right arm: a petal
inner= [ C((60,44),(56,34),(58,22),(64,14)), C((64,14),(70,22),(72,34),(68,44)) ]            # the bud above her head: centre petal
# saree = two leaves: a long drape sweeping right from her waist, a short fold to the left
leafR = "M66 70 C80 76 92 92 94 112 C84 104 72 96 66 88 Z"
leafL = "M65 92 C56 94 48 100 44 108 C52 108 60 104 66 99 Z"
shapes = {'body':stroke(body,2.0,4.4,5.6), 'hem':(leafL,None), 'anch':(leafR,None),
          'armL':stroke(armL,3.8,1.2,4.4), 'armR':stroke(armR,3.8,1.2,4.4), 'inner':stroke(inner,1.4,1.4,3.2)}
def svg(ink='#7B2D4B', bg=None, size=None, seed=True):
    sz=f' width="{size}" height="{size}"' if size else ''
    g=''.join(f'<path d="{shapes[k][0]}"/>' for k in ('hem','anch','body','armL','armR','inner'))
    head='<circle cx="64" cy="49" r="4.6"/>'
    sd='<circle cx="66" cy="118" r="2.8"/>' if seed else ''
    b=f'<rect width="128" height="128" rx="30" fill="{bg}"/>' if bg else ''
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128"{sz}>{b}<g fill="{ink}">{g}{head}{sd}</g></svg>'
open('v2.svg','w').write(svg())
open('v2_icon.svg','w').write(svg(ink='#FFF6F0',bg='#7B2D4B'))
