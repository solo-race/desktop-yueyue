"""Deterministic 40 mm grounds and trim cards. No Blender, scene or disk access.

Each generator returns a short title and linear data channels, not a colour photo.
Packing happens once per requested image in the caller's Blender library.
"""
import numpy as np


def suiting():
    """Fine diagonal face on a soft black ground. Separate slubs in warp and filling."""
    y,x = (np.indices((1280,1280))+.5)/1280
    rng = np.random.default_rng(382)
    p = 2*np.pi
    def field(ends,picks):
        vals = rng.normal(size=(picks,ends))
        u,v = x*ends,y*picks
        i,j = np.floor(u).astype(int),np.floor(v).astype(int)
        a,b = u-i,v-j
        def row(k):
            return vals[k,i]*(1-a)+vals[k,(i+1)%ends]*a
        return row(j)*(1-b)+row((j+1)%picks)*b
    a = 144*x+.12*field(17,9)+.045*field(89,23)
    b = 111*y+.12*field(8,17)+.05*field(19,75)
    i,j = np.floor(a),np.floor(b)
    # Stagger the single tie down by one warp thread on each pick.
    top = (i+j)%3<2
    diagonal = .5+.5*np.sin(p*((a+b)/3-.24))
    crown = .5-.5*np.where(top,np.cos(p*a),np.cos(p*b))
    fly = .09*field(102,15)+.082*field(13,87)+.041*field(33,33)
    ply = np.sin(p*(np.where(top,2*a+b,2*b-a)+.12*field(37,43)))
    noise = rng.normal(size=x.shape)
    z = .24+.294*crown+.264*diagonal+.073*ply+.077*noise+.86*fly
    dark = .847-.32*crown-.321*diagonal+.127*noise+fly
    glint = .059+.29*crown+.466*diagonal+.105*ply+fly
    return 'Soft twill • staggered faces',np.dstack([z,dark,glint])


def velvet_face():
    """Cut pile, stroked along the tape; sparse bright tips above a darker ground."""
    n = 1152
    rng = np.random.default_rng(891)
    def brush(length, width):
        a = rng.normal(size=(n,n))
        for axis,run in enumerate((width,length)):
            for step in range(run):
                d = 2**step
                a = .5*a+.25*(np.roll(a,d,axis)+np.roll(a,-d,axis))
        return a/a.std()
    lay = brush(7,5)
    tuft = brush(3,2)
    fuzz = brush(1,0)
    flecks = np.maximum(brush(2,0)-1.74,0)
    height = .5+.045*lay+.078*tuft+.158*fuzz
    shade = .59+.042*lay+.073*tuft+.137*fuzz-.51*flecks
    tips = .325+.029*lay+.067*tuft+.165*fuzz+.59*flecks
    return 'Pile • nap, ground, tips',np.dstack([height,shade,tips])


def loom():
    y,x = np.indices((758,758))/758
    rng = np.random.default_rng(122)
    p = 2*np.pi
    a = 75*x+.16*np.cos(p*(y*2+x*6))+.11*np.sin(p*7*y)
    b = 69*y+.13*np.sin(p*(3*x-5*y))+.1*np.cos(p*2*x)
    warp = (np.floor(a)+np.floor(b))%3 < 2
    relief = .48+.27*np.where(warp,-np.cos(p*a),-np.cos(p*b))
    slub = rng.normal(size=75)[np.floor(a).astype(int)%75]+rng.normal(size=69)[np.floor(b).astype(int)%69]
    relief += .034*slub+.05*rng.normal(size=x.shape)
    return '2:1 twill • height, dye, pick',np.stack([
        relief,.28+.44*relief+.056*slub,.5-.42*np.cos(p*b)],axis=2)


def satin_phase():
    """Fine longitudinal filaments; short oblique dashes only at intersections."""
    y,x = np.indices((1024,1024))/1024
    p = 2*np.pi
    a = 170*y+.17*np.sin(p*(4*y+2*x))+.08*np.sin(p*9*x)
    b = 205*x+.091*np.sin(p*(3*y-4*x))+.04*np.cos(p*13*y)
    return y,x,a,b


def duchesse():
    """Five-end warp satin, staggered tie-downs instead of full-width ribs."""
    rng = np.random.default_rng(97)
    y,x,a,b = satin_phase()
    p = 2*np.pi
    i = np.floor(a)
    c = ((b+2*i)%5)-.5
    c = (c+2.5)%5-2.5
    weft = np.exp(-(c/.51)**2)
    cross = .5-.5*np.cos(p*a)
    gleam = cross*weft
    fuzz = rng.normal(size=x.shape)
    relief = .55+.18*cross-.33*gleam+.036*fuzz
    fiber = rng.normal(size=170)[i.astype(int)%170]
    dye = .5-.37*gleam+.05*fuzz+.078*fiber
    dye += .032*np.cos(p*(x*7+3*y))
    return 'Five-end satin',np.stack([relief,dye,.54+.25*cross-.45*gleam+.043*fuzz+.044*fiber],2)


def crepon():
    """Irregular alternating twist instead of full-length slubs on the sheer weave."""
    y,x = np.indices((1024,1024))/1024
    rng = np.random.default_rng(153)
    p = 2*np.pi
    def field(n):
        src = rng.normal(size=(n,n))
        i,j = (x*n).astype(int),(y*n).astype(int)
        u,v = x*n-i,y*n-j
        def row(k):
            return src[k,i]*(1-u)+src[k,(i+1)%n]*u
        return row(j)*(1-v)+row((j+1)%n)*v
    a = 94*x+.23*field(24)+.12*field(47)
    b = 96*y+.23*field(24)+.12*field(47)
    crown = np.where((np.floor(a)+np.floor(b))%2==0,-np.cos(p*a),-np.cos(p*b))
    twist = np.sin(p*(a+np.where(np.floor(a)%4<2,2*b,-2*b)))
    grain = .12*field(88)+.09*field(43)+.04*field(23)
    relief = .5+.19*crown+.06*twist+grain
    slub = rng.normal(size=94)[np.floor(a).astype(int)%94]*(.43+.27*field(17))
    density = .51+.19*crown+1.05*grain+.11*slub+.06*rng.normal(size=x.shape)
    return 'S Z crepe',np.stack([relief,density,.5+.5*twist],2)


def garland():
    """Satin stitch in three directions over the ground. Split leaves, a flower and a bud."""
    y,x = (np.indices((864,1536))+.5)/np.array([864,1536])[:,None,None]
    p = 2*np.pi
    shape = x.shape
    relief = np.zeros(shape)
    floss = np.zeros(shape)
    angle = np.zeros(shape)
    def cap(t,w):
        return np.clip(1-(t/w)**2,0,1)**.44
    def lay(z,amount,rotation):
        take = z>relief
        angle[take] = np.broadcast_to(rotation,shape)[take]%0.5
        np.copyto(floss,amount*z,where=take)
        np.maximum(relief,z,out=relief)
    def floats(phase):
        return .79+.21*np.cos(p*phase)
    # The stem changes direction on alternate half-repeats.
    stem = .51-.166*np.cos(p*x)
    ridge = y-stem
    slant = np.arctan(.59*np.sin(p*x))
    lay(cap(ridge,.016)*floats(195*x-9*ridge),.71,slant/p+.25)
    lay(cap(ridge+.015,.007)*floats(108*x+9*ridge),.86,slant/p)
    for a,s in [(.144,-.91),(.172,1.61),(.259,-.64),(.351,1.27),(.395,-1.19)]:
        u = np.minimum(x,1-x)-a
        v = (y-(.51-.166*np.cos(p*a)))/1.74
        b = u*np.cos(s)+v*np.sin(s)
        c = -u*np.sin(s)+v*np.cos(s)+2.6*b*b
        t = b/.121
        w = .028*np.clip(np.sin(np.pi*t),.0001,1)**.79
        leaf = cap(c,w)*(t>0)*(t<1)
        leaf *= floats(b*166+abs(c)*51)*(.89+.1*np.cos(p*c*23))
        leaf *= 1-.65*cap(c,.0023)
        lay(leaf,.725,(s/p+.25)*np.sign(.5-x))
    for a,b,scale in [(0,.34,1),(.5,.652,.68)]:
        u = ((x-a+.5)%1-.5)/scale
        v = (y-b)/(scale*1.74)
        theta = np.arctan2(v,u)
        r = np.hypot(u,v)
        relief *= 1-.95*cap(r,.109)
        floss *= 1-.95*cap(r,.109)
        for k in range(5):
            t = p*k/5-.21
            along = u*np.cos(t)+v*np.sin(t)
            across = -u*np.sin(t)+v*np.cos(t)
            length = .092+.012*np.cos(3*t)
            plump = .041+.009*np.sin(2*t)
            petal = np.hypot((along-.057)/(.58*length),
                              across/(plump*np.clip(.67+along*5,.6,1.24)))
            crown = cap(petal,1.)
            lay(crown*floats(91*across+5*along+2*np.sin(theta-t)),.972,t/p)
        eye = cap(r,.034)*(.66+.25*np.cos(14*theta+21*r))
        lay(.98*eye,.43,theta/p)
        stamen = np.maximum(cap(r-.022,.006)*(.77+.23*np.sin(9*theta)),cap(r,.011))
        lay(stamen,2.4,theta/p)
    # Narrow corded selvedges coupled by widely spaced needle picks.
    side = np.minimum(y,1-y)
    cord = cap(side-.045,.013)*floats(211*x+3*y)+.79*cap(side-.083,.006)
    pick = cap(side-.023,.004)*np.clip(2.9*abs(np.sin(29*np.pi*x))-.17,0,1)
    lay((cord+.68*pick),.65,.25)
    return 'Wildflower · raised floss, hue and grain',np.dstack([relief,floss,angle])


def plush_edge():
    """The two woven margins on a pile ribbon, caught with a fine running stitch."""
    y,x = (np.indices((480,1024))+.5)/np.array([480,1024])[:,None,None]
    p = 2*np.pi
    y = np.minimum(y,1-y)
    t = 22*x+.049*np.cos(p*(x*3+2*y))
    def line(a,w):
        return np.exp(-((y-a)/w)**2)
    needle = line(.058,.012)*np.exp(-(np.sin(np.pi*t)/.21)**2)
    binding = line(.024,.023)*(.64+.36*np.cos(p*(x*126+y)))
    stitch = line(.057,.006)*np.clip(3*abs(np.sin(np.pi*t))-.2,0,1)
    fringe = np.clip((.087-y)*54,0,1)*(.8+.2*np.cos(p*(x*125+y)))
    fold = .3+.39*binding-.16*line(.082,.019)+.33*stitch-.2*needle
    return 'Woven margin',np.dstack([fold,stitch+.46*binding,fringe+.53*needle])


def valenciennes():
    """15 mm heading, bobbin diamonds, little petal medallions and a looped scallop."""
    y,x = (np.indices((768,1024))+.5)/np.array([768,1024])[:,None,None]
    p = 2*np.pi
    x -= .5
    def yarn(d,w):
        return np.clip(1-(d/w)**2,0,1)**.32
    def pierce(r,u,v):
        return np.hypot(x-u,(y-v)*.77)-r
    thread = .87+.13*np.cos(p*(x*72-y*16))
    net = np.maximum(yarn(np.sin(p*(7*x+5*y)),.32),yarn(np.sin(p*(7*x-5*y)),.32))
    arch = .703+.103*np.cos(p*x)
    net *= (y<arch+.013)
    # Raised head cord where the tape is sewn to the lawn.
    seam = (.53+.47*np.cos(p*(x*32+y*1.3)))*yarn(y-.097,.078)
    head = .67*yarn(y-.145,.037)+.82*yarn(y-.033,.024)+.72*seam
    gimp = yarn(y-arch,.029)+.85*yarn(y-arch+.083,.017)
    lower = (.847+.082*np.cos(p*x)-.059*np.cos(p*x*5))
    bottom = yarn(y-lower,.027)
    legs = yarn(np.sin(p*x*2.5),.23)*(y>arch)*(y<lower)
    # Picots worked into the outer line. Offset follows the five lobes.
    for k in range(-2,3):
        u = k/5
        v = .847+.082*np.cos(p*u)
        bottom += yarn(pierce(.032,u,v-.012),.010)
    center = np.zeros_like(y)
    for a in np.arange(6)*p/6:
        u,v = x,y-.475
        along = u*np.cos(a)+.77*v*np.sin(a)
        across = .77*v*np.cos(a)-u*np.sin(a)
        petal = np.hypot((along-.106)/.084,across/.062)
        floss = .78+.22*np.cos(p*(along*67-abs(across)*13))
        center = np.maximum(center,yarn(petal,1)*floss)
    center += yarn(pierce(.039,0,.475),.024)
    wave = .4+.058*np.cos(p*x*2)
    flourish = yarn(y-wave,.021)
    for a in [.24,.34,.45]:
        u = abs(x)-a
        v = y-(.4+.058*np.cos(p*a*2))
        leaf = np.hypot((u-.03)/.059,(v-.094+.91*u)/.07)
        flourish = np.maximum(flourish,yarn(leaf,1))
    motif = np.maximum(center,flourish)
    gimp = np.maximum.reduce([head, gimp, bottom, .75*legs])
    yarn_height = np.maximum(motif,gimp)*thread
    coverage = np.maximum.reduce([net,yarn_height*2.,(y<.167)*1.])
    return 'Five loops on bobbin mesh',np.dstack([yarn_height,coverage,
                                                               .28*net+.67*yarn_height])


def turn_under():
    """Top-stitched double fold: a pinched stitch line and the round, pressed edge."""
    y,x = (np.indices((256,768))+.5)/np.array([256,768])[:,None,None]
    p = 2*np.pi
    t = x*11+.058*np.cos(p*3*x)
    y += .012*np.sin(p*3*x)+.004*np.cos(p*(t+2*y))
    def hill(v,sigma):
        return np.exp(-((y-v)/sigma)**2)
    holes = np.exp(-(np.sin(np.pi*t)/.249)**2)*hill(.263,.066)
    pick = hill(.261,.021)*np.clip(2.3*abs(np.sin(np.pi*t))-.13,0,1)
    pick *= .84+.16*np.cos(p*(51*x-y*6))
    turn = .41+.18*hill(.125,.144)-.12*hill(.264,.051)+.24*hill(.813,.218)
    tension = .052*np.sin(p*(t+.3*y))*hill(.223,.24)
    z = turn+tension+.36*pick-.19*holes-.17*hill(.991,.069)
    return 'Turned hem',np.dstack([z,pick,holes+.58*hill(.255,.04)])


def gathering():
    """Soft, tapered ridges radiating from each of the two gathered edges."""
    y,x = (np.indices((1024,768))+.5)/np.array([1024,768])[:,None,None]
    rng = np.random.default_rng(133)
    relief = np.zeros_like(x)
    for t in (y,1-y):
        for j in range(11):
            a = (j+rng.uniform(0,.85))/11
            curve = t*rng.uniform(-.45,.45)+.043*np.sin(11*t+j*.61)
            d = (x-a+curve+.5)%1-.5
            radius = rng.uniform(.006,.013)+.055*t
            point = d/radius
            amplitude = np.exp(-(t/rng.uniform(.118,.32))**2)
            dart = np.exp(-((point+1.23)/1.04)**2)*.74-np.exp(-point**2)
            relief += dart*amplitude*rng.uniform(.54,1.19)
    z = .5+.31*relief
    margin = np.minimum(y,1-y)
    open_weave = (.5+.18*relief)*(1-.62*np.exp(-(margin/.135)**2))
    return 'Gather tension',np.dstack([z,open_weave,z])


def tulle():
    """Purl net, a climbing tendril and satin-stitched violets. Stop before the wrist piping."""
    y,x = (np.indices((1024,1024))+.5)/1024
    p = 2*np.pi
    # 24 diamonds wide, with twisted sides and short shared vertical brides.
    s = 24*x+.067*np.cos(p*(x*3+y*8))+.035*np.cos(p*(y*11-x*7))
    t = 18*y+.062*np.sin(p*(y*6+x*13))+.047*np.cos(p*(x*5-y*3))
    dx = np.abs(s%1-.5)
    dy = np.abs(t%1-.5)
    # Distance from either half-cell centre to a common hexagonal edge.
    def cell(u,v):
        return np.minimum(.5-abs(u),.5-.5*abs(u)-abs(v))
    d = np.maximum(cell(dx,dy*1.5),cell(.5-dx,(.5-dy)*1.5))
    twist = .83+.17*np.cos(p*(s*4-t*3))
    net = np.clip(1.28-np.abs(d)/.101,0,1)*twist
    def silk(d,w):
        return np.clip(1-(d/w)**2,0,1)**.38
    def lobe(u,v,h,w):
        return np.clip(2-2*((u/h)**2+(v/w)**2),0,1)**.52
    x = x-.5
    stem = .435+.105*np.cos(p*x)
    thread = silk(y-stem,.014)*(.78+.22*np.cos(p*(x*93+6*y)))
    # Leaves straddle the vine; crossed satin picks meet at a darker vein.
    for a,angle in [(.18,-.87),(.235,.57),(.337,-1.29),(.406,.83)]:
        u,v = abs(x)-a,y-(.435+.105*np.cos(p*a))
        along = u*np.cos(angle)+v*np.sin(angle)
        across = -u*np.sin(angle)+v*np.cos(angle)
        leaf = lobe(along-.073,across,.079,.042)
        texture = .73+.22*np.cos(p*(along*64-abs(across)*14))+.05*np.cos(p*across*33)
        leaf *= texture*(1-.42*silk(across,.007))
        thread = np.maximum(thread,leaf)
    for u,v,scale in [(x,y-.476,1.),(abs(x)-.5,y-.33,.51)]:
        theta = np.arctan2(v,u)
        r = np.hypot(v,u)/scale
        end = .136+.036*np.sin(5*theta)+.01*np.cos(3*theta)
        radius = .5*(end+.034)
        petal = silk(r-radius,radius-.024)
        ripple = .73+.24*np.cos(67*theta+23*r)+.03*np.sin(140*r)
        thread = np.maximum(thread,petal*ripple)
        thread = np.maximum(thread,silk(r-.032,.012))
        thread = np.maximum(thread,.72*silk(r,.013))
    arch = .637+.064*np.cos(p*2*x)
    gimp = silk(y-arch,.012)+silk(y-arch-.046,.009)
    gimp += silk(y-.08,.011)+silk(y-.125,.006)
    gimp += silk(y-.877,.017)+silk(y-.903,.009)
    gimp *= .71+.23*np.cos(p*(x*119+y*7))
    relief = np.maximum(thread,gimp)
    density = np.maximum(net,relief*1.9)
    return 'Violets on twist net',np.dstack([relief,density,net*.24+relief*.76])


def lockstitch():
    """Fine, twisted top thread sinking into two needle holes, on a folded dark ground."""
    y,x = (np.indices((144,1024))+.5)/np.array([144,1024])[:,None,None]
    p = 2*np.pi
    t = x*14+.032*np.sin(2*p*x)
    v = y-.5+.059*np.sin(x*p*4)+.06*(t%1-.5)
    peak = np.sin(np.pi*(t%1))
    knot = np.exp(-(peak/.24)**2-(v/.23)**2)
    strand = np.sqrt(np.clip(1-(v/.155)**2,0,1))*np.clip(2.7*peak-.084,0,1)
    spun = .76+.24*np.sin(p*(4*t+1.8*v))
    relief = .32+.53*strand*spun-.22*knot-.093*np.exp(-(v/.306)**2)
    relief += .079*np.cos(p*t)*np.exp(-(v/.45)**2)
    return 'Needle return',np.dstack([relief,strand*spun,knot])


def drawnwork():
    """A recessed hemstitch with short twisted ties. The folds pucker at the needle."""
    y,u = (np.indices((1024,512))+.5)/np.array([1024,512])[:,None,None]
    p = 2*np.pi
    t = y*12+.13*np.sin(p*2*y)+.045*np.cos(p*5*y)
    x = (u+.5)%1-.5+.004*np.sin(p*3*y)+.003*np.cos(p*t)
    r = abs(x)
    eye = np.exp(-((r-.049)/.014)**2-(np.sin(np.pi*t)/.24)**2)
    cord = np.exp(-((r-.045)/.0101)**2)*(.81+.19*np.cos(p*(2*t+29*r)))
    tie = np.exp(-(((t-.61*x+.5)%1-.5)/.062)**2)*(r<.047)*(.84+.16*np.cos(p*(7*t+40*x)))
    thread = cord+tie
    void = np.exp(-(r/.046)**6)
    shade = .88*void+.42*eye+.27*np.exp(-(r/.091)**2)
    release = np.exp(-(r/.139)**2)
    lift = .51+.18*thread-.17*shade+.051*np.cos(p*(t+.62*r))*release
    lift += .10*np.cos(p*(1.8*r+1.1*np.sin(p*y)))*release
    return 'Pin tuck • faggoting',np.dstack([lift,shade,thread])


def picot():
    """Wire-edge braid: two twisted strands crossing like a chain, on a dark tape."""
    y,x = (np.indices((384,768))+.5)/np.array([384,768])[:,None,None]
    p = 2*np.pi
    def thread(d,w):
        return np.clip(1-(d/w)**2,0,1)**.5
    h = .5-abs(y-.5)
    t = x+.012*np.cos(p*x)
    q = .239*np.sin(p*t)
    width = .041+.017*abs(np.cos(p*t))
    left = thread(y-.5-q,width)*(.74+.26*np.sin(p*(t*14+4*y)))
    right = thread(y-.5+q,width)*(.74+.26*np.sin(p*(t*15-4*y)))
    strand = np.where(x>.25,left,right)
    knot = np.maximum(left,right)
    hoop = thread(h-.164,.048)*(.81+.19*np.cos(p*(t*15-y)))
    pick = thread(h-.065,.023)*np.clip(3*abs(np.sin(2*np.pi*t))-.13,0,1)
    raised = np.maximum(.7*knot+.34*strand,.83*hoop)
    return 'Chain braid',np.dstack([raised+.75*pick,knot*.71+hoop+.83*pick,
                                               thread(h-.222,.067)+thread(h-.059,.035)])


def oxblood():
    """Translucent curved crown over a separate dark, crinkled foil."""
    y,x = (np.indices((512,512))+.5)/256-1
    r = np.hypot(x,y)
    a = np.arctan2(y,x)
    p = 2*np.pi
    ripple = np.zeros_like(x)
    rng = np.random.default_rng(125)
    for k in range(38):
        theta = rng.random()*p
        phase = rng.random()*p
        u = x*np.sin(theta)+y*np.cos(theta)
        ripple += .039*np.cos(u*rng.uniform(9,164)+phase+.74*np.cos(17*x-8*y))
    bank = np.exp(-((r-.792-.05*np.sin(2*a))/.194)**2)
    value = (.037+.83*bank)*(.79+.165*np.sin(4*a+2*r)+.37*ripple)
    return 'Ruby backing',np.dstack([value,.5+.41*ripple,bank])


def milgrain():
    """Two narrow rails enclosing chased beading and a dark, worn seam."""
    v,u = (np.indices((384,256))+.5)/np.array([384,256])[:,None,None]
    p = 2*np.pi
    def rail(y, width):
        return np.exp(-((v-y)/width)**2)
    bead = np.hypot((u-.5)*2.38,(v-.452)*6.85)
    grain = np.sqrt(np.clip(1-bead**2,0,1))
    chasing = np.exp(-((bead-1)/.165)**2)*rail(.452,.31)
    polish = rail(.119,.033)+rail(.694,.038)
    height = .41+.276*grain+.153*polish-.19*chasing
    oxide = .67*chasing+.47*rail(.208,.049)+.32*rail(.296,.114)+.72*rail(.875,.07)
    brush = .5+.3*np.cos(p*61*v+.14*np.sin(p*u))
    return 'Milgrain',np.dstack([height,oxide,brush])


def filament():
    """A bundle of reeled filaments catches the key across several picks, then dips under."""
    y,x,a,b = satin_phase()
    p = 2*np.pi
    rng = np.random.default_rng(582)
    i = np.floor(a).astype(int)
    j = np.floor((b+2*i-.45)/5).astype(int)
    angle = rng.normal(0,.29,size=(170,41))[i%170,j%41]
    crowns = (.5-.5*np.cos(p*a))**.38
    short = .5-.5*np.cos(p*(b+2*i-.45)/5)
    wavering = rng.normal(0,.12,size=(128,103))[(y*128).astype(int),(x*103).astype(int)]
    wisp = rng.normal(0,.075,size=x.shape)
    gloss = .21+(.29+.51*angle)*short+.48*angle+wavering+wisp
    z = .25+.27*crowns+.23*angle+.18*short+.24*wisp
    return 'Reeled silk', np.dstack([z,gloss,.28+crowns*short*.33+.59*angle+wavering])


def selvedge():
    """Corded tape, prick-stitch, tension and soft crease into the facing."""
    y,x = (np.indices((256,1024))+.5)/np.array([256,1024])[:,None,None]
    p = 2*np.pi
    t = 13*x+.06*np.sin(p*3*x)
    y += .004*np.sin(p*5*x)+.003*np.sin(p*13*x)
    def rise(mid,rad):
        return np.exp(-((y-mid)/rad)**2)
    thread = rise(.311,.026)*np.clip(np.minimum(t%1,1-t%1)*11,0,1)**1.9
    eye = rise(.311,.048)*np.exp(-(np.sin(t*np.pi)/.23)**2)
    welt = rise(.136,.051)*(.5+.5*np.cos(p*(x*59+1.63*y)))**2
    lift = .24+.3*rise(.135,.102)+.2*welt+.32*thread-.16*eye
    lift += .074*np.cos(2*np.pi*t+2*y)*rise(.35,.19)-.088*rise(.275,.053)
    cord = (.72*welt+.63*thread)*(.87+.13*np.sin(p*(47*x+8*y)))
    shade = .32*rise(.26,.04)+.85*eye+.18*rise(.12,.098)
    return 'Fold and pick',np.dstack([lift,cord,shade])


def felled():
    """Closed seam. The turn is rounder than the crease under the machine foot."""
    y,x = (np.indices((192,3072))+.5)/np.array([192,3072])[:,None,None]
    u = x*118+.08*np.sin(np.pi*26*x)
    v = y*24
    tension = np.cos(2*np.pi*u)
    fade = np.clip(np.minimum(x,1-x)*13.5,0,1)
    fade = fade**2*(3-2*fade)
    v *= 1+.072*tension+.12*np.sin(39*np.pi*x)
    roll = np.exp(-((v-.97)/.84)**2)
    foot = np.exp(-(v/.3)**2)
    pull = np.exp(-(v/1.43)**2)
    relief = .46+fade*(.196*roll-.35*foot+(.047*tension-.039)*pull)
    ink = fade*(.69*foot+.15*pull+.088*tension*pull)
    return 'Princess • pressed seam',np.dstack([relief,ink,roll*fade])


def bias(twist=False):
    """12.9 mm black satin cut on the bias; a separate 8 mm repeat for the soutache."""
    y,x = (np.indices((512,512))+.5)/512
    p = 2*np.pi
    noise = np.random.default_rng(171).normal(size=x.shape)
    if twist:
        a = 14*y+12*x+.066*np.sin(p*(3*x-y))
        strand = (.5-.5*np.cos(p*a))**.56
        filament = .5+.5*np.sin(p*(3*a-21*x+.23*np.sin(p*a)))
        vals = [.24+.35*strand+.117*filament,.233+.40*strand*filament+.21*strand,.30+.433*strand]
        name = 'Soutache'
    else:
        # Long floats cross on alternating diagonals and catch a narrow strip of light.
        a = 30*x-20*y+.074*np.cos(p*(3*x+2*y))
        b = 20*x+25*y+.093*np.sin(p*(2*x-4*y))
        face = (np.floor(a)+2*np.floor(b))%5<4
        gleam = .5-.5*np.cos(p*a)
        rib = np.where(face,gleam,.33-.29*np.cos(p*b))
        ply = .04*np.cos(p*(2*a+b))
        vals = [.35+.32*rib+ply,.063+.873*rib,.30+.17*gleam+.11*rib+ply]
        name = 'Bias cut'
    return name,np.stack([v+.051*noise for v in vals],2)


def damask(raw):
    """Float reversal driven by a repeatable, single-channel pattern card."""
    f = raw.copy()
    for axis in (0,1):
        f = .5*f+.25*(np.roll(f,-1,axis)+np.roll(f,1,axis))
    # Upsample the card before laying individual ends. Repeat at both selvedges.
    for axis in (0,1):
        f = np.repeat(f,2,axis=axis)
        f = .5*f+.25*(np.roll(f,-1,axis)+np.roll(f,1,axis))
    h,w = f.shape
    figure = np.clip((f-.097)/.658,0,1)
    shape = np.sqrt(figure)
    rng = np.random.default_rng(191)
    p = 2*np.pi
    y,x = (np.indices((h,w))+.5)/np.array([h,w])[:,None,None]
    a = x*165+.09*np.cos(p*(5*x+y))+.036*np.sin(p*18*y)
    b = y*145+.08*np.sin(p*(2*x-6*y))+.056*np.cos(p*13*x)
    i,j = np.floor(a),np.floor(b)
    bind = (i+2*j)%5<1
    warp,fill = .5-.5*np.cos(p*a),.5-.5*np.cos(p*b)
    grain = np.where(bind,fill*.65,warp)
    float_yarn = np.where(bind,warp*.46,fill)
    fleck = rng.normal(size=x.shape)*.043
    z = .30+.32*((1-figure)*grain+figure*float_yarn)+.168*shape+fleck
    flash = float_yarn*(.81+.088*rng.normal(size=145)[j.astype(int)%145])+fleck
    return np.dstack([z,figure,flash])
