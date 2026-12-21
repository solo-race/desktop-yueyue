"""T12 surface charts, directional normals and the two reversible sleeve tucks.

One BU = 1 m. Warp / Tailor = one repeat per 40 mm; Bodice = 49 mm.
Accessory charts attach stitching to actual seams, not to a camera.
"""
import bpy
import numpy as np


def grain(ob, width):
    """Closed rings, continuous seam; 1 repeat per 40 mm at mean circumference."""
    mesh = ob.data
    co = np.array([v.co for v in mesh.vertices]).reshape(-1,width,3)
    arc = np.linalg.norm(co-np.roll(co,1,axis=1),axis=2).mean(axis=0)
    u = np.r_[0,arc[1:].cumsum(),arc.sum()]/arc.sum()
    v = np.r_[0,np.linalg.norm(np.diff(co,axis=0),axis=2).mean(axis=1).cumsum()]
    ids = np.empty(len(mesh.loops),dtype='i')
    mesh.loops.foreach_get('vertex_index',ids)
    i = ids%width
    i[(i==0) & ((np.arange(len(i))//4)%width==width-1)] = width
    if width == 432:
        steps = np.unique(np.r_[np.linspace(0,1,55),.74,.756,.79,.91,.92,.972])
        selv = (steps-.79)/.12
        # Use the seam length at trim height, not the smaller circumference near the hip.
        panel = co[(steps>=.79)&(steps<=.91)]
        edge = np.linalg.norm(panel-np.roll(panel,1,axis=1),axis=2).mean(0)
        selv_u = np.r_[0,edge[1:].cumsum(),edge.sum()]/edge.sum()
        count = (32,48,52)[len(ob.name.split(' ')[0])-1]
    else:
        selv = v/v[-1]
        selv_u = u
        count = 8 if 'Wrist' in ob.name else 10
    if ob.name.startswith(('Bias bishop','Gathered cap')):
        data = np.stack([u[i]*3,v[ids//width]/v[-1]],1)
        layer = mesh.uv_layers.new(name='Gather')
        layer.data.foreach_set('uv',data.astype('f').ravel())
    if ob.name == 'Neck | standing ribbon':
        y = np.clip(np.minimum(ids//width,24-ids//width)-2,0,1)
        layer = mesh.uv_layers.new(name='Seam')
        layer.data.foreach_set('uv',np.stack([u[i]*round(arc.sum()/.04),y],1).astype('f').ravel())
    if ' velvet.' in ob.name or ' frill.' in ob.name:
        y = ([0,0,1,1,1,1,1,0,0] if ' velvet.' in ob.name else [0]*9+[1,1,1])
        chart = np.stack([u[i]*round(arc.sum()/.04),np.array(y)[ids//width]],1)
        layer = mesh.uv_layers.new(name='Seam')
        layer.data.foreach_set('uv',chart.astype('f').ravel())
    for name, x, y in [('Warp',u*round(arc.sum()/.04),v/.04),
                       ('Selvedge',selv_u*count,selv)]:
        layer = mesh.uv_layers.new(name=name)
        layer.data.foreach_set('uv',np.stack([x[i],y[ids//width]],1).astype('f').ravel())
    if width == 432:
        serge = np.where(steps<.8,(steps-.74)/.016,(steps-.91)/.01)
        uv = mesh.uv_layers.new(name='Braid')
        uv.data.foreach_set('uv',np.stack([selv_u[i]*round(edge.sum()/.004),serge[ids//width]],1).astype('f').ravel())
        foot = 51/54 if ob.name.startswith('III ') else .972
        arc_last = np.linalg.norm(co[-1]-np.roll(co[-1],1,axis=0),axis=1)
        rim_u = np.r_[0,arc_last[1:].cumsum(),arc_last.sum()]/arc_last.sum()
        repeat = round(arc_last.sum()/(.019 if foot<.96 else .032))
        chart = np.stack([rim_u[i]*repeat,(steps[ids//width]-foot)/(1-foot)],1)
        layer = mesh.uv_layers.new(name='Hem')
        layer.data.foreach_set('uv',chart.astype('f').ravel())
        if foot<.96:
            faces = np.empty(len(mesh.polygons),dtype='i')
            mesh.polygons.foreach_get('material_index',faces)
            faces[np.repeat(steps[:-1]>=foot,width)] = 1
            mesh.polygons.foreach_set('material_index',faces)
    mesh.uv_layers.active = mesh.uv_layers['Warp']
    mesh.uv_layers.active.active_render = True


def corsage(ob):
    """Follow the seven construction panels of the fitted foundation, matching at centre front."""
    from bpy_extras.mesh_utils import mesh_linked_uv_islands
    mesh = ob.data
    mesh.uv_layers.active = mesh.uv_layers['B01.Pattern']
    ids = np.array([l.vertex_index for l in mesh.loops])
    pos = np.array([ob.matrix_world@v.co for v in mesh.vertices])[ids]
    uv = np.array([l.uv[:] for l in mesh.uv_layers.active.data])
    for n,island in enumerate(mesh_linked_uv_islands(mesh)):
        ix = np.array([j for i in island for j in mesh.polygons[i].loop_indices])
        p = pos[ix]
        q = uv[ix]
        x = q.reshape(-1,4,2)
        y = p.reshape(-1,4,3)
        rate = np.median(np.linalg.norm(y-np.roll(y,1,axis=1),axis=2)/
                         np.linalg.norm(x-np.roll(x,1,axis=1),axis=2))
        if len(island)>100:
            centre = abs(p[:,0])<.00025
            front = p[:,1].mean()<0
            if front:
                centre &= p[:,2]>1.242
            seam = q[centre]
            origin = seam[p[centre,2].argmin()]
            v = seam[p[centre,2].argmax()]-origin
            v /= np.linalg.norm(v)
            u = np.array([v[1],-v[0]])
            off = 0 if front else 16
            basis = (q-origin)@np.stack([u,v],1)*rate
            # The button stand conceals the lower join. Only match above the bib;
            # pulling the entire front onto the fold shears the bias at the shoulder.
            row = p[centre,2].argsort()
            basis[:,0] -= np.exp(-(p[:,0]/.044)**2)*np.interp(p[:,2],p[centre,2][row],basis[centre,0][row])
            # Straighten two concave underarm UV corners on the back panel (0.6 and 0.34 mm).
            if off == 16:
                basis[ids[ix]==2128,1] += .00059
                basis[ids[ix]==2129,1] += .00034
            uv[ix] = basis/.049+(off+12*(p[:,0].mean()<0),.06 if front else .19)
        else:
            uv[ix] = (q-q.mean(0))*rate/.049+(22+6*n,0)
    m = mesh.uv_layers.new(name='Bodice')
    m.data.foreach_set('uv',uv.astype('f').ravel())
    mesh.uv_layers.active = m
    m.active_render = True


def gore_chart(ob):
    """Six bias panels cut in the pleat valleys. Grain down each centre, 40 mm repeat."""
    mesh = ob.data
    width = 432
    xyz = np.array([v.co for v in mesh.vertices]).reshape(-1,width,3)
    radial = np.linalg.norm(xyz[:,:,:2]-(.001,-.024),axis=2).mean(0)
    cuts = [k-4+int(radial[k-4:k+5].argmin()) for k in range(36,width,72)]
    for e in mesh.edges:
        a,b = e.vertices
        e.use_seam = a%width in cuts and a%width==b%width
    mesh.uv_layers.active = mesh.uv_layers.new(name='Tailor')
    bpy.ops.object.select_all(action='DESELECT')
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.unwrap(method='MINIMUM_STRETCH',correct_aspect=False,iterations=20,margin=.008)
    bpy.ops.object.mode_set(mode='OBJECT')
    ids = np.array([l.vertex_index for l in mesh.loops])
    island = np.searchsorted(cuts,np.arange(len(ids))//4%width,side='right')%len(cuts)
    uv = np.array([c.uv[:] for c in mesh.uv_layers['Tailor'].data])
    press = np.empty_like(uv)
    co = xyz.reshape(-1,3)[ids]
    steps = np.unique(np.r_[np.linspace(0,1,55),.74,.756,.79,.91,.92,.972])
    for k,cut in enumerate(cuts):
        mask = island==k
        pts = uv[mask]
        rows = ids[mask]//width
        start = pts[rows==0].mean(0)
        end = pts[rows==rows.max()].mean(0)
        v = (end-start)/np.linalg.norm(end-start)
        u = np.array([v[1],-v[0]])
        x = pts.reshape(-1,4,2)
        y = co[mask].reshape(-1,4,3)
        dx = np.linalg.norm(x-np.roll(x,1,axis=1),axis=2)
        dy = np.linalg.norm(y-np.roll(y,1,axis=1),axis=2)
        rate = np.median(dy/dx)
        # Whole-repeat offsets keep the islands separate and preserve the weave.
        uv[mask] = ((pts-start)@np.stack([u,v],1))*(rate/.04)+(8+16*k,1)
        press[mask,0] = (k+((ids[mask]-cuts[k-1])%width)/((cut-cuts[k-1])%width))/6
        press[mask,1] = steps[rows]
    mesh.uv_layers['Tailor'].data.foreach_set('uv',uv.astype('f').ravel())
    if ob.name.startswith('I '):
        mesh.uv_layers.new(name='Ease').data.foreach_set('uv',press.astype('f').ravel())
    mesh.uv_layers.active = mesh.uv_layers['Warp']
    mesh.uv_layers.active.active_render = True
    ob.select_set(False)


def ribbon_uv(ob):
    """Preserve the cut of R02, compensate for resized copies at neck and waist."""
    if ob.data.users > 1:
        ob.data = ob.data.copy()
    mesh = ob.data
    ids = np.array([l.vertex_index for l in mesh.loops])
    points = np.array([ob.matrix_world@v.co for v in mesh.vertices])[ids]
    if mesh.uv_layers.active:
        chart = np.array([d.uv[:] for d in mesh.uv_layers.active.data])
    elif 'fall' in ob.name:
        chart = np.stack([ids//33, ids%33],1)
    else:
        chart = np.stack([ids//9, ids%9],1)
        chart[(chart[:,0]==0) & (np.arange(len(ids))>=47*8*4),0] = 48
    chart = chart.astype(float)
    end = np.arange(len(ids))+1
    for poly in mesh.polygons:
        end[poly.loop_start+poly.loop_total-1] = poly.loop_start
    uv = abs(chart[end]-chart)
    dist = np.linalg.norm(points[end]-points,axis=1)
    for i in [0,1]:
        q = (uv[:,i]>1e-6) & (uv[:,1-i]<1e-6) & (dist>1e-6)
        chart[:,i] *= np.median(dist[q]/uv[q,i])/.04
    if not np.isfinite(chart).all():
        raise ValueError(ob.name)
    layer = mesh.uv_layers.new(name='Warp')
    layer.data.foreach_set('uv',chart.astype('f').ravel())
    mesh.uv_layers.active = layer
    layer.active_render = True


def laid_normals(mesh, width):
    """Smooth the sampled foundation across its rows only; retain the pressed creases."""
    n = np.array([v.normal for v in mesh.vertices]).reshape(-1,width,3)
    i = np.arange(len(n))
    for _ in range(7):
        n = 2*n+n[np.maximum(i-1,0)]+n[np.minimum(i+1,len(n)-1)]
        n /= np.linalg.norm(n,axis=2)[:,:,None]
    mesh.normals_split_custom_set_from_vertices(n.reshape(-1,3).tolist())


def mount(ob):
    """T12 clasp: seven 48-point oval rings on each face, filled at the centre."""
    mesh = ob.data
    ids = np.array([l.vertex_index for l in mesh.loops])
    j,i = np.divmod(ids%(7*48),48)
    angle = i*2*np.pi/48
    r = np.array([.128,.805,1,1,1,1,1])[j]
    uv = np.stack([.5+.5*np.sin(angle)*r,.5+.5*np.cos(angle)*r],1)
    mesh.uv_layers.new(name='Foil').data.foreach_set('uv',uv.astype('f').ravel())
    # Unroll the silver inlays separately; close the final repeat at the top.
    u = i/48
    for f in mesh.polygons:
        if f.material_index == 1:
            corners = list(f.loop_indices)
            if max(i[corners])-min(i[corners])>1:
                u[corners] = np.where(i[corners]==0,1,u[corners])
        if f.material_index==0 and min(f.vertices)>=336:
            f.material_index = 3
    chart = np.stack([u*64,np.array([0,0,0,0,.55,1,1])[j]],1)
    mesh.uv_layers.new(name='Chase').data.foreach_set('uv',chart.astype('f').ravel())


def ribbon_edges(mesh, cut):
    """Same needle pitch on the wide sash and the narrow choker; mitred at an open end."""
    u,v = np.array([p.uv[:] for p in mesh.uv_layers['Warp'].data]).T
    # 40 mm along the margin, 10 mm across. A narrower rolled hem at the neckline.
    scale = np.clip(np.ptp(v)*.62,.66,1.15)
    side = np.minimum(v-v.min(),v.max()-v)
    turn = u.max()-u if cut else np.ones_like(u)
    for name,x,y in [('Pick',u,side),('Turnback',v,turn)]:
        layer = mesh.uv_layers.new(name=name)
        chart = np.stack([x,np.minimum(y*4/scale,.94)],1)
        layer.data.foreach_set('uv',chart.astype('f').ravel())
    mesh.uv_layers.active = mesh.uv_layers['Warp']


def knot_chart(ob):
    """Use the existing R02 grain: +U travels out of the knot. Loops run back on themselves."""
    mesh = ob.data
    uv = np.array([p.uv[:] for p in mesh.uv_layers['Warp'].data])
    uv = (uv-uv.min(0))/np.ptp(uv,axis=0)
    if 'hollow loop' in ob.name or 'Ribbon' in ob.name:
        # Four panels: upper/lower tie, L/R; the centre wraps and bands remain smooth.
        uv[:,1] = (2*('Ribbon' in ob.name) + ob.name.endswith('.R') + .061 + uv[:,1]*.878)/4
    else:
        uv[:] = 0
    mesh.uv_layers.new(name='Pull').data.foreach_set('uv',uv.astype('f').ravel())
    mesh.uv_layers.active = mesh.uv_layers['Warp']


def princess(ob):
    """Roll the light over the two B01 shaping seams, retaining the split and its pressed ditch."""
    mesh = ob.data
    ids = np.array([l.vertex_index for l in mesh.loops])
    points = np.array([ob.matrix_world@v.co for v in mesh.vertices])
    ends = {i for e in mesh.edges if e.use_edge_sharp for i in e.vertices}
    # Each run of 24 tagged edges is monotone in Z on this standing foundation.
    chart = np.ones((len(points),2))
    for side in (-1,1):
        chain = sorted((i for i in ends if points[i,0]*side>0),key=lambda i:points[i,2])
        p = points[chain]
        arc = np.r_[0,np.linalg.norm(np.diff(p,axis=0),axis=1).cumsum()]
        d = np.linalg.norm(points[:,None]-p[None,:], axis=2)
        idx = d.argmin(1)
        region = points[:,0]*side>0
        chart[region] = np.stack([arc[idx]/arc[-1],d.min(1)/.024],1)[region]
    layer = mesh.uv_layers.new(name='Princess')
    layer.data.foreach_set('uv',chart[ids].astype('f').ravel())
    normals = np.array([c.vector for c in mesh.corner_normals])
    center = np.array([v.normal for v in mesh.vertices])
    # Only soften the shading discontinuity. Keep the edge tags and all positions.
    for i in ends:
        normals[ids==i] = .08*normals[ids==i]+.92*center[i]
    normals /= np.linalg.norm(normals,axis=1)[:,None]
    mesh.normals_split_custom_set(normals.tolist())


def spade_chart(ob):
    """Use millimetres normal to the cut, not a fixed fraction of the tapered yoke."""
    mesh = ob.data
    back = 'Inverted' in ob.name
    width = 19 if back else 49
    face = np.array([ob.matrix_world @ v.co for v in mesh.vertices]).reshape(2,-1,width,3)
    surface = face.mean(0)
    rings = surface.shape[0]
    def arc(d,axis):
        return np.linalg.norm(d,axis=axis).cumsum(axis=0)
    # Both plies share a marked grain. The facing returns over the rim.
    grain = np.zeros((rings,width,2))
    grain[:,:,0] = surface[:,:,0]/.04
    grain[:,:,1] = (surface[:,:,2]-.39*surface[:,:,1])/.04 if not back else (surface[:,:,2]+.21*surface[:,:,1])/.04
    delta = np.diff(surface,axis=1)
    if back:
        along = np.r_[0,arc(np.diff(surface[:,0],axis=0),1)]
        across = np.c_[np.zeros(rings),np.cumsum(np.linalg.norm(delta,axis=2),1)]
        v = np.minimum(across,across[:,-1:]-across)/.012
        u = np.repeat(along[:,None],width,axis=1)/.026
    else:
        along = np.r_[0,arc(delta[0],1)]
        u = np.tile((along-along[24])/.018,(rings,1))
        tangent = np.gradient(surface,axis=1)
        tangent /= np.linalg.norm(tangent,axis=2,keepdims=True)
        normal = np.cross(np.diff(surface,axis=0),tangent[:-1])
        depth = np.vstack([np.zeros(width),arc(normal,2)])
        v = depth/.021
        top = np.r_[0,arc(delta[-1],1)]
        x = np.tile(top/.033,(rings,1))
        y = np.minimum((depth[-1]-depth)/.033,.997)
        upper = np.stack([x,y],2)
    border = np.stack([u,np.minimum(v,.999)],2)
    i = np.array([l.vertex_index for l in mesh.loops])%(rings*width)
    if not back:
        mesh.uv_layers.new(name='Topline').data.foreach_set('uv',upper.reshape(-1,2)[i].astype('f').ravel())
    for k,pts in [('Baste',border),('Warp',grain)]:
        mesh.uv_layers.new(name=k).data.foreach_set('uv',pts.reshape(-1,2)[i].astype('f').ravel())
    mesh.uv_layers['Warp'].active_render = True


def ease_under_lace(scene, side):
    """Tuck just the crest of the bishop under the embroidered layer. Basis stays T12."""
    cuff = scene.objects['Garter frill.'+side]
    sleeve = scene.objects['Bias bishop.'+side]
    def rings(ob):
        return np.array([v.co for v in ob.data.vertices]).reshape(-1,180,3)
    crest = rings(cuff)
    cloth = rings(sleeve)
    origin = crest[0].mean(0)
    radial = (crest[0]-origin)/.046
    axis = np.cross(radial[45],radial[0])
    if side == 'R':
        axis *= -1
    # Relative to the same angular chart as make.py; the top of the tulle is held
    # in the velvet band. Compress only outward peaks, then release below the braid.
    span = (crest-origin)@axis
    along = (cloth-origin)@axis
    outer = ((crest-origin)*radial).sum(2)
    radius = ((cloth-origin)*radial).sum(2)
    clearance = np.stack([np.interp(z,v,r) for z,v,r in zip(along.T,span.T,outer.T)],1)
    clearance = np.minimum(clearance,.046+np.maximum(along-.003,0)*.53)
    excess = np.maximum(radius-clearance+.00245,0)
    # Round the join into the surrounding voile and release within two centimetres.
    release = np.clip((along-span[-1])/.021,0,1)
    displacement = excess*(1-release**2*(3-2*release))
    for _ in range(3):
        displacement = .53*displacement+.235*(np.roll(displacement,1,1)+np.roll(displacement,-1,1))
    sleeve.shape_key_add(name='Basis')
    key = sleeve.shape_key_add(name='Ease | underneath elbow lace')
    points = cloth-radial*displacement[:,:,None]
    key.data.foreach_set('co',points.astype('f').ravel())
    key.value = 1
    return round(float(np.linalg.norm(points-cloth,axis=2).max()*1000),4)


def prepare(ob):
    """Assign the appropriate chart to each original pattern piece."""
    name = ob.name
    ribbon = any(key in name for key in ('Ribbon fall','Ribbon end','Bow ·','Waist ribbon','Neck | keeper'))
    if 'Foundation' in name:
        corsage(ob)
        princess(ob)
    elif 'Coquette' in name or 'Inverted' in name:
        spade_chart(ob)
    elif name == 'Placket':
        mesh = ob.data
        laid_normals(mesh,17)
        x,_,z = np.array([mesh.vertices[l.vertex_index].co for l in mesh.loops]).T
        for layer,u,v in [('Closure',.5+x/.022,(z-1.096)/.148), ('Warp',(1.244-z)/.04,x/.04)]:
            mesh.uv_layers.new(name=layer).data.foreach_set('uv',np.stack([u,v],1).astype('f').ravel())
        mesh.uv_layers['Warp'].active_render = True
    elif name.startswith('Fan pleats'):
        laid_normals(ob.data,121)
        ids = np.array([l.vertex_index for l in ob.data.loops])
        u,v = ids%121/120,ids//121/93
        phase = 5*u+.15*np.sin(np.pi*v)*np.sin(2*np.pi*u)
        for layer,x,y in [('Tucks',phase,v*5),('Warp',v*4.26,u*2.09)]:
            ob.data.uv_layers.new(name=layer).data.foreach_set('uv',np.stack([x,y],1).astype('f').ravel())
        ob.data.uv_layers['Warp'].active_render = True
    elif name=='Neck | standing ribbon':
        grain(ob,40)
    elif ribbon:
        ribbon_uv(ob)
    elif '•' in name:
        grain(ob,432)
        gore_chart(ob)
    elif name.startswith(('Gathered','Bias bishop')) or ' frill.' in name or ' velvet.' in name:
        grain(ob,180)
    if name == 'Neck | standing ribbon' or ribbon:
        ribbon_edges(ob.data,'Ribbon' in name)
        knot_chart(ob)
