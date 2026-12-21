"""Iris | offline garment study. Open Rambler read-only, save a separate cut."""
from math import sin, cos, tau, exp, tanh, pi, atan2
import bpy
import numpy as np
import bmesh
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree

from .check_fabric import garment, read


def check_sections():
    """Horizontal sections before solidify, in 0.001 BU."""
    ob = next(o for o in bpy.context.scene.objects if o.name.startswith('I •'))
    p = np.array([ob.matrix_world @ v.co for v in ob.data.vertices]).reshape(-1,432,3)*1000
    z = np.arange(990,704,-5)
    assert np.all(np.diff(p[:,:,2],axis=0)<0)
    a = np.arange(432)*2*np.pi/432
    xy = np.array([[[np.interp(h,col[::-1,2],col[::-1,j]) for j in range(2)]
                    for col in p.transpose(1,0,2)] for h in z])
    print(p[0,:,2].min(),p[-1,:,2].max())
    assert np.all(p[0,:,2]>z.max()) and np.all(p[-1,:,2]<z.min())
    xy -= [1,-20]
    angle = np.unwrap(np.arctan2(xy[:,:,0],-xy[:,:,1]),axis=1)
    assert np.all(np.diff(angle,axis=1)>0)
    # Intersect fixed rays with the actual straight segments of each contour.
    r = []
    for theta, row in zip(angle, xy):
        j = np.searchsorted(theta, (a-theta[0])%(2*np.pi)+theta[0])%len(a)
        start = row[j-1]
        delta = row[j]-start
        r.append((start[:,0]*delta[:,1]-start[:,1]*delta[:,0]) /
                 (np.sin(a)*delta[:,1]+np.cos(a)*delta[:,0]))
    r = np.array(r)
    smooth = np.mean([np.roll(r,i,axis=1) for i in range(-12,13)],axis=0)
    for field in (r,smooth):
        d = field[4:]-field[:-4]
        rear = d[:,108:325]
        i,j = np.unravel_index(rear.argmin(),rear.shape)
        print('rear min 20',rear.min(),z[i],(j+108)*360/432,'negative', (rear<0).sum())
        print('center rear 20',d[::4,216].round(2))
    print("5 min",np.diff(r[:,108:325],axis=0).min())


def build(inputs, out):
    path = out / 'IrisT12.blend'
    if path.exists():
        raise FileExistsError(path)
    bpy.ops.wm.open_mainfile(filepath=str(inputs['r12']), use_scripts=False)
    scene = bpy.context.scene
    scene.frame_set(21)
    root = scene.collection
    old = root.children['R12 | Rambler']
    net = next(o for o in old.all_objects if o.name.startswith('12.01'))
    seat = [net.matrix_world @ v.co for v in net.data.vertices[:360]]
    for ob in list(old.all_objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    root.children.unlink(old)
    skirt = root.children['R4-A | pelvis_skirt']
    for ob in list(skirt.objects):
        if not any(s in ob.name for s in ('Socket.', 'waist stay', 'Bow', 'Ribbon end')):
            bpy.data.objects.remove(ob, do_unlink=True)
    skirt.name = 'Iris | pelvis_skirt'
    torso = root.children['R4-A | torso']
    torso.name = 'Iris | torso'


    def silk(name, hex_color, rough=.57, spec=.25, sheen=.06):
        mat = bpy.data.materials.new('Iris | '+name)
        mat.use_nodes = True
        rgba = (*[((x/255+.055)/1.055)**2.4 for x in bytes.fromhex(hex_color)], 1)
        mat.diffuse_color = rgba
        bs = mat.node_tree.nodes['Principled BSDF']
        for key, val in [('Base Color', rgba), ('Roughness', rough),
                         ('Specular IOR Level', spec), ('Sheen Weight', sheen)]:
            bs.inputs[key].default_value = val
        return mat


    ground = silk('Midnight | faille', '292332')
    shadow = silk('Ink | underfold', '191521', .65, .14)
    petal = silk('Hellebore | silk', '443545', .5, .28)
    cord = silk('Thorn | rolled edge', '201a27', .43, .33)
    gleam = silk('Pewter rose | picot', '866471', .41, .37)
    ribbon = silk('Viola | duchesse', '392437', .39, .3)
    pearl = silk('Pearl', 'e6c6ba', .28, .45)


    def mesh(owner, name, verts, faces, mats, ids, gauge=0):
        data = bpy.data.meshes.new(name)
        data.from_pydata(verts, [], faces)
        for mat in mats:
            data.materials.append(mat)
        data.polygons.foreach_set('material_index', np.array(ids, dtype=np.int32))
        data.polygons.foreach_set('use_smooth', np.ones(len(faces), dtype=bool))
        data.update()
        ob = bpy.data.objects.new(name, data)
        owner.objects.link(ob)
        if gauge:
            mod = ob.modifiers.new('Turned cloth', 'SOLIDIFY')
            mod.thickness = gauge
            mod.offset = -1
        return ob


    def loom(owner, name, point, steps, n, mats, band, gauge=.0013, reverse=False):
        verts, faces, ids = [], [], []
        for j, u in enumerate(steps):
            for i in range(n):
                verts.append(point(tau*i/n, u))
                if j:
                    a = (j-1)*n+i
                    b = (j-1)*n+(i+1)%n
                    face = (a, a+n, b+n, b)
                    faces.append(face[::-1] if reverse else face)
                    ids.append(band((steps[j-1]+u)*.5))
        return mesh(owner, name, verts, faces, mats, ids, gauge)


    def ease(t):
        t = min(1, max(0, t))
        return t*t*(3-2*t)


    def fall(a, t, k=0):
        # Common warp coordinate; two tucked flounces hung under the first.
        back = .5-.5*cos(a)
        start = 1.052-.021*max(cos(a), 0)**10*(1-ease(t/.21))
        drop = .362+.090*back**1.45
        phase = 18*a+.46*sin(5*a+.5)+.27*sin(7*a)+.14*t*sin(4*a+.6)
        fold = .78*tanh(2.4*cos(phase+.22*sin(phase)))+.22*cos(phase)
        ripple = sin(37*a+.6*sin(8*a)+k*1.8+.28*t)
        tip = (.288, .354, .423)[k]
        rise = (-.028, .188, .258)[k]
        u = (t-rise)/(tip-rise)
        fillet = ease((u-.52)*2.1)
        pleat = (.002+.019*ease(t/.149))*fold
        pleat += (.002*ease(t/.12)+.007*fillet)*ripple
        pleat += .004*t*sin(7*a+2*t)
        hem = (.003*sin(6*a+.8)+.002*cos(phase)+.002*ripple)*ease(t/.22)
        z = start-drop*t/.288+hem
        flare = .056*back**2*(t/.423)**2+.148*t/.288+.022*(1-exp(-t*23))-.020*k+.013*fillet
        yoke = .026*(1-exp(-t*52))*exp(-(t/.29)**2)*ease(-cos(a)*2)
        x = .001+(.138+flare+pleat)*sin(a)
        y = yoke-.031+.010*ease(t/.34)-(.122+.83*flare+pleat)*cos(a)
        # Let folded valleys follow the pitch of the cut, not a horizontal plane.
        z += .47*pleat*cos(a)*ease(t/.30)*ease(back*2.4)*(1-ease((back-.78)/.22))
        if k:
            if u < .38:
                seam = Vector(fall(a, t, k-1))
                seam += Vector((-.002*sin(a), .002*cos(a), 0))
                return seam.lerp(Vector((x,y,z)), ease(u/.38))
            return x, y, z
        i = (180+360*a/tau)%360
        edge = seat[int(i)].lerp(seat[(int(i)+1)%360], i%1)
        if t < .086:
            if t < 0:
                q = -t/.028
                edge.x *= 1-.094*q
                edge.y = -.03+(edge.y+.03)*(1-.093*q)
                edge.z -= t
                return edge
            edge.y += .019*ease(t/.026)*max(0,-cos(a)*2)**.5
            edge.z -= drop*t/.288
            return edge.lerp(Vector((x, y, z)), ease(t/.055))
        return x, y, z


    for k, label in enumerate(('I • pressed sunray', 'II • tucked cascade', 'III • petal hem')):
        start = (-.028, .188, .258)[k]
        end = (.288, .354, .423)[k]
        cuts = [.74,.756,.79,.91,.92,.972]
        steps = sorted(set(list(np.linspace(0, 1, 55))+cuts))
        loom(skirt, label, lambda a, u: fall(a, start+u*(end-start), k),
             steps, 432, [ground if k==0 else shadow if k==1 else petal, cord, gleam, ribbon],
             lambda u: 2 if .74<u<.756 or (k==0 and .91<u<.92) else 3 if .79<u<.91 else 1 if u>.972 else 0)


    # Reduce the inherited court collar to a small bow and narrow button placket.
    pivot = Matrix.Translation((0,-.070,1.360)) @ Matrix.Rotation(.31,4,'X') @ Matrix.Translation((0,.128,-1.315))
    for ob in list(torso.objects):
        if any(s in ob.name for s in ('Bertha','LaceFall','Stomacher','Ribbon stays','Stay facings')):
            bpy.data.objects.remove(ob, do_unlink=True)
        elif 'garnet' in ob.name:
            ob.matrix_world = Matrix.Translation((-.00052,.09670,1.267572)) @ Matrix.Rotation(.31,4,'X')


    def front(owner, tag, y, z, scale):
        for ob in list(skirt.objects):
            if not ob.name.startswith('pelvis_skirt') or not ('Bow' in ob.name or 'Ribbon end' in ob.name):
                continue
            if tag == 'Neck' and 'Ribbon end' in ob.name:
                continue
            piece = ob.copy()
            piece.data = ob.data.copy()
            piece.name = tag+' | '+ob.name.split('R02.')[1]
            owner.objects.link(piece)
            piece.matrix_world = Matrix.Translation((0,y,z)) @ Matrix.Diagonal((scale,-scale,scale,1)) @ Matrix.Translation((0,-.09,-1.09)) @ ob.matrix_world
            for slot in piece.material_slots:
                slot.material = ribbon


    front(torso,'Neck',-.128,1.315,.46)
    for piece in torso.objects:
        if piece.name.startswith('Neck'):
            piece.matrix_world = pivot @ piece.matrix_world
    front(skirt,'Waist',-.159,1.062,.54)
    for ob in skirt.objects:
        if ob.name.startswith('pelvis_skirt') and 'Ribbon end' in ob.name:
            inv = ob.matrix_world.inverted()
            for v in ob.data.vertices:
                p = ob.matrix_world @ v.co
                p.y += .045*ease((1.073-p.z)/.070)
                v.co = inv@p

    bpy.context.view_layer.update()
    deps = bpy.context.evaluated_depsgraph_get()
    bodice = next(o for o in torso.objects if 'Foundation' in o.name)
    sun = next(o for o in skirt.objects if 'sunray' in o.name)


    def surface(ob):
        obj = ob.evaluated_get(deps)
        tree = BVHTree.FromPolygons([obj.matrix_world@v.co for v in obj.data.vertices],
                                   [p.vertices[:] for p in obj.data.polygons])
        def at(x,z):
            p = tree.ray_cast((x,-.7,z),(0,1,0))[0]
            return p.y if p else None
        return at


    chest, lap = surface(bodice), surface(sun)
    for ob in skirt.objects:
        if ob.name.startswith('Waist | Ribbon'):
            inv = ob.matrix_world.inverted()
            for v in ob.data.vertices:
                p = ob.matrix_world @ v.co
                p.y -= .021*ease((1.062-p.z)/.117)
                y = lap(p.x,p.z)
                if y is not None:
                    p.y = min(p.y,y-.005)
                v.co = inv@p


    # Bias-cut falls: one continuous sweep from the centre wrap to the bust.
    for sign, side, length in ((1,'L',.083),(-1,'R',.087)):
        verts, faces = [], []
        for j in range(81):
            t = j/80
            for i in range(33):
                u = i/16-1
                d = t*(length-.008*u*t-.003*t*cos(pi*u))
                x = .005+.049*t**1.3+(.005+.016*ease(t/.78))*u
                y = -.077-.76*d-2.4*d*d
                y += (.001+.002*t)*sin(5*u+2*t)+.003*u*t
                verts.append((sign*x,y,1.355-d))
                if i and j:
                    k = len(verts)-1
                    faces.append((k-34,k-1,k,k-33)[::sign])
        mesh(torso,'Neck | Ribbon fall.'+side,verts,faces,[ribbon],[0]*len(faces),.001)


    def piping(name, coords, mat, width):
        path = bpy.data.curves.new(name, 'CURVE')
        path.dimensions = '3D'
        path.bevel_depth = width
        path.bevel_resolution = 3
        path.use_fill_caps = True
        spline = path.splines.new('POLY')
        spline.points.add(len(coords)-1)
        for pt, (x,z) in zip(spline.points, coords):
            pt.co = (x,chest(x,z)-.001,z,1)
        path.materials.append(mat)
        torso.objects.link(bpy.data.objects.new(name,path))



    def damask():
        # One seamless repeat, woven as two alternating sprigs within an ogee.
        n = 512
        y, x = (np.indices((n,n))+.5)/n
        def repeat(t):
            return (t+.5)%1-.5

        def leaf(u,v,w,h):
            return np.clip((1-(u/w)**2-(v/h)**2)*6,0,1)

        arc = abs(repeat(x))-.25+.25*np.cos(tau*y)
        pattern = .58*np.exp(-(arc/.019)**2)+.32*np.exp(-((arc-.043)/.011)**2)
        for offset in (0,.5):
            u, v = abs(repeat(x-offset)),repeat(y-offset-.5)
            pattern += .83*leaf(u,v-.104,.039,.099)
            pattern += .72*leaf(u-.070-.64*(v-.03),v-.03,.042,.090)
            pattern += .85*leaf(u-.064+.5*(v+.080),v+.080,.031,.065)
            pattern += leaf(u,v+.153,.024,.034)
            pattern += .88*leaf(u-.18,v+.022,.017,.024)
        weave = np.sin(tau*(64*x+88*y)) * np.cos(tau*(64*x-88*y))
        img = bpy.data.images.new('Iris | silk repeat',width=n,height=n)
        img.colorspace_settings.name = 'Non-Color'
        values = .09+.085*weave+.76*np.clip(pattern,0,1)
        img.pixels.foreach_set(np.stack([values]*3+[np.ones_like(x)],axis=-1).astype('f').ravel())
        img.pack()
        mat = silk('Night garden | figured satin','362936',.52,.27,.083)
        tree = mat.node_tree
        nodes = tree.nodes
        tex = nodes.new('ShaderNodeTexImage')
        tex.image = img
        tex.location = (-900,240)
        mix = nodes.new('ShaderNodeMixRGB')
        mix.location = (-620,400)
        mix.inputs[1].default_value = (.018,.012,.024,1)
        mix.inputs[2].default_value = (.081,.050,.074,1)
        bump = nodes.new('ShaderNodeBump')
        bump.location = (-600,-40)
        bump.inputs['Distance'].default_value = .00032
        bump.inputs['Strength'].default_value = .42
        bs = nodes['Principled BSDF']
        for node, key in ((mix,0),(bump,'Height')):
            tree.links.new(tex.outputs[0],node.inputs[key])
        tree.links.new(mix.outputs[0],bs.inputs['Base Color'])
        tree.links.new(bump.outputs[0],bs.inputs['Normal'])
        return mat


    cloth = bodice.data
    bodice.material_slots[0].link = 'DATA'
    cloth.materials[0] = damask()
    uv = cloth.uv_layers.new(name='Iris grain')
    cloth.uv_layers.active = uv
    uv.active_render = True
    for face in cloth.polygons:
        points = [bodice.matrix_world@cloth.vertices[i].co for i in face.vertices]
        angles = [atan2(p.x,-p.y-.026)/tau for p in points]
        for i, t, p in zip(face.loop_indices,angles,points):
            if max(angles)-min(angles)>.5 and t<0:
                t += 1
            radius = (p.x**2+(p.y+.026)**2)**.5
            roll = ease((p.z-1.26)/.085)*(.171-radius)*.86
            uv.data[i].uv = (18*t, (p.z+roll-1.15)/.066)


    def bib(sign, side):
        # Shallow fan tucks press flat beneath the turned edges.
        verts, faces, ids = [], [], []
        nx = 120
        for row, t in enumerate(np.linspace(0,1,94)):
            for col, u in enumerate(np.linspace(0,1,nx+1)):
                z = 1.099+.151*t
                for _ in range(4):
                    span = .065+.039*ease((z-1.099)/.152)
                    x = .011+u*(span-.011)
                    z = 1.099+t*(.145+.016*sin(pi*x/.119))
                wave = 5*u+.15*sin(pi*t)*sin(tau*u)
                relief = (.5-.5*cos(tau*wave))**2
                y = chest(x*sign,z)-.0011-.0031*relief*sin(pi*t)**.55
                verts.append((x*sign,y,z))
                if row and col:
                    i = len(verts)-1
                    quad = (i-nx-2,i-nx-1,i,i-1)
                    faces.append(quad if sign>0 else quad[::-1])
                    ids.append(int(col%24 in (0,1,2)))
        mesh(torso,'Fan pleats.'+side,verts,faces,[satin,petal],ids)


    satin = silk('Orchid | pressed satin','362735',.46,.295,.07)
    for sign, side in [(-1,'R'),(1,'L')]:
        bib(sign,side)


    def bind_edges():
        # Follow the actual R12 neck and two armscyes; leave the waist to the sash.
        bm = bmesh.new()
        bm.from_mesh(cloth)
        edges = {e for e in bm.edges if e.is_boundary}
        while edges:
            edge = min(edges,key=lambda e:e.index)
            edges.remove(edge)
            first, v = edge.verts
            loop = [first]
            while v != first:
                loop.append(v)
                edge = next(e for e in v.link_edges if e in edges)
                edges.remove(edge)
                v = edge.other_vert(v)
            if max((bodice.matrix_world@v.co).z for v in loop)<1.11:
                continue
            if max(abs((bodice.matrix_world@v.co).x) for v in loop)<.1:
                # A standing ribbon sewn into the neckline; the clasp pinches its low point.
                verts, faces, ids = [], [], []
                n = len(loop)
                for j in range(25):
                    u = j/24
                    for i,v in enumerate(loop):
                        b = bodice.matrix_world@v.co
                        d = Vector((b.x,b.y-.023,0)).normalized()
                        top = Vector((.056*d.x,.023+.065*d.y,1.391-.022*max(0,-d.y)**4))
                        verts.append(b.lerp(top,u)+d*(.002*sin(pi*u)**2))
                        if j:
                            k = j*n+i
                            h = j*n+(i+1)%n
                            faces.append((k-n,h-n,h,k))
                            ids.append(1 if j in (3,22) else 2 if 6<=j<=19 else 0)
                mesh(torso,'Neck | standing ribbon',verts,faces,[ribbon,gleam,satin],ids,.003)
            for r, mat, lift in [(.0043,ribbon,0),(.0012,gleam,.004)]:
                curve = bpy.data.curves.new('Silk binding','CURVE')
                curve.dimensions = '3D'
                curve.bevel_depth = r
                curve.bevel_resolution = 3
                sp = curve.splines.new('BEZIER')
                sp.bezier_points.add(len(loop)-1)
                for pt,v in zip(sp.bezier_points,loop):
                    pt.co = bodice.matrix_world@v.co+lift*v.normal
                    pt.handle_left_type = pt.handle_right_type = 'AUTO'
                sp.use_cyclic_u = True
                curve.materials.append(mat)
                torso.objects.link(bpy.data.objects.new('Silk binding',curve))
        bm.free()


    bind_edges()

    bpy.ops.mesh.primitive_cylinder_add(vertices=40,radius=.0035,depth=.026,
                                       location=(0,-.094,1.352),rotation=(pi/2+.31,0,0))
    pin = bpy.context.object
    pin.name = 'Neck | brooch post'
    pin.data.materials.append(cord)
    root.objects.unlink(pin)
    torso.objects.link(pin)

    # Back plate spans the hollow bezel, below the polished face.
    bpy.ops.mesh.primitive_uv_sphere_add(segments=48,ring_count=24,radius=1,
                                        location=(0,-.098,1.351),rotation=(.31,0,0))
    plate = bpy.context.object
    plate.scale = (.012,.003,.014)
    plate.name = 'Neck | bezel liner'
    plate.data.materials.append(cord)
    root.objects.unlink(plate)
    torso.objects.link(plate)

    # Folded velvet keeper bridges the standing collar and the centre wrap.
    verts, faces = [], []
    for i in range(48):
        a = tau*i/48
        for j in range(9):
            x = (j-4)*.0021
            verts.append((x,-.063+.017*cos(a),1.356+.012*sin(a)))
            if j:
                k = i*9+j
                h = ((i+1)%48)*9+j
                faces.append((k-1,h-1,h,k))
    mesh(torso,'Neck | keeper',verts,faces,[ribbon],[0]*len(faces),.002)

    for sign, side in [(-1,'R'),(1,'L')]:
        for width, material, offset in [(.004, ribbon,0),(.0013,gleam,.004)]:
            piping('Princess seam.'+side,[(sign*(.065+.039*ease(t)+offset),1.099+.152*t)
                                          for t in np.linspace(0,1,80)],material,width)
        piping('Centre fold.'+side,[(sign*.011,z) for z in np.linspace(1.098,1.25,60)],cord,.002)
    for j in range(2):
        piping('Sweetheart',[(x,1.244+.016*sin(pi*abs(x)/.119)-.008*j+.0016*cos(270*x)*j)
                             for x in np.linspace(-.107,.107,181)],
               ribbon if not j else gleam,.005 if not j else .0015)

    # Velvet placket with a folded central ridge beneath the buttons.
    verts, quads = [], []
    for j,z in enumerate(np.linspace(1.096,1.244,70)):
        for i,x in enumerate(np.linspace(-.011,.011,17)):
            verts.append((x,chest(x,z)-.001-.00045*cos(pi*x/.011),z))
            if i and j:
                p = len(verts)-1
                quads.append((p-18,p-17,p,p-1))
    mesh(torso,'Placket',verts,quads,[cord],[0]*len(quads))
    for z in (1.128,1.162,1.196,1.23):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=24,ring_count=12,radius=.0048,
                                             location=(0,chest(0,z)-.004,z))
        pin=bpy.context.object
        pin.name='Pearl button'
        pin.data.materials.append(pearl)
        root.objects.unlink(pin)
        torso.objects.link(pin)

    del scene['assembly_sha256']
    scene['study'] = 'Iris | static tailoring, no hair simulation'


    # Oblique sections sampled from Body C, not a cylinder around world Z.
    axis = Vector((.49, -.21, -.846)).normalized()
    outer = Vector((.846, 0, .49)).normalized()
    rear = outer.cross(axis)


    def section(a, u, radius, bias=0):
        depth = (.004+.025*ease(u/.22) - .029*ease((u-.208)/.16)
                 - .013*ease((u-.375)/.048))
        p = Vector((.18, .03, 1.30)) + axis*u
        p += outer*(.003+bias+radius*cos(a)) + rear*(depth+radius*sin(a))
        p.x *= hand
        return p


    def headseam(a):
        return .071-.032*cos(a)


    def puff(a, t):
        h = sin(pi*t)**.63
        pleat = 10*a+.84*sin(3*a+.27)+.7*sin(5*t+2*a)+.64*t
        fold = .008*cos(pleat)+.003*sin(17*a+sin(3*a)+4*t)*t-.002*cos(2*pleat)+.002*sin(5*a-3*t)
        r = .042+.015*h*(.99-.13*t)+fold*.54*h**.64
        u = headseam(a)*(1-t)+.154*t+.005*sin(4*a+.6)*h
        return section(a, u, r, .002*(1-t)+.004*h)


    def bishop(a, t):
        # Bias-cut folds fan diagonally out of the elbow, then gather at the wrist.
        h = sin(pi*t)**.62
        grain = 8*a+1.06*sin(3*a-.8)+2.1*t+.6*sin(7*t+a)
        rosette = 13*a+sin(4*a+.3)+3.1*t
        lift = ease((t-.56)*2.8)
        pinch = .007*cos(grain)-.0027*cos(grain*2)
        pinch += .0045*lift*sin(rosette)+.004*sin(4*a-4*t)
        # Compression chevrons migrate around the forearm instead of stacked rings.
        for centre, shift, slope in [(.24, .4, .104),(.68,2.5,.108),(.86,-.5,.068)]:
            d = (t-centre-slope*cos(a+shift))/.043
            pinch += .0027*(exp(-(d+.95)**2)-exp(-d*d))*(.55+.45*cos(2*a+shift))
        pinch += .004*sin(16*a+2*cos(3*a)+6*t)*ease((t-.71)*5)
        r = .042-.014*t+h*(.014+.063*t*t)+pinch*h**.68
        u = .154+.213*t+.008*h*sin(3*a+3*t)+.011*lift*h*cos(grain)
        return section(a, u, r, -.014*h*t)


    def flare(a, t, wrist):
        wave = sin((12 if wrist else 15)*a+.6*cos(5*a)+.35*t)
        r = (.032 if wrist else .046)+t*((.027 if wrist else .010)+.005*wave)
        u = (.38 if wrist else .159)+t*((.047 if wrist else .026)+.004*wave+.005*cos(6*a))
        return section(a, u, r)


    for hand, side in [(1,'L'), (-1,'R')]:
        sleeve = bpy.data.collections.new('Iris | sleeve.'+side)
        root.children.link(sleeve)

        def sew(title, func, steps, fabrics, stripe):
            return loom(sleeve, title+'.'+side, func, steps, 180, fabrics, stripe,
                        .001, hand<0)

        sew('Gathered cap', puff, np.linspace(0,1,51), [ground], lambda t: 0)
        sew('Bias bishop', bishop, np.linspace(0,1,71), [ground], lambda t: 0)
        for wrist, title, height, radius, bias in [
                (False,'Garter',.154,.046,0), (True,'Wrist',.374,.032,0),
                (False,'Top',.071,.046,.002)]:
            def binding(a,t):
                u = height+.018*(t-.5)
                if title == 'Top':
                    u += headseam(a)-height
                # Turn the inside rim back to the gathered cloth under the velvet.
                turn = .004*(1-ease(t/.08)) if wrist else .004*ease((t-.92)/.08) if title=='Top' else 0
                return section(a,u,radius+.0015*sin(pi*t)-turn,bias)

            sew(title+' velvet',binding,[0,.08,.16,.22,.5,.78,.84,.92,1],
                [cord,ribbon,gleam], lambda t: 2 if .08<min(t,1-t)<.16 else 0 if min(t,1-t)<.22 else 1)
            if title != 'Top':
                bm = bmesh.new()
                for i in range(12):
                    centre = section(tau*i/12,height,radius+.003,bias)
                    bmesh.ops.create_uvsphere(bm,u_segments=16,v_segments=10,
                                              radius=.0027,matrix=Matrix.Translation(centre))
                data = bpy.data.meshes.new(title+' pearls.'+side)
                bm.to_mesh(data)
                bm.free()
                data.materials.append(pearl)
                data.polygons.foreach_set('use_smooth',np.ones(len(data.polygons),dtype=bool))
                sleeve.objects.link(bpy.data.objects.new(data.name,data))

                sew(title+' frill',lambda a,t: flare(a,t,wrist),
                    [0,.1,.2,.3,.4,.5,.6,.7,.8,.85,.92,1],
                    [ground,cord,gleam],lambda t: 2 if .8<t<.85 else 1 if t>.92 else 0)

    bpy.ops.outliner.orphans_purge(do_recursive=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(path), compress=True)
    garment(read(path), False)
    check_sections()
