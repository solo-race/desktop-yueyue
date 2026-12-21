"""Dress Iris T12 in Nocturne using its panels, anchors and ribbon charts."""
import bpy
import numpy as np

from .. import studio, check_fabric
from materials.recipe import Library
from . import charts, finish


def dress(scene):
    """Match T12's panel names and original face slots to the new surfaces."""
    library = Library("Iris")
    fabric = library.fabric
    base = fabric('twill', name='Serge', uv='Tailor', finish=finish.waist)
    under = fabric('broadcloth', name='Petticoat', uv='Tailor')
    hem = fabric('lawn', name='Lavender lawn', uv='Tailor')
    sleeve = fabric('georgette', name='Georgette', uv=None, gather='Gather')
    frill = fabric('organza', name='Organza', uv=None)
    velvet = fabric('velvet', name='Velvet', uv=None)
    plush = fabric('velvet_band', name='Velvet ribbon', uv=None)
    border = fabric('flower_band', name='Woven garland', uv=None)
    silk = fabric('duchesse', name='Plum duchesse', uv=None, finish=finish.bow)
    binding = fabric('corded_silk', name='Corded silk')
    soutache = fabric('soutache', name='Silk soutache')
    tuck = fabric('tucked_silk', name='Tucked silk', uv=None)
    panel = fabric('dense_velvet', name='Velvet placket', uv=None, finish=finish.placket)
    bib = fabric('faille', name='Pointed faille', uv=None, finish=finish.yoke)
    pleat = fabric('satin', name='Inverted box', uv=None, finish=finish.pleat)
    edge = fabric('piping', name='Smoked piping')
    thread = fabric('floss', name='Rose floss')
    trim = fabric('picot', name='Picot braid', uv=None)
    stitch = fabric('backstitch', name='Backstitch', uv=None)

    old = bpy.data.materials['Iris | Night garden | figured satin']
    pattern = next(n.image for n in old.node_tree.nodes if n.type == 'TEX_IMAGE')
    w, h = pattern.size
    raw = np.array(pattern.pixels[:]).reshape(h, w, 4)[:, :, 0]
    jac = library.jacquard(raw, uv='Bodice', seam='Princess', tile_name='Reversing iris satin')
    pearl = library.notion('pearl', name='Seed pearl')
    stone = library.notion('cabochon', name='Cabochon')
    metal = library.notion('silver', name='Aged silver')
    chased = library.notion('beaded_silver', name='Chased silver')
    foil = library.notion('foil', name='Foiled back')
    valance = fabric('bobbin_lace', name='Bobbin lace', uv=None)
    fold = fabric('turned_hem', name='Turned hem', uv=None)
    lining = fabric('lining', name='Lining', uv='Tailor')
    facing = fabric('batiste', name='Batiste', uv='Tailor')
    reverse = fabric('satin_reverse', name='Damson reverse')
    void = library.open_reverse()

    for ob in scene.objects:
        name = ob.name
        charts.prepare(ob)
        for slot in ob.material_slots:
            label = slot.name
            if 'Bow ·' in name or 'Ribbon end' in name:
                label = ob.data.materials[slot.slot_index].name
            if 'Coquette' in name or 'Inverted' in name:
                slot.material = bib if 'Coquette' in name else pleat
            elif name == 'Placket':
                slot.material = panel
            elif name.startswith('Fan pleats'):
                slot.material = tuck
            elif name == 'Neck | standing ribbon':
                slot.material = (silk,stitch,velvet)[slot.slot_index]
            elif name.startswith('Centre fold'):
                slot.material = binding
            elif ob.type == 'MESH' and ob.data.uv_layers.get('Pick') and slot.slot_index == 2 and name!='Neck | standing ribbon':
                slot.material = silk
            elif 'Pearl' in label:
                ob.data.polygons.foreach_set('use_smooth',np.ones(len(ob.data.polygons),dtype=bool))
                slot.material = pearl
            elif 'silver · bead' in label or 'brooch' in name or 'bezel' in name:
                slot.material = metal
            elif 'Ox-blood' in label:
                slot.material = stone
            elif 'picot-edged' in label or 'cinch' in label:
                slot.material = binding if ob.type=='CURVE' else silk
            elif 'turned face' in label:
                slot.material = reverse
            elif any(key in label for key in ('running stitch','Pewter','Heather')):
                slot.material = trim if '•' in name else stitch if ' velvet.' in name or ' frill.' in name else thread
            elif 'piping' in label or 'woven binding' in label or 'seam' in label:
                slot.material = edge
            elif 'faille' in label and 'Midnight' in label:
                slot.material = base if '•' in name else frill if 'frill' in name else sleeve
            elif 'duchesse' in label:
                if '•' in name:
                    slot.material = plush if name.startswith('II •') else border
                elif 'velvet' in name:
                    slot.material = velvet
                else:
                    slot.material = binding if ob.type == 'CURVE' else silk
            elif 'Hellebore' in label:
                slot.material = hem if '•' in name else bib
            elif 'underfold' in label:
                slot.material = under
            elif 'Night garden' in label:
                slot.material = jac
            elif 'Orchid' in label or 'Night iris' in label:
                slot.material = bib
            elif 'rolled edge' in label:
                slot.material = edge
        if ob.type == 'CURVE' and ob.material_slots[0].material in (binding,thread):
            twist = ob.material_slots[0].material == thread
            if twist:
                ob.material_slots[0].material = soutache
            length = ob.data.splines[0].calc_length()
            ob['Iris_repeat'] = [float(round(length/(.008 if twist else .0129))),1. if twist else 2.,1.]
        if 'garnet' in name:
            ob.material_slots[1].material = chased
            ob.material_slots[2].material = metal
            ob.data.materials.append(foil)
            charts.mount(ob)
        if '•' in name:
            openwork = name.startswith('III ')
            ob.data.materials[1] = valance if openwork else fold
            ob.modifiers['Turned cloth'].material_offset = 4
            ob.modifiers['Turned cloth'].material_offset_rim = 4
            # Keep the face of the last flounce and its batiste underskirt translucent;
            # the near-opaque backing of the woven trims should still read from behind.
            for m in (facing if openwork else lining,void if openwork else fold,lining,lining):
                ob.data.materials.append(m)
        if ' frill.' in name:
            # Do not double the net across the 1 mm backing shell; retain the actual facing on the hem.
            ob.modifiers['Turned cloth'].material_offset = 3
            for m in (void,edge,stitch):
                ob.data.materials.append(m)
        if name.startswith(('Gathered cap','Bias bishop')):
            ob.modifiers['Turned cloth'].material_offset = 1
            ob.data.materials.append(void)


def tailor(scene):
    scene.frame_set(21)
    dress(scene)
    tucks = {side: charts.ease_under_lace(scene, side) for side in ('L', 'R')}

    # Mesh/curve data are single-user here. Remove the inherited R12 fallback materials
    # beneath object overrides, so taking just a mesh into another scene keeps its fabric.
    for ob in scene.objects:
        for slot in ob.material_slots:
            if not slot.name.startswith('Iris / '):
                raise ValueError((ob.name, slot.name))
            material = slot.material
            slot.link = 'OBJECT'
            slot.material = None
            slot.link = 'DATA'
            slot.material = material
    bpy.ops.outliner.orphans_purge(do_recursive=True)

    studio.setup(scene, fitting=False)
    return {
        "pose_frame": scene.frame_current,
        "elbow_tuck_max_mm": tucks,
        "surfaces": sorted(m.name for m in bpy.data.materials),
        "packed_maps": sorted(i.name for i in bpy.data.images if i.packed_file),
    }


def build(inputs, out):
    target = out / 'IrisNocturne.blend'
    if target.exists():
        raise FileExistsError(target)
    t12 = inputs['t12']
    bpy.ops.wm.open_mainfile(filepath=str(t12), use_scripts=False)
    details = tailor(bpy.context.scene)
    print('Elbow tucks (mm):', details['elbow_tuck_max_mm'])
    bpy.ops.wm.save_as_mainfile(filepath=str(target), compress=True)
    check_fabric.verify(t12, target)
