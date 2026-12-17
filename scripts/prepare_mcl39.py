"""Run with Blender 5.2 --background --factory-startup --python ... -- source.glb output.glb.

Prepare shunqi's CC BY 4.0 McLaren concept for the offline replay renderer.
Only the verified source layout is supported. See docs/race-theatre.md.
"""
import hashlib
import sys
from pathlib import Path


def main(source, dest):
    import bpy
    import bmesh
    from mathutils import Matrix

    if hashlib.sha256(source.read_bytes()).hexdigest() != '51485dc78941018ff6ee9211aed3e609a70513615c12762835d43271e81abf19':
        raise ValueError('Expected the original shunqi MCL39 GLB')
    if source.resolve() == dest.resolve() or dest.exists():
        raise ValueError('Choose a fresh output file')
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(source))
    bpy.ops.object.select_all(action='DESELECT')
    meshes = [obj for obj in bpy.context.scene.objects if obj.type == 'MESH']
    # Convert author coordinates to Y-up, -Z forward on glTF export, with
    # the axle midpoint over the replay position and tyre contact at zero.
    align = Matrix.Translation((0, .318, .543)) @ Matrix.Diagonal((-1, -1, 1, 1))
    for obj in meshes:
        transform = align @ obj.matrix_world
        obj.parent = None
        obj.matrix_world = Matrix.Identity(4)
        obj.data.transform(transform)
        mat = obj.active_material.name
        # Hidden fasteners alone account for almost a third of the source.
        if mat.startswith('wheel_screw') or mat == 'wheel_nut':
            continue
        obj.name = mat
        ratio = {'main_body': .48, 'halo': .7, 'mirror': .08, 'suspensions': .19,
                 'front_tire': .3, 'rear_tire': .3, 'cam_tbone_misc': .36}.get(mat, .24)
        modifier = obj.modifiers.new('Replay detail', 'DECIMATE')
        modifier.ratio = ratio
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.modifier_apply(modifier=modifier.name)
        if mat not in ('front_tire', 'rear_tire', 'wheel_rim', 'front_wheel_cover',
                       'rear_wheel_cover', 'front_wheel_windlet'):
            obj.select_set(True)
            continue
        front = obj.data.vertices[0].co.y > 0
        for sign in (-1, 1):
            bm = bmesh.new()
            bm.from_mesh(obj.data)
            bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.co.x*sign < 0], context='VERTS')
            if not bm.faces:
                raise ValueError('Unexpected wheel topology')
            name = ('front' if front else 'rear') + ('Left' if sign < 0 else 'Right')
            part = bpy.data.meshes.new(name)
            bm.to_mesh(part)
            bm.free()
            part.materials.append(obj.active_material)
            child = bpy.data.objects.new(name + '_' + mat, part)
            bpy.context.collection.objects.link(child)
            child.select_set(True)

    for mat in bpy.data.materials:
        if not mat.node_tree:
            continue
        for node in mat.node_tree.nodes:
            if node.type != 'TEX_IMAGE' or not node.image:
                continue
            img = node.image
            limit = 2048 if mat.name == 'main_body' else 1024 if mat.name in (
                'halo', 'rear_wing', 'front_tire', 'front_wing', 'headrest') else 512
            if img.colorspace_settings.name != 'sRGB':
                limit = min(512, limit)
            scale = min(1, limit/max(img.size))
            if scale < 1:
                img.scale(*(round(s*scale) for s in img.size))
                img.pack()
    bpy.ops.export_scene.gltf(filepath=str(dest), export_format='GLB', use_selection=True,
                              export_image_format='JPEG', export_jpeg_quality=90,
                              export_copyright='F1 2025 McLaren MCL39 by shunqi, Sketchfab, CC BY 4.0. Adapted for Race Theatre.')


if __name__ == '__main__':
    main(*(Path(s) for s in sys.argv[sys.argv.index('--')+1:]))

