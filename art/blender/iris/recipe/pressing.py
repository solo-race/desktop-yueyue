"""Pressing, fastenings and folds cut for the T12 charts, not general yardage."""
import numpy as np


def under_waist():
    """Six independent darts and pleat releases; no shared stamp at the slit."""
    h,w = 1096,672
    y,x = (np.indices((h,w),dtype='f')+.5)/np.array([h,w],dtype='f')[:,None,None]
    rng = np.random.default_rng(506)
    p = 2*np.pi
    seam = np.minimum(x,1-x)
    ditch = np.exp(-(seam/.0028)**2)
    binding = np.exp(-((seam-.0068)/.0057)**2)
    def ramp(t):
        a = np.clip(t,0,1)
        return a*a*(3-2*a)
    clear = ramp((.743-y)/.023)*ramp((y-.051)/.067)*ramp(seam/.024)
    def buckle(a,side):
        return (.68*np.exp(-((a-side*1.44)/1.57)**2)-np.exp(-a*a))
    panels = []
    for k in range(6):
        t = np.maximum(y-.074,0)
        fine = np.zeros_like(x)
        fall = np.zeros_like(x)
        # Gathered into the stay; the sharpest creases widen and then ease out.
        for j in range(15):
            a = (j+rng.uniform(0,.82))/15
            curve = t*rng.uniform(-.33,.33)+.012*np.sin(17*t+p*a)
            radius = rng.uniform(.0064,.013)+.026*t
            r = (x-a+curve)/radius
            lift = np.exp(-(t/rng.uniform(.155,.315))**2)
            fine += buckle(r,1)*lift*rng.uniform(.57,1.08)
        # Drape on the bias: three main flutes per panel; sag arcs across the troughs.
        for j in range(3):
            anchor = (j+.5)/3+rng.uniform(-.032,.032)
            direction = rng.choice([-1.,1.])
            middle = rng.uniform(.387,.556)
            lace = .74-y
            phase = rng.uniform(0,p)
            for side in (-1,1):
                offset = (y-middle)*rng.uniform(-.14,.18)
                offset += rng.uniform(.008,.036)*np.sin(y*rng.uniform(6,12)+phase+side)
                r = (x-anchor-.084*side+offset)/rng.uniform(.029,.060)
                shape = np.exp(-((y-middle)/rng.uniform(.138,.286))**2)
                fall += buckle(r,side)*shape*rng.uniform(.74,1.22)
            sag = y-middle+direction*(x-anchor)*rng.uniform(.24,.78)+1.68*(x-anchor)**2
            centre = anchor+.044*direction
            fall += buckle(sag/.021,1)*np.exp(-((x-centre)/.124)**2)*.81
            fall += buckle((sag-.097-.52*direction*(x-anchor))/.033,1)*np.exp(-((x-anchor)/.103)**2)*.64
            # Ease near the stiffer, topstitched tape. No raised line across the braid.
            for j2 in range(3):
                a = anchor+(j2-1)/11+rng.uniform(-.018,.018)
                dx = x-a+(y-.74)*rng.uniform(-.45,.4)
                r = dx/(rng.uniform(.008,.013)+lace**2*.47)
                fine += buckle(r,direction)*np.exp(-(lace/.114)**2)*1.24
        crease = clear*(.31*fine+.82*fall)
        z = .48+.37*np.tanh(crease)-.043*ditch+.016*binding
        tone = .52+.42*np.tanh(crease)
        panels.append(np.dstack([z,tone,ditch]))
    return 'Six gores • pinch and release',np.hstack(panels)


def keyhole():
    """Placket: 22 x 148 mm, bar-tacks and overcasting around four 14 mm slits."""
    v,u = (np.indices((3072,456))+.5)/np.array([3072,456])[:,None,None]
    p = 2*np.pi
    x,z = (u-.5)*22,v*148
    # Match the shank centres on T12 exactly. The first fastening starts 32 mm up.
    y = (z-32+17)%34-17
    valid = z>14
    y += .063*np.sin(2.73*x+.98*z)
    d = abs(x+.051*np.cos(p*z/8.42))
    # Confined draw on the cloth above and below each end.
    lift = .42-.19*np.exp(-(d/1.12)**2-((abs(y)-6.66)/3.1)**2)*valid
    lift += .08*np.cos(1.88*d+.44*y)*np.exp(-(d/5)**2-((abs(y)-5)/4.2)**2)*valid
    eye = np.exp(-(d/.35)**4-(abs(y)/6.71)**16)*valid
    raised = np.exp(-((d-.73)/.45)**4-(abs(y)/6.97)**24)
    cross = np.exp(-((abs(y)-6.95)/.439)**4-(d/1.52)**8)
    yarn = raised*(.78+.22*np.sin(p*(y/.26+.18*d)))
    yarn += cross*(.74+.26*np.cos(p*x/.27))
    # Two dark rows of running stitches in from the turned edges.
    a = (z+.187*np.sin(x))/2.52
    b = d-7.15-.021*np.cos(p*a)
    peak = np.sin(np.pi*(a%1))
    hole = np.exp(-(peak/.284)**2-(b/.347)**2)
    twist = np.exp(-(b/.159)**2)*np.minimum(2.84*peak,1)*(.84+.16*np.cos(7*p*b+3*p*a))
    shade = eye+.78*hole+.34*np.exp(-(b/.38)**2)
    top = yarn*valid+.86*twist
    lift += .27*top-.29*shade
    return 'Overcast • four fastenings',np.dstack([lift,shade,top])


def bow_press():
    """Compression into the knot, with a few off-grain breaks on the bias-cut ribbon."""
    rng = np.random.default_rng(709)
    panels = []
    y,x = (np.indices((440,1152))+.5)/np.array([440,1152])[:,None,None]
    y = (y-.061)/.878
    for j in range(4):
        tip = j >= 2
        a = np.zeros_like(y)
        # A round soft ridge against a shadow crease. Follow the actual tucked ends.
        def pinch(r):
            return .62*np.exp(-((r-1.42)/1.17)**2) - np.exp(-r*r)
        for end in ([x] if tip else [x,1-x]):
            for index in range(5):
                t = end*(.79 if tip else 1.57)
                curve = .113+.185*index+rng.uniform(-.058,.058)+t*rng.uniform(-.38,.38)
                curve += rng.uniform(.009,.031)*np.sin(13*t+rng.uniform(0,6))
                r = (y-curve)/(.025+rng.uniform(.03,.139)*t)
                span = np.exp(-((t-.067)/rng.uniform(.113,.33))**2)
                a += rng.uniform(.17,.62)*span*pinch(r)
        # Rounded buckles run partly across the tape and end inside the turned edge.
        for k in range(6):
            cx = rng.uniform(.24,.98) if tip else rng.uniform(.085,.46)
            cy = rng.uniform(0,1)
            line = x-cx+(y-cy)*rng.uniform(-.23,.26)+.107*(y-cy)**2
            a += pinch(line/rng.uniform(.018,.045))*np.exp(-((y-cy)/rng.uniform(.11,.33))**2)*rng.uniform(.11,.27)
        a *= np.clip(np.minimum(y,1-y)*18,0,1)
        a *= np.clip(np.minimum(x,1-x)*38,0,1)
        panels.append(np.dstack([.5+.45*a,.45+.6*a,.15+.71*abs(a)]))
    return 'Pull of the knot',np.concatenate(panels,axis=0)


def applique():
    """Tension at the applied edge, with a little easing on the bias."""
    y,x = (np.indices((768,768))+.5)/768
    p = 2*np.pi
    s = 12*x+.095*np.sin(2*p*x)
    y += .002*np.sin(7*p*x)
    def roll(v,d):
        return np.exp(-((y-v)/d)**2)
    seam = roll(.074,.022)
    thread = roll(.074,.0057)*np.clip(abs(np.sin(s*np.pi))*2.14-.17,0,1)
    eye = roll(.074,.015)*np.exp(-(np.sin(np.pi*s)/.234)**2)
    pull = np.sin(p*(s-2.5*y))*roll(.082,.054)
    u = x+.2*y
    ruckle = np.exp(-(np.sin(np.pi*(2*u+.13*np.sin(p*u)))/.53)**2)
    e = np.exp(-np.square(np.maximum(y-.1,0)/.38))
    h = .5-.123*seam+.14*thread-.18*eye+.045*pull+.061*roll(.039,.032)
    h += e*(.038-.158*ruckle)*np.minimum(y/.104,1)
    return 'Top seam',np.dstack([h,thread,eye+.41*seam+.19*ruckle*e])


def spade(braid):
    """Mirrored relief bands under the narrow pleat, crossed scallops on the pointed yoke."""
    y,x = (np.indices((768,768))+.5)/768
    p = 2*np.pi
    y = y+np.sin(p*(3*x+2*y))*.003
    def hill(h,w):
        return np.exp(-((y-h)/w)**2)
    t = x*(7 if braid else 10)
    twill = .74+.26*np.cos(p*(53*x+7*y))
    c = .097 if braid else .163
    cord = hill(c,.012 if braid else .019)*np.clip(abs(np.sin(t*np.pi))*2.42-.17,0,1)
    eye = hill(c,.027)*np.exp(-(np.sin(np.pi*t)/.246)**2)
    fold = .24*hill(.066,.109)-.18*hill(.008,.025)-.095*hill(c,.026)
    tension = .07*np.cos(p*t+8*y)*hill(c,.13)
    shade = .83*hill(c,.036)+.65*hill(.041,.078)
    if braid:
        curve = .544+.12*np.cos(p*x)
        lo = .276+.058*np.cos(p*(x*2+.5))
        cord += hill(curve,.021)+hill(curve-.052,.009)+.76*hill(lo,.017)
        for t in (0,.22,.42):
            u = abs((x+.5)%1-.5)-t
            v = y-(.544+.12*np.cos(p*t))
            z = u*.9-v*(t-.5)
            w = u*(t-.5)+v*.91
            cord += .92*np.exp(-((z/.044)**2+((w-.072)/.066)**2)**2)
        d = np.hypot((x-.5)*.92,y-.342)
        cord += hill(.756,.038)*(.68+.32*np.cos(p*x*41))+.32*hill(.713,.014)
        cord += .68*np.exp(-((d-.042)/.018)**2)
        stitch = np.cos(p*(9*x-6.3*y))**26+np.cos(p*(9*x+6.3*y))**26
        weave = stitch*np.clip((curve-y)*51,0,1)*np.clip((y-lo)*64,0,1)
        shade += .49*hill(.494,.27)
        cord += .44*weave
    else:
        fold += .226*hill(.38,.18)-.21*hill(.563,.048)+.12*hill(.67,.1)
        shade += .66*hill(.247,.276)+.9*hill(.563,.062)
        cord += hill(.545,.024)*(.66+.34*np.cos(p*34*x))
    cord *= twill
    lift = .39+fold+tension+.47*cord-.32*eye
    return ('Scallop on faille' if braid else 'Pressed box pleat'),np.dstack([lift,cord,shade+eye])
