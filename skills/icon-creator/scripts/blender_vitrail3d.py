"""Shared Eclat shader, light rig, leadwork and orthographic Cycles renderer."""
from pathlib import Path
import json
import math
import sys
import traceback

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
import blender_objects as b
import blender_materials as studio

scene=bpy.context.scene
studio.configure()
scene.cycles.max_bounces=6
scene.cycles.transmission_bounces=4
scene.cycles.sample_clamp_indirect=3.0
scene.cycles.use_denoising=True
scene.render.image_settings.color_depth='8'
scene.render.image_settings.compression=28
scene.cycles.use_adaptive_sampling=True
scene.cycles.adaptive_threshold=.027
scene.render.use_persistent_data=True
print('Render device',scene.cycles.device,flush=True)

def flatglass(label,polys,depth,z,bevel,material):
    data=bpy.data.curves.new(label,'CURVE')
    data.dimensions='2D'
    data.fill_mode='BOTH'
    data.resolution_u=1
    data.extrude=depth/2
    data.bevel_depth=bevel
    data.bevel_resolution=4
    for ring in polys:
        spline=data.splines.new('POLY')
        spline.points.add(len(ring)-1)
        spline.points.foreach_set('co',[k for x,y in ring for k in (x,y,0,1)])
        spline.use_cyclic_u=True
        spline.use_smooth=True
    obj=bpy.data.objects.new(label,data)
    scene.collection.objects.link(obj)
    data.materials.append(material)
    obj.location.z=z
    return obj

def filament(loops,z,r,material):
    for loop in loops:
        studio.thread([(x,y,z) for x,y in loop],r,material)

def painted(color,kind,small,glass_strength):
    amber=kind=='amber'
    glass=b.material('Mouth-blown glass',"FFFFFF" if amber else color,.11 if amber else .098,0,.62,.074)
    tree,node=b.nodes_of(glass)
    new=tree.nodes.new
    link=tree.links.new
    p=node.inputs
    p['IOR'].default_value=1.49
    p['Transmission Weight'].default_value = min(.98, (.53 if amber else .63) * glass_strength)
    if glass_strength != 1:
        p['Roughness'].default_value = max(.055, (.11 if amber else .098) + .24 * (1-glass_strength))
        p['Coat Weight'].default_value = min(.95, .62 * glass_strength)
    p['Emission Strength'].default_value=.56 if amber else .38
    coord=new('ShaderNodeTexCoord').outputs['Object']
    info=new('ShaderNodeObjectInfo')
    off=new('ShaderNodeMath')
    off.operation='MULTIPLY'
    off.inputs[1].default_value=31
    link(info.outputs['Random'],off.inputs[0])
    def noise(scale,detail,distort,vector=coord):
        tex=new('ShaderNodeTexNoise')
        tex.noise_dimensions='4D'
        link(off.outputs[0],tex.inputs['W'])
        tex.inputs['Scale'].default_value=scale
        tex.inputs['Detail'].default_value=detail
        tex.inputs['Roughness'].default_value=.56
        tex.inputs['Distortion'].default_value=distort
        link(vector,tex.inputs['Vector'])
        return tex.outputs[0]
    def mathnode(op,x,y):
        a=new('ShaderNodeMath')
        a.operation=op
        for i,k in enumerate([x,y]):
            if isinstance(k,(float,int)):a.inputs[i].default_value=k
            else:link(k,a.inputs[i])
        return a.outputs[0]
    m=new('ShaderNodeMapping')
    m.inputs['Scale'].default_value=(.95,1.36,1)
    m.inputs['Rotation'].default_value=(0,0,-.55)
    link(coord,m.inputs[0])
    streak=noise(3.65,5,1.24,m.outputs[0])
    fine=noise(11,4,.34)
    swirl=mathnode('ADD',mathnode('MULTIPLY',streak,.76),mathnode('MULTIPLY',fine,.24))
    dist=new('ShaderNodeVectorMath')
    dist.operation='LENGTH'
    link(coord,dist.inputs[0])
    factor=mathnode('ADD',swirl,mathnode('MULTIPLY',mathnode('SUBTRACT',.63,dist.outputs[1]),.095 if amber else .14))
    if glass_strength != 1:
        factor = mathnode('ADD', .5, mathnode('MULTIPLY', mathnode('SUBTRACT', factor, .5), glass_strength))
    ramp=new('ShaderNodeValToRGB')
    ramp.color_ramp.interpolation='EASE'
    elements=ramp.color_ramp.elements
    elements.remove(elements[1])
    rgb=b.rgb("FFFFFF" if amber else color)[:3]
    if small and not amber:
        rgb=[v*.53 for v in rgb]
    if amber:
        pattern=[(.22,'ECA23B'),(.38,'FFCC63'),(.48,'FFE49C'),(.56,'FFEEB0'),(.71,'FFFCDD')]
        if color=='ICE':
            pattern=[(.22,'198FFF'),(.38,'52CEFF'),(.48,'B6F1FF'),(.56,'DEFAFF'),(.71,'FFFFFF')]
        elif color=='PEARL':
            pattern=[(.22,'F5C2D9'),(.38,'FCEAF1'),(.48,'FFF8F5'),(.56,'FFFDFD'),(.71,'FFFFFF')]
        colors=[(t,b.rgb(s)[:3]) for t,s in pattern]
    else:
        colors=[]
        for t,k in [(.22,.24),(.39,.63),(.5,1.07),(.61,1.57),(.78,2.45)]:
            colors.append((t,[v*k+.009*max(0,k-1) for v in rgb]))
    for j,(t,c) in enumerate(colors):
        e=elements[0] if j==0 else elements.new(t)
        e.position=t
        e.color=(*c,1.0)
    link(factor,ramp.inputs[0])
    link(ramp.outputs[0],p['Base Color'])
    link(ramp.outputs[0],p['Emission Color'])
    # Two wavelengths of unevenness catch the studio strips at different angles.
    bump=new('ShaderNodeBump')
    bump.inputs['Strength'].default_value=(.28 if not small else .14) * glass_strength
    bump.inputs['Distance'].default_value=.043 if not amber else .027
    height=mathnode('ADD',mathnode('MULTIPLY',fine,.17),mathnode('MULTIPLY',noise(3.4,1.8,.56),.81))
    link(height,bump.inputs['Height'])
    link(bump.outputs[0],p['Normal'])
    link(bump.outputs[0],p['Coat Normal'])
    glass.diffuse_color=b.rgb("FFFFFF" if amber else color)
    return glass

def reflection(x,y,w,h,angle,energy,color):
    mat=bpy.data.materials.new('Reflected window')
    mat.use_nodes=True
    tree=mat.node_tree
    e=tree.nodes.new('ShaderNodeEmission')
    e.inputs['Color'].default_value=b.rgb(color)
    e.inputs['Strength'].default_value=energy
    tree.links.new(e.outputs[0],tree.nodes.get('Material Output').inputs[0])
    if hasattr(mat.cycles,'emission_sampling'): mat.cycles.emission_sampling='NONE'
    bpy.ops.mesh.primitive_plane_add(size=1,location=(x,y,.98))
    pane=bpy.context.object
    pane.name="Reflection card"
    pane.display_type="WIRE"
    pane.scale=(w,h,1)
    pane.rotation_euler.z=math.radians(angle)
    pane.visible_camera=pane.visible_shadow=pane.visible_diffuse=pane.visible_transmission=False
    pane.data.materials.append(mat)

def studio_lights(small, reflections):
    shine = (.22 if small else 1) * reflections
    scene.world=bpy.data.worlds.new('Studio')
    world=scene.world
    world.use_nodes=True
    bg=world.node_tree.nodes.get('Background')
    bg.inputs[0].default_value=(.58,.65,.82,1)
    bg.inputs[1].default_value=.115
    studio.softbox((-2.9,3.8,4.2),235,4.4,2.7,'FFF6E7',-26)
    studio.softbox((2.9,-1.7,3.5),76,1.35,4.1,'DBECFF',11)
    studio.softbox((-3.9,.05,.6),65,.3,3.6,'FFF7D3')
    studio.softbox((1,3.3,1),105,4,.5,'E1EEFF')
    studio.softbox((-.7,-3.3,1),36,2.8,.4,'FFE6BF')
    studio.softbox((-.87,1.08,2.8),8,2.7,.35,'F8FDFF',-30)
    reflection(-.56,.74,2.9,.26,32,3.8*shine,'EFFAFF')
    reflection(-.43,.57,2.9,.046,32,4.7*shine,'F4FAFF')
    reflection(.66,-.83,1.8,.12,26,2.8*shine,'FFEDCC')
    reflection(1.02,.08,.063,2.1,5,4.4*reflections,'CDF7FF')
    camera=bpy.data.cameras.new('Elevation')
    eye=bpy.data.objects.new('Front view',camera)
    scene.collection.objects.link(eye)
    camera.type='ORTHO'
    camera.ortho_scale=2/.952
    eye.location=(0,0,5)
    scene.camera=eye

def render(job):
    b.clear()
    settings = job['eclat']
    joints = settings['joints']
    studio_lights(job['size']<200, settings['reflections'])
    size=job['size']
    small=size<200
    scene.render.resolution_x=scene.render.resolution_y=size
    scene.cycles.samples=24 if small else 44
    data=job['pieces']
    metal=b.material('Patinated lead',job['metal'],.31,.86,.27,.15)
    bright=b.material('Solder',job['bright'],.26,.92,.35,.08)
    b.bump(metal,72,.19,2,distance=.016)
    b.bump(bright,67,.12,2,distance=.013)
    if job['base'] == 'vitrail':
        studio.rr(2,2,.48,-.04,.046,metal,.016,N=28)
        studio.border(1.961,.46,.007,.010,bright)
        studio.border(1.909,.434,.007,.006,bright)
    else:
        flatglass("Panel",[job['outline']],.05,-.036,.010,metal)
        filament([job['rim']],.012,.018,bright)
        filament([job['inner']],.012,.008,bright)
    back=studio.mat('FFF4DF',.65,glow=.67)
    cache={}
    for part in data:
        loops=part['loops']
        kind=part['kind']
        symbol=kind=='amber'
        color=part['color']
        if (kind,color) not in cache:
            cache[kind,color]=painted(color,kind,small,settings['glass'])
        material=cache[kind,color]
        bevel=.0105 if symbol else .009
        if symbol and job['name']=='Docker':bevel=.004
        flatglass('Light diffuser',loops,.002,.009,.0001,back)
        flatglass('Inlaid amber' if symbol else 'Cathedral glass',loops,.016,.029,bevel,material)
        if not small and joints > 0:
            filament(loops,.036,(.011 if symbol else .0082)*joints,bright)
        if job['base'] in ('artdeco','regalia','lily','metropolis','rosette','plume') and not symbol and joints > 0:
            filament(loops,.039,.010*joints,bright)
    dst=Path(job['out'])
    dst.parent.mkdir(exist_ok=True,parents=True)
    scene.render.filepath=str(dst)
    bpy.ops.render.render(write_still=True)

if __name__ == "__main__":
    path = Path(sys.argv[sys.argv.index("--") + 1])
    for job in json.loads(path.read_text(encoding="utf-8")):
        try:
            render(job)
            print("DONE", job["out"], flush=True)
        except Exception as exc:
            traceback.print_exc()
            print("FAILED", job["out"], job["name"], str(exc), flush=True)
