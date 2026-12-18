#!/usr/bin/env python3
"""CVE explainer video toolkit: data-driven scenes drawn with cairo, narration timing, render, assemble.

Subcommands (all take a spec.json):
  preview   spec.json outdir            -> PNG contact sheets of every beat (uses timing.json if present)
  render    spec.json timing.json N     -> out/sceneN.mp4  (N = scene index)
  vs-js     spec.json --voice ID --out vs.js [--file name.wav]   -> JS for the built-in browser to run VoiceStudio
  kokoro    spec.json --model X.onnx --voices V.bin [--voice bf_emma] -> audio/master.wav + timing.json (CPU TTS)
  piper     spec.json --model X.onnx    -> audio/master.wav + timing.json (offline fallback voice)
  timing    '[[257,270],...]' timing.json   -> write timing.json from frame counts
  assemble  audio.wav out.mp4 [--dir out]   -> concat scenes + mux narration
  check     spec.json [...]             -> fail if scene content enters the caption band or text cannot fit its box
"""
import sys, os, json, math, subprocess, argparse
W, H, FPS = 1280, 720, 30
BG="#0B1020"; PANEL="#151C38"; LINE="#2A3566"; TX="#E8ECF8"; MUT="#8B95B8"
RED="#FF4D5E"; AMB="#FFB547"; GRN="#35D39A"; BLU="#5B8CFF"
COLS={"red":RED,"amber":AMB,"green":GRN,"blue":BLU}
def C(n): return COLS.get(n,n)

# ---------------------------------------------------------------- drawing helpers
def _cairo():
    import cairocffi as cairo
    return cairo
def hx(h): return tuple(int(h[i:i+2],16)/255 for i in (1,3,5))
def sc(c,h,a=1): r,g,b=hx(h); c.set_source_rgba(r,g,b,a)
def clamp(x): return 0.0 if x<0 else 1.0 if x>1 else x
def sm(x): x=clamp(x); return x*x*(3-2*x)
def lerp(a,b,t): return a+(b-a)*t
def fnt(c,size,bold=False,mono=False):
    cairo=_cairo()
    c.select_font_face("DejaVu Sans Mono" if mono else "Inter",cairo.FONT_SLANT_NORMAL,cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL); c.set_font_size(size)
def tw(c,s,size,bold=False,mono=False): fnt(c,size,bold,mono); return c.text_extents(s)[4]
def txt(c,s,x,y,size,color=TX,bold=False,al='l',mono=False,a=1):
    fnt(c,size,bold,mono); w=c.text_extents(s)[4]
    if al=='c': x-=w/2
    elif al=='r': x-=w
    sc(c,color,a); c.new_path(); c.move_to(x,y); c.show_text(s); c.new_path(); return w   # new_path: stops stray lines
def rr(c,x,y,w,h,r):
    c.new_sub_path(); c.arc(x+w-r,y+r,r,-math.pi/2,0); c.arc(x+w-r,y+h-r,r,0,math.pi/2)
    c.arc(x+r,y+h-r,r,math.pi/2,math.pi); c.arc(x+r,y+r,r,math.pi,1.5*math.pi); c.close_path()
def box(c,x,y,w,h,fill=PANEL,stroke=LINE,r=14,a=1,lw=2,fa=1):
    rr(c,x,y,w,h,r); sc(c,fill,fa*a)
    if stroke: c.fill_preserve(); sc(c,stroke,a); c.set_line_width(lw); c.stroke()
    else: c.fill()
class grp:
    def __init__(s,c,a): s.c=c; s.a=a
    def __enter__(s): s.c.push_group()
    def __exit__(s,*e): s.c.pop_group_to_source(); s.c.paint_with_alpha(clamp(s.a))
def wrap(c,s,maxw,size,mono=False,bold=False):
    """Greedy word wrap. A single word wider than maxw (a long path or URL) is broken by characters."""
    lines=[]; cur=""
    for w in s.split():
        t=(cur+" "+w).strip()
        if tw(c,t,size,bold,mono)<=maxw or not cur: cur=t
        else: lines.append(cur); cur=w
        while tw(c,cur,size,bold,mono)>maxw and len(cur)>1:   # break an over-long word
            k=len(cur)
            while k>1 and tw(c,cur[:k],size,bold,mono)>maxw: k-=1
            lines.append(cur[:k]); cur=cur[k:]
    if cur: lines.append(cur)
    return lines

# ---------------------------------------------------------------- fitting: every string is drawn inside a known box
# Layout contract: scene content stays inside y < SAFE_Y; the caption band (CAP_Y..CAP_Y+CAP_H) belongs to subtitles only.
SAFE_Y=584; CAP_Y=600; CAP_H=92
WARN=[]   # strings that still overflow at the minimum size; `check` prints them
def fit(c,s,size,maxw,bold=False,mono=False,minsize=None):
    """Largest size <= size at which s fits in maxw on one line (down to minsize)."""
    lo=minsize or max(11,size*.6)
    while size>lo and tw(c,s,size,bold,mono)>maxw: size-=.5
    if tw(c,s,size,bold,mono)>maxw+.5: WARN.append(f"too wide at {size:.0f}px (box {maxw:.0f}): {s!r}")
    return size
def ftxt(c,s,x,y,size,maxw,color=TX,bold=False,al='l',mono=False,a=1,minsize=None):
    """txt() that shrinks to fit maxw."""
    return txt(c,s,x,y,fit(c,s,size,maxw,bold,mono,minsize),color,bold,al,mono,a)
LH=1.35
def fit_block(c,items,maxw,maxh,size,gap=0,bold=False,mono=False,minsize=None):
    """Wrap every item to maxw and shrink (text and gaps together) until the stack fits maxh.
    Height runs from the top of the first line to the bottom of the last one.
    Returns (size, lines per item, first-baseline offset of each item from the block top)."""
    lo=minsize or max(11,size*.62); s0=size
    while True:
        g=gap*size/s0; L=[wrap(c,t,maxw,size,mono,bold) for t in items]; offs=[]; y=.8*size
        for ls in L: offs.append(y); y+=size*LH*len(ls)+g
        h=y-g-size*LH+size*1.05 if L else 0
        if h<=maxh or size<=lo:
            if h>maxh+.5: WARN.append(f"block too tall at {size:.0f}px ({h:.0f}>{maxh:.0f}): {items[0][:40]!r}...")
            return size,L,offs
        size-=.5
def text_block(c,s,x,y_top,maxw,maxh,size,color=TX,bold=False,al='l',mono=False,a=1,minsize=None):
    """Wrapped paragraph inside (x, y_top, maxw, maxh). Returns the y of its bottom edge."""
    if not s: return y_top
    size,L,offs=fit_block(c,[s],maxw,maxh,size,bold=bold,mono=mono,minsize=minsize); y=y_top+offs[0]
    for l in L[0]: txt(c,l,x,y,size,color,bold,al,mono,a); y+=size*LH
    return y-size*LH+size*.3
def glow(c,x,y,r,color,a=0.5):
    cairo=_cairo(); p=cairo.RadialGradient(x,y,0,x,y,r); r_,g,b=hx(color); p.add_color_stop_rgba(0,r_,g,b,a); p.add_color_stop_rgba(1,r_,g,b,0)
    c.set_source(p); c.new_path(); c.arc(x,y,r,0,2*math.pi); c.fill()
def line(c,x1,y1,x2,y2,color=LINE,lw=3,a=1,dash=None):
    sc(c,color,a); c.set_line_width(lw); c.new_path()
    if dash: c.set_dash(dash)
    c.move_to(x1,y1); c.line_to(x2,y2); c.stroke(); c.set_dash([])
def check(c,x,y,s,color=GRN,lw=5,p=1):
    cairo=_cairo(); pts=[(x-s*.5,y),(x-s*.15,y+s*.4),(x+s*.55,y-s*.4)]
    sc(c,color); c.set_line_width(lw); c.set_line_cap(cairo.LINE_CAP_ROUND); c.set_line_join(cairo.LINE_JOIN_ROUND)
    seg=[(pts[0],pts[1]),(pts[1],pts[2])]; L=[math.dist(*s_) for s_ in seg]; tot=sum(L)*clamp(p)
    c.new_path(); c.move_to(*pts[0])
    for (a_,b_),l in zip(seg,L):
        if tot<=0: break
        f=min(1,tot/l); c.line_to(lerp(a_[0],b_[0],f),lerp(a_[1],b_[1],f)); tot-=l
    c.stroke()
def cross(c,x,y,s,color=RED,lw=5,p=1):
    cairo=_cairo(); sc(c,color); c.set_line_width(lw); c.set_line_cap(cairo.LINE_CAP_ROUND); c.new_path()
    c.move_to(x-s/2,y-s/2); c.line_to(x-s/2+s*clamp(p*2),y-s/2+s*clamp(p*2)); c.stroke()
    if p>.5: c.new_path(); c.move_to(x+s/2,y-s/2); c.line_to(x+s/2-s*clamp((p-.5)*2),y-s/2+s*clamp((p-.5)*2)); c.stroke()
def server(c,x,y,w,h,color=BLU,t=0,label=None,a=1):
    with grp(c,a):
        glow(c,x+w/2,y+h/2,max(w,h)*.9,color,.18); n=3; gap=8; bh=(h-gap*(n-1))/n
        for i in range(n):
            box(c,x,y+i*(bh+gap),w,bh,fill="#10183A",stroke=color,r=10)
            for k in range(3):
                on=(math.sin(t*5+i*1.7+k*2.3)>-.2); sc(c,color if on else LINE); c.new_path(); c.arc(x+w-22-k*16,y+i*(bh+gap)+bh/2,4,0,2*math.pi); c.fill()
            line(c,x+16,y+i*(bh+gap)+bh/2,x+w*.45,y+i*(bh+gap)+bh/2,LINE,2)
        if label: ftxt(c,label,x+w/2,y+h+30,20,260,MUT,al='c')
def laptop(c,x,y,w=120,color=RED,label=None,a=1):
    with grp(c,a):
        box(c,x,y,w,w*.62,fill="#10183A",stroke=color,r=8)
        sc(c,color); c.set_line_width(3); c.new_path(); c.move_to(x+14,y+22); c.line_to(x+34,y+36); c.line_to(x+14,y+50); c.stroke()
        line(c,x+44,y+52,x+70,y+52,color,3); rr(c,x-12,y+w*.62+4,w+24,10,5); sc(c,color); c.fill()
        if label: ftxt(c,label,x+w/2,y+w*.62+42,20,240,MUT,al='c')
def cloud(c,x,y,s=1,color=BLU,label=None,a=1):
    parts=[(0,0,34),(38,-14,42),(84,0,34),(42,10,40)]
    with grp(c,a):
        c.new_path(); sc(c,color)
        for dx,dy,r in parts: c.new_sub_path(); c.arc(x+dx*s,y+dy*s,r*s+1.5,0,2*math.pi)
        c.fill(); sc(c,"#10183A")
        for dx,dy,r in parts: c.new_sub_path(); c.arc(x+dx*s,y+dy*s,r*s-1.5,0,2*math.pi)
        c.fill()
        if label: ftxt(c,label,x+42*s,y+8,22,150*s,TX,True,'c')
def packet(c,x,y,color=RED,r=11,a=1):
    with grp(c,a): glow(c,x,y,r*3.2,color,.6); rr(c,x-r,y-r*.75,r*2,r*1.5,4); sc(c,color); c.fill()
def gauge(c,cx,cy,r,frac,color,lw=22):
    cairo=_cairo(); a0=.75*math.pi; a1=2.25*math.pi
    c.set_line_cap(cairo.LINE_CAP_ROUND); c.set_line_width(lw); sc(c,LINE); c.new_path(); c.arc(cx,cy,r,a0,a1); c.stroke()
    if frac>0: sc(c,color); c.new_path(); c.arc(cx,cy,r,a0,a0+(a1-a0)*frac); c.stroke()
def chip(c,x,y,s,color,size=20,a=1,maxw=9999):
    size=fit(c,s,size,maxw-32,True); w=tw(c,s,size,True)+32
    with grp(c,a): box(c,x,y,w,38,fill=color,stroke=color,r=19,fa=.16); txt(c,s,x+16,y+26,size,color,True)
    return w
def bullets(c,items,x,y_top,y_bot,maxw,size,col,gap=12,tb=99,t0=.5,dt=.45,mono=False,bold=False,indent=24,
            alpha=None,marker=None,color=TX,minsize=None):
    """Bullet list inside the box x..x+maxw, y_top..y_bot. Each item wraps with a hanging indent (continuation
    lines start under the item's own text, never under the bullet) and the next item starts below the last
    wrapped line, so a long point can never run into the next one. Shrinks to fit the box height.
    alpha(i) overrides the default staggered reveal; marker(c,x,y_mid,i) overrides the dot.
    Returns the y of the bottom of the last item."""
    size,L,offs=fit_block(c,items,maxw-indent,y_bot-y_top,size,gap,bold,mono,minsize); end=y_top
    for i,ls in enumerate(L):
        a=alpha(i) if alpha else sm((tb-t0-i*dt)/.4); yy=y_top+offs[i]
        if a>0:
            with grp(c,a):
                if marker: marker(c,x,yy-size*.35,i)
                else: sc(c,col); c.new_path(); c.arc(x+5,yy-size*.32,max(3,5*size/20),0,2*math.pi); c.fill()
                for l in ls: txt(c,l,x+indent,yy,size,color,bold,mono=mono); yy+=size*LH
        end=y_top+offs[i]+size*LH*(len(ls)-1)+size*.3
    return end

# ---------------------------------------------------------------- scene templates (each takes its data dict d)
def sc_title(c,d,bi,tb,bd,ts):
    a_diag=1 if bi==0 else 1-.75*sm(tb/.5); ta=sm(ts/.8)
    ns=fit(c,d["name_pre"]+d["name_hl"],92,1180,True)
    w1=tw(c,d["name_pre"],ns,True); w2=tw(c,d["name_hl"],ns,True); x0=640-(w1+w2)/2
    txt(c,d["name_pre"],x0,175,ns,TX,True,a=ta); txt(c,d["name_hl"],x0+w1,175,ns,RED,True,a=ta)
    ftxt(c,d["subtitle"],640,228,27,1180,MUT,al='c',a=sm((ts-.4)/.8))
    with grp(c,a_diag*sm((ts-.6)/.8)):
        laptop(c,200,360,130,label=d.get("left","Attacker")); server(c,900,330,130,160,BLU,t=ts,label=d.get("right","Server"))
        line(c,350,415,880,415,LINE,3,dash=[10,8])
        for k in range(3):
            p=((ts*.45+k/3)%1); packet(c,lerp(350,880,p),415,RED,a=sm(p*8)*(1-sm((p-.93)*14)))
        if ts>1.2:
            pulse=(ts*1.2)%1; sc(c,RED,(1-pulse)*.6); c.set_line_width(3); c.new_path(); c.arc(965,410,60+pulse*70,0,2*math.pi); c.stroke()
    if bi>=1:
        with grp(c,sm(tb/.5)):
            cx,cy=640,378; glow(c,cx,cy,190,RED,.15)   # gauge block ends by y~563, above the caption band
            if d.get("score") is None:   # no CVSS score in the post: show a headline figure instead of the gauge
                ftxt(c,d.get("stat",""),cx,cy+22,96,1100,RED,True,'c'); ftxt(c,d.get("stat_label",""),cx,cy+66,22,1100,MUT,al='c')
            else:
                gauge(c,cx,cy,120,sm((tb-.3)/1.6)*d["score"]/10,RED)
                txt(c,f"{d['score']*sm((tb-.3)/1.6):.1f}",cx,cy+22,76,RED,True,'c'); ftxt(c,d.get("score_label","CVSS"),cx,cy+60,20,200,MUT,al='c')
            ftxt(c,d["cve"],cx,cy+150,30,1100,TX,True,'c',mono=True)
            if d.get("cwe"): ftxt(c,d["cwe"],cx,cy+180,20,1180,MUT,al='c')

def sc_vector(c,d,bi,tb,bd,ts):
    if bi<2:
        sx,sy,sw,sh=470,170,740,360
        cloud(c,60,330,1.0,BLU,d.get("source","Internet"))
        box(c,sx,sy,sw,sh,fill="#0E1530",stroke=BLU,r=20); ftxt(c,d["container"],sx+24,sy+38,22,sw-48,MUT)
        px,py=sx+40,sy+120; box(c,px,py,300,120,fill=PANEL,stroke=LINE)
        ps=min(fit(c,l,22,270,True) for l in d["pipeline"][:2])
        txt(c,d["pipeline"][0],px+150,py+50,ps,TX,True,'c'); txt(c,d["pipeline"][1],px+150,py+82,ps,TX,True,'c')
        if bi==0:
            packet(c,lerp(200,px+40,sm(tb/2.0)),390,RED)
            text_block(c,d.get("request_label","1 crafted request"),200,262,sx-200-14,92,20,RED,True,a=1-sm((tb-1.8)*3))
        else: packet(c,px+40,390,RED)
        line(c,200,390,px,390,LINE,3,dash=[8,8])
        br=1 if bi>=1 else sm((tb-2.0)/.8)
        if br>0:
            line(c,px+300,py+60,px+300+120*br,py+60,RED,5,br)
            if br>.9: sc(c,RED); c.new_path(); c.move_to(px+420,py+60); c.line_to(px+404,py+50); c.line_to(px+404,py+70); c.close_path(); c.fill()
            glow(c,px+300,py+60,50*br,RED,.6*br); ax,ay=px+430,py-5
            box(c,ax,ay,200,130,fill="#2A1020",stroke=RED,r=14,a=br)
            rs=min(fit(c,l,24,180,True) for l in d["result"][:2])
            with grp(c,br): txt(c,d["result"][0],ax+100,ay+54,rs,RED,True,'c'); txt(c,d["result"][1],ax+100,ay+88,rs,RED,True,'c')
        if bi==1:
            ch=d.get("chips",[]); avail=sw-80-14*max(0,len(ch)-1); cs=18
            while cs>11 and sum(tw(c,l,cs,True)+32 for l in ch)>avail: cs-=.5
            x=sx+40
            for i,l in enumerate(ch): x+=chip(c,x,sy+sh-70,l,AMB,cs,sm((tb-.4-i*.6)/.4))+14
            if d.get("perm_note"):
                with grp(c,sm((tb-3.0)/.5)): ftxt(c,d["perm_note"],sx+sw-24,py-22,18,sw-48,MUT,al='r')
    else:
        with grp(c,sm((tb-.3)/.5)):
            A,S=d["affected"],d["safe"]
            box(c,110,150,500,380,fill="#2A1020",stroke=RED,r=18); box(c,670,150,500,380,fill="#0E2A2A",stroke=GRN,r=18)
            ftxt(c,A.get("title","AFFECTED"),150,205,24,440,RED,True); ftxt(c,S.get("title","NOT AFFECTED"),710,205,24,440,GRN,True)
            sub=A.get("sub",""); sub_h=0
            if sub:
                ss,SL,_=fit_block(c,[sub],420,80,20); sub_h=len(SL[0])*ss*LH+14
            n=len(A["items"])
            yb=bullets(c,A["items"],150,250,510-sub_h,440,26,RED,gap=26,bold=True,indent=46,minsize=16,
                       alpha=lambda i:sm((tb-.7-i*.35)/.4),marker=lambda c_,x,y,i:cross(c_,x+10,y,18,RED,4,1))
            if sub:
                with grp(c,sm((tb-.7-n*.35)/.4)): text_block(c,sub,150,yb+14,420,80,20,MUT)
            bullets(c,S["items"],712,250,510,440,26,GRN,gap=26,bold=True,indent=44,minsize=16,
                    alpha=lambda i:sm((tb-1.0-i*.4)/.4),marker=lambda c_,x,y,i:check(c_,x+10,y,18,GRN,5,sm((tb-1.0-i*.4)/.5)))

def sc_speed(c,d,bi,tb,bd,ts):
    P=d["panels"][bi]; k=P["kind"]; last=bi==len(d["panels"])-1
    fo=1 if last else 1-sm((tb-(bd-.5))/.4)
    with grp(c,sm(tb/.5)*fo):
        if k=="clusters":
            cx,cy=290,360; sc(c,LINE); c.set_line_width(16); c.new_path(); c.arc(cx,cy,120,0,2*math.pi); c.stroke()
            cairo=_cairo(); sc(c,AMB); c.set_line_cap(cairo.LINE_CAP_ROUND); c.new_path(); c.arc(cx,cy,120,-math.pi/2,-math.pi/2+2*math.pi*sm(tb/5.0)*.999+.001); c.stroke()
            ftxt(c,P["big"],cx,cy+18,64,210,TX,True,'c'); ftxt(c,P["big_sub"],cx,cy+56,20,210,MUT,al='c'); ftxt(c,P["tag"],cx,cy+170,22,400,AMB,True,'c')
            tot=P.get("dots",36); rows=(tot-1)//9+1; gx,gy=600,230
            sp=min(62,(SAFE_Y-12-32-28-gy)/rows); r=15*sp/62     # shrink the grid so the labels stay above the caption band
            n=int(clamp((tb-.6)/5.0)*tot)
            for i in range(tot):
                r_,c_=divmod(i,9); x=gx+c_*sp; y=gy+r_*sp; on=i<n
                if on: glow(c,x+20,y+20,2*r*(1+max(0,1-(tb-(.6+i/tot*5.0))*2)),RED,.5)
                sc(c,RED if on else LINE,1 if on else .15); c.new_path(); c.arc(x+20,y+20,r,0,2*math.pi); c.fill()
            yy=gy+rows*sp+28; ftxt(c,P["label"],gx-6,yy,24,W-60-gx,TX,True); ftxt(c,P.get("label_sub",""),gx-6,yy+32,20,W-60-gx,MUT)
        elif k=="timer":
            y=355; laptop(c,90,y-40,120,label=P["from"]); line(c,230,y,760,y,LINE,3,dash=[10,8])
            p=sm(clamp(tb/4.0)); packet(c,lerp(230,760,p),y,RED); T=P.get("targets",["Cloud"])
            cols=[AMB,BLU,GRN]; ys=[y-70,y+90] if len(T)==2 else [y+20]
            for i,t in enumerate(T[:2]):
                cloud(c,860,ys[i],.9,cols[i],t,a=sm((p-.9)*10))
                if p>.95: line(c,775,y,830,ys[i]-(25 if len(T)==2 else 0),cols[i],3)
            m=P["minutes"]*p; txt(c,f"{int(m):02d}:{int((m%1)*60):02d}",560,170,84,RED,True,'c',mono=True); ftxt(c,P["caption"],560,215,22,900,MUT,al='c')
        elif k=="donut":
            cairo=_cairo(); cx,cy=420,370; sc(c,LINE); c.set_line_width(36); c.new_path(); c.arc(cx,cy,130,0,2*math.pi); c.stroke()
            p=sm((tb-.3)/2.0)*P["pct"]/100; sc(c,AMB); c.new_path(); c.arc(cx,cy,130,-math.pi/2,-math.pi/2+2*math.pi*p); c.stroke()
            txt(c,f"{int(round(p*100))}%",cx,cy+24,80,TX,True,'c')
            L=P["lines"]; ls=min(fit(c,l,34,W-60-760,True) for l in L)
            for i,l in enumerate(L): txt(c,l,760,330+i*ls*1.4,ls,AMB if i==len(L)-1 else TX,True)
            if P.get("note"): text_block(c,P["note"],760,330+len(L)*ls*1.4-6,W-60-760,SAFE_Y-12-(330+len(L)*ls*1.4-6),20,MUT)

def sc_timeline(c,d,bi,tb,bd,ts):
    S=d["steps"]; n=len(S); x0,x1,y=140,1140,170; line(c,x0,y,x1,y,LINE,4)
    xs=[lerp(x0,x1,i/(n-1)) for i in range(n)]; line(c,x0,y,lerp(x0,x1,min(bi+sm(tb/.8),n-1)/(n-1)),y,RED,4)
    spc=(x1-x0)/(n-1)
    for i,s in enumerate(S):
        col=C(s.get("color","red")); on=i<=bi; act=i==bi; mw=min(spc-12,2*min(xs[i]-40,W-40-xs[i]))
        if act: glow(c,xs[i],y,46,col,.5*sm(tb/.5))
        sc(c,col if on else LINE); c.new_path(); c.arc(xs[i],y,13 if act else 9,0,2*math.pi); c.fill()
        ftxt(c,s["time"],xs[i],y-32,22,mw,TX if on else MUT,True,'c'); ftxt(c,s["name"],xs[i],y+44,18,mw,col if act else MUT,act,'c')
    s=S[bi]; col=C(s.get("color","red")); f=sm(tb/.5)
    with grp(c,f):
        cy=lerp(300,285,f); box(c,170,cy,940,250,fill=PANEL,stroke=col,r=20)
        tws=tw(c,s["time"],fit(c,s["time"],28,300,True,True),True,True)
        ftxt(c,s["time"],1070,cy+54,28,300,MUT,True,'r',mono=True); ftxt(c,s["name"].upper(),210,cy+54,28,860-tws-30,col,True)
        bullets(c,s["lines"],209,cy+86,cy+232,1110-30-209,26,col,gap=14,mono=True,indent=29,minsize=15,
                alpha=lambda i:sm((tb-.4-i*.5)/.4))

def sc_cards(c,d,bi,tb,bd,ts):
    K=d["cards"]; n=len(K); gap=25; w=(1140-(n-1)*gap)/n
    for i,k in enumerate(K):
        x=70+i*(w+gap)
        if bi<i: box(c,x,150,w,390,fill=PANEL,stroke=LINE,r=18,a=.25); continue
        f=sm(tb/.5) if bi==i else 1; col=C(k.get("color","green")); dy=lerp(20,0,f)
        with grp(c,f):
            box(c,x,150+dy,w,390,fill=PANEL,stroke=col,r=18); ftxt(c,k["title"],x+26,202+dy,22,w-52,col,True)
            if k.get("tag"): chip(c,x+26,216+dy,k["tag"],col,15,maxw=w-52)
        bullets(c,k["items"],x+24,(285 if k.get("tag") else 255)+dy,520+dy,w-50,19,col,10,tb=(tb if bi==i else 99),t0=.6,dt=.5,minsize=13)

def sc_hunt(c,d,bi,tb,bd,ts):
    H_=d["hunt"]; groups=max(h.get("beat",0) for h in H_)+1; P=d["panel"]
    box(c,60,150,640,380,fill=PANEL,stroke=RED,r=18); ftxt(c,d.get("hunt_title","HUNT FOR"),90,200,22,580,RED,True)
    rank={}; cnt={}
    for i,h in enumerate(H_): b=h.get("beat",0); rank[i]=cnt.get(b,0); cnt[b]=rank[i]+1
    def ha(i):
        b=H_[i].get("beat",0)
        return 0 if bi<b else sm(((tb-.4-rank[i]*.55) if bi==b else 99)/.4)
    # every item is laid out up front, so earlier items never move when later ones appear
    bullets(c,[h["text"] for h in H_],95,228,512,700-24-95,18,RED,gap=22,mono=True,indent=27,minsize=12,alpha=ha)
    if bi>=groups:
        fin=bi>=groups+1; f=sm(tb/.5) if bi==groups else 1; col=AMB if fin else RED; dy=lerp(20,0,f)
        px,pw=756,1220-26-756
        fs,FL,_=fit_block(c,[P["final"][0]],pw,84,20,bold=True); fh=len(FL[0])*fs*LH+6+26
        ftop=512-fh+dy
        with grp(c,f):
            box(c,730,150+dy,490,380,fill="#2A2110" if fin else "#2A1020",stroke=col,r=18)
            ftxt(c,P["title"],px,200+dy,22,pw,col,True)
            yb=text_block(c,P["sub"],px,224+dy,pw,58,20,TX)
            ftxt(c,P.get("rotate_label","ROTATE"),px,yb+34,18,pw,MUT,True)
        bullets(c,P["rotate"],px,yb+52,ftop-12,pw,22,col,12,tb=(tb if bi==groups else 99),t0=.7,dt=.6,minsize=14)
        if fin:
            with grp(c,sm(tb/.6)):
                y=text_block(c,P["final"][0],px,ftop,pw,84,20,AMB,True)
                ftxt(c,P["final"][1],px,y+26,22,pw,AMB,True)

TEMPLATES={"title":sc_title,"vector":sc_vector,"speed":sc_speed,"timeline":sc_timeline,"cards":sc_cards,"hunt":sc_hunt}

def caption(c,s):
    """Subtitle in its own fixed band (CAP_Y..CAP_Y+CAP_H). Scene content never enters this band,
    so captions cover nothing. Long captions shrink to stay on two lines (three as a last resort)."""
    size=23
    while size>18 and len(wrap(c,s,1100,size))>2: size-=.5
    lines=wrap(c,s,1100,size)
    if len(lines)>2:
        while size>15 and len(wrap(c,s,1100,size))>3: size-=.5
        lines=wrap(c,s,1100,size); WARN.append(f"caption needs {len(lines)} lines at {size:.0f}px, shorten it: {s[:50]!r}")
    lh=min(size*1.45,(CAP_H-18)/max(1,len(lines)))
    rr(c,60,CAP_Y,1160,CAP_H,16); sc(c,"#05081A",.78); c.fill()
    y=CAP_Y+CAP_H/2-(lh*(len(lines)-1)+size*.72)/2+size*.72
    for l in lines: txt(c,l,640,y,size,TX,al='c'); y+=lh

def frame(c,spec,si,bi,tb,bd,ts,sd,content=True,cap=True):
    S=spec["scenes"][si]; n=len(spec["scenes"])
    sc(c,BG); c.paint(); glow(c,1100,60,500,BLU,.10); glow(c,100,700,500,RED,.06)
    sc(c,"#FFFFFF",.035); c.set_line_width(1); c.new_path()
    for gx in range(0,W,40): c.move_to(gx,0); c.line_to(gx,H)
    for gy in range(0,H,40): c.move_to(0,gy); c.line_to(W,gy)
    c.stroke()
    if content:
        lab=f"{si+1:02d} / {n:02d}   {S['label']}"; lw=tw(c,lab,18,True)
        w=ftxt(c,spec["name"].upper(),48,56,20,W-96-lw-260,RED,True); ftxt(c,"·  "+spec["cve"],48+w+10,56,18,W-96-lw-w-40,MUT)
        txt(c,lab,W-48,56,18,TX,True,'r')
        TEMPLATES[S["type"]](c,S["data"],bi,tb,bd,ts)
    if cap: caption(c,S["beats"][bi]["caption"])
    f=1-sm(ts/.35)
    if f>0: sc(c,"#000000",f); c.paint()
    g=sm((ts-(sd-.35))/.35)
    if g>0: sc(c,"#000000",g); c.paint()

# ---------------------------------------------------------------- spec / timing
def load(p): return json.load(open(p))
def check_spec(spec):
    need={"title":lambda d,nb:nb>=2,"vector":lambda d,nb:nb in (2,3),"speed":lambda d,nb:nb==len(d["panels"]),
          "timeline":lambda d,nb:nb==len(d["steps"]),"cards":lambda d,nb:nb==len(d["cards"]),
          "hunt":lambda d,nb:nb==max(h.get("beat",0) for h in d["hunt"])+3}
    for i,s in enumerate(spec["scenes"]):
        nb=len(s["beats"])
        if s["type"] not in TEMPLATES: raise SystemExit(f"scene {i}: unknown type {s['type']}")
        if not need[s["type"]](s["data"],nb): raise SystemExit(f"scene {i} ({s['type']}): wrong number of beats ({nb}) for its data")
        for b in s["beats"]:
            if not b.get("caption") or not b.get("spoken"): raise SystemExit(f"scene {i}: every beat needs caption and spoken")
def synth_timing(spec,sec=8.0): return [[sec]*len(s["beats"]) for s in spec["scenes"]]
def beat_at(timing,si,t):
    ends=[]; acc=0
    for d in timing[si]: acc+=d; ends.append(acc)
    for i,e in enumerate(ends):
        if t<e-1e-9 or i==len(ends)-1: return i, t-(e-timing[si][i])

# ---------------------------------------------------------------- commands
def cmd_preview(a):
    import cairocffi as cairo; from PIL import Image
    spec=load(a.spec); check_spec(spec); os.makedirs(a.outdir,exist_ok=True)
    timing=load(a.timing) if a.timing and os.path.exists(a.timing) else synth_timing(spec)
    shots=[]
    for si,s in enumerate(spec["scenes"]):
        for bi in range(len(s["beats"])):
            bd=timing[si][bi]; tb=min(bd-.6,4.5); ts=sum(timing[si][:bi])+tb; sd=sum(timing[si])
            surf=cairo.ImageSurface(cairo.FORMAT_RGB24,W,H); c=cairo.Context(surf); frame(c,spec,si,bi,tb,bd,ts,sd)
            p=os.path.join(a.outdir,f"p_{si}_{bi}.png"); surf.write_to_png(p); shots.append(p)
    for k in range(0,len(shots),4):
        sheet=Image.new("RGB",(1920,1080))
        for i,p in enumerate(shots[k:k+4]): sheet.paste(Image.open(p).resize((960,540)),((i%2)*960,(i//2)*540))
        sheet.save(os.path.join(a.outdir,f"sheet{k//4}.png"))
    print(f"{len(shots)} beat frames, {(len(shots)+3)//4} sheets in {a.outdir}")

def cmd_render(a):
    import cairocffi as cairo
    spec=load(a.spec); check_spec(spec); timing=load(a.timing); si=a.scene; os.makedirs(a.dir,exist_ok=True)
    sd=sum(timing[si]); n=round(sd*FPS); tmp=os.path.join(a.dir,f"scene{si}.tmp.mp4")
    p=subprocess.Popen(["ffmpeg","-y","-loglevel","error","-f","rawvideo","-pix_fmt","bgra","-s",f"{W}x{H}","-r",str(FPS),"-i","-","-c:v","libx264","-preset","veryfast","-crf","18","-pix_fmt","yuv420p","-r",str(FPS),tmp],stdin=subprocess.PIPE)
    surf=cairo.ImageSurface(cairo.FORMAT_RGB24,W,H); c=cairo.Context(surf)
    for f in range(n):
        ts=f/FPS; bi,tb=beat_at(timing,si,ts); frame(c,spec,si,bi,tb,timing[si][bi],ts,sd); surf.flush(); p.stdin.write(bytes(surf.get_data()))
    p.stdin.close(); assert p.wait()==0
    os.rename(tmp,os.path.join(a.dir,f"scene{si}.mp4")); print("scene",si,n,"frames")

def spoken_lines(spec): return [b["spoken"] for s in spec["scenes"] for b in s["beats"]]
def scene_sizes(spec): return [len(s["beats"]) for s in spec["scenes"]]

def cmd_vsjs(a):
    spec=load(a.spec); check_spec(spec)
    tpl=open(os.path.join(os.path.dirname(os.path.abspath(__file__)),"voicestudio_job.js")).read()
    js=(tpl.replace("__LINES__",json.dumps(spoken_lines(spec))).replace("__SCENES__",json.dumps(scene_sizes(spec)))
        .replace("__VOICE__",json.dumps(a.voice)).replace("__FILE__",json.dumps(a.file)))
    open(a.out,"w").write(js); print(f"wrote {a.out}: {len(spoken_lines(spec))} lines, scenes {scene_sizes(spec)}")

def cmd_timing(a):
    fr=json.loads(a.frames); json.dump([[f/FPS for f in s] for s in fr],open(a.out,"w")); print("total seconds",sum(map(sum,fr))/FPS)

def cmd_piper(a):
    import wave, numpy as np
    spec=load(a.spec); check_spec(spec); SR=22050; os.makedirs("audio",exist_ok=True); chunks=[]; timing=[]
    for si,s in enumerate(spec["scenes"]):
        tb=[]
        for bi,b in enumerate(s["beats"]):
            f=f"audio/s{si}b{bi}.wav"
            subprocess.run([sys.executable,"-W","ignore","-m","piper","-m",a.model,"-c",a.model+".json","-f",f,"--length-scale","1.06","--sentence-silence","0.25"],input=b["spoken"].encode(),check=True,capture_output=True)
            w=wave.open(f); x=np.frombuffer(w.readframes(w.getnframes()),dtype=np.int16); w.close()
            lead=.35+(.35 if bi==0 else 0); tail=.55+(.35 if bi==len(s["beats"])-1 else 0); nf=math.ceil((lead+len(x)/SR+tail)*FPS)
            tot=nf*SR//FPS; out=np.zeros(tot,np.int16); o=int(lead*SR); out[o:o+len(x)]=x; chunks.append(out); tb.append(nf/FPS)
        timing.append(tb)
    m=np.concatenate(chunks); w=wave.open("audio/master.wav","wb"); w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(m.tobytes()); w.close()
    json.dump(timing,open("timing.json","w")); print("master.wav + timing.json, total",sum(map(sum,timing)))

def cmd_kokoro(a):
    """Narrate every beat with Kokoro (CPU, ONNX). Pads each beat to whole frames so audio and video stay in sync."""
    import wave, numpy as np
    from kokoro_onnx import Kokoro
    spec=load(a.spec); check_spec(spec); os.makedirs("audio",exist_ok=True)
    k=Kokoro(a.model,a.voices); lang="en-gb" if a.voice.startswith("b") else "en-us"
    chunks=[]; timing=[]; SR=None
    for si,s in enumerate(spec["scenes"]):
        tb=[]
        for bi,b in enumerate(s["beats"]):
            x,sr=k.create(b["spoken"],voice=a.voice,speed=a.speed,lang=lang); SR=SR or sr
            x=np.clip(np.asarray(x,dtype=np.float32)*32767,-32768,32767).astype(np.int16)
            lead=.35+(.35 if bi==0 else 0); tail=.55+(.35 if bi==len(s["beats"])-1 else 0); nf=math.ceil((lead+len(x)/SR+tail)*FPS)
            tot=nf*SR//FPS; out=np.zeros(tot,np.int16); o=int(lead*SR); n=min(len(x),tot-o); out[o:o+n]=x[:n]; chunks.append(out); tb.append(nf/FPS)
            print(f"  scene {si} beat {bi}: {len(x)/SR:.1f}s",flush=True)
        timing.append(tb)
    m=np.concatenate(chunks); w=wave.open("audio/master.wav","wb"); w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(m.tobytes()); w.close()
    json.dump(timing,open("timing.json","w")); print("master.wav + timing.json, total",round(sum(map(sum,timing)),1),"s")

def cmd_check(a):
    """Layout check. For every beat, render content-only and background-only frames at several moments and fail if
    any scene pixel lands in the caption band (y >= SAFE_Y); also report text that could not be fitted to its box."""
    import cairocffi as cairo, numpy as np
    bad=0
    for path in a.specs:
        spec=load(path); check_spec(spec); WARN.clear(); probs=[]
        tp=os.path.join(os.path.dirname(path),"timing.json")
        timing=load(tp) if os.path.exists(tp) else synth_timing(spec)
        def img(si,bi,tb,ts,content):
            surf=cairo.ImageSurface(cairo.FORMAT_RGB24,W,H); c=cairo.Context(surf)
            frame(c,spec,si,bi,tb,timing[si][bi],ts,sum(timing[si])+99,content=content,cap=False)
            surf.flush(); return np.frombuffer(surf.get_data(),np.uint8).reshape(H,W,4)[:,:,:3].astype(int)
        for si,s in enumerate(spec["scenes"]):
            for bi,b in enumerate(s["beats"]):
                bd=timing[si][bi]; t0=sum(timing[si][:bi])
                for tb in sorted({.3,1.0,bd/2,max(.3,bd-.4)}):
                    ts=max(t0+tb,.4)
                    diff=np.abs(img(si,bi,tb,ts,True)[SAFE_Y:]-img(si,bi,tb,ts,False)[SAFE_Y:]).max(axis=2)
                    ys,xs=np.nonzero(diff>10)
                    if len(ys): probs.append(f"scene {si} beat {bi} t={tb:.1f}s: content in caption band at y={SAFE_Y+ys.min()} x={xs.min()}..{xs.max()}"); break
                caption_probe=cairo.Context(cairo.ImageSurface(cairo.FORMAT_RGB24,W,H)); caption(caption_probe,b["caption"])
        probs+=sorted(set(WARN)); bad+=len(probs)
        print(f"{path}: {'OK' if not probs else str(len(probs))+' problems'}")
        for p_ in probs: print("   ",p_)
    sys.exit(1 if bad else 0)

def cmd_assemble(a):
    lst=os.path.join(a.dir,"list.txt"); n=len([f for f in os.listdir(a.dir) if f.startswith("scene") and f.endswith(".mp4") and ".tmp" not in f])
    open(lst,"w").write("".join(f"file '{os.path.abspath(os.path.join(a.dir,f'scene{i}.mp4'))}'\n" for i in range(n)))
    sil=os.path.join(a.dir,"silent.tmp.mp4"); tmp=a.out+".tmp.mp4"
    subprocess.run(["ffmpeg","-y","-loglevel","error","-f","concat","-safe","0","-i",lst,"-c","copy",sil],check=True)
    subprocess.run(["ffmpeg","-y","-loglevel","error","-i",sil,"-i",a.audio,"-map","0:v","-map","1:a","-c:v","copy","-c:a","aac","-b:a","160k","-ar","44100","-shortest",tmp],check=True)
    os.rename(tmp,a.out); os.remove(sil)
    print(subprocess.run(["ffprobe","-v","error","-show_entries","format=duration,size","-of","compact",a.out],capture_output=True,text=True).stdout.strip())

def main():
    ap=argparse.ArgumentParser(); sp=ap.add_subparsers(dest="cmd",required=True)
    p=sp.add_parser("preview"); p.add_argument("spec"); p.add_argument("outdir"); p.add_argument("--timing"); p.set_defaults(f=cmd_preview)
    p=sp.add_parser("render"); p.add_argument("spec"); p.add_argument("timing"); p.add_argument("scene",type=int); p.add_argument("--dir",default="out"); p.set_defaults(f=cmd_render)
    p=sp.add_parser("vs-js"); p.add_argument("spec"); p.add_argument("--voice",required=True); p.add_argument("--out",default="vs_job.js"); p.add_argument("--file",default="cve_vo_master.wav"); p.set_defaults(f=cmd_vsjs)
    p=sp.add_parser("timing"); p.add_argument("frames"); p.add_argument("out"); p.set_defaults(f=cmd_timing)
    p=sp.add_parser("piper"); p.add_argument("spec"); p.add_argument("--model",required=True); p.set_defaults(f=cmd_piper)
    p=sp.add_parser("kokoro"); p.add_argument("spec"); p.add_argument("--model",required=True); p.add_argument("--voices",required=True); p.add_argument("--voice",default="bf_emma"); p.add_argument("--speed",type=float,default=1.0); p.set_defaults(f=cmd_kokoro)
    p=sp.add_parser("check"); p.add_argument("specs",nargs="+"); p.set_defaults(f=cmd_check)
    p=sp.add_parser("assemble"); p.add_argument("audio"); p.add_argument("out"); p.add_argument("--dir",default="out"); p.set_defaults(f=cmd_assemble)
    a=ap.parse_args(); a.f(a)
if __name__=="__main__": main()
