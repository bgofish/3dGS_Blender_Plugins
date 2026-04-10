bl_info = {
    "name": "Lichtfeld Studio Camera Controls",
    "author": "Custom",
    "version": (1, 22, 0),
    "blender": (3, 0, 0),
    "location": "Properties > Object Data (Camera) > Lichtfeld Studio",
    "description": "Integrated Camera panel for Lichtfeld Studio JSON export.",
    "category": "Camera",
}

import bpy
import json
import mathutils
import math
import os
from bpy.props import IntProperty, BoolProperty, EnumProperty, StringProperty
from bpy_extras.io_utils import ExportHelper

# --- CORE MATH LOGIC ---

def get_matrices(up_axis, p_off, y_off, r_off):
    if up_axis == 'PLUS_Y':
        basis_swap = mathutils.Matrix(((1,0,0,0), (0,0,1,0), (0,-1,0,0), (0,0,0,1)))
    else: # MINUS_Y
        basis_swap = mathutils.Matrix(((1,0,0,0), (0,0,-1,0), (0,1,0,0), (0,0,0,1)))
    
    base_fix = mathutils.Matrix.Rotation(math.radians(-90.0), 4, 'X')
    rot_p = mathutils.Matrix.Rotation(math.radians(float(p_off)), 4, 'X')
    rot_y = mathutils.Matrix.Rotation(math.radians(float(y_off)), 4, 'Z')
    rot_r = mathutils.Matrix.Rotation(math.radians(float(r_off)), 4, 'Y')
    
    return basis_swap, base_fix @ (rot_p @ rot_y @ rot_r)

# --- UP AXIS UPDATE CALLBACK ---

def update_up_axis(self, context):
    """Auto-set P/Y/R offsets when up_axis changes."""
    if self.up_axis == 'PLUS_Y':
        self.pitch_off = '90'
        self.yaw_off   = '180'
        self.roll_off  = '0'
    else:  # MINUS_Y
        self.pitch_off = '90'
        self.yaw_off   = '0'
        self.roll_off  = '0'

# --- OPERATOR ---

class CAMERA_OT_lichtfeld_export(bpy.types.Operator, ExportHelper):
    """Export the active camera animation to Lichtfeld JSON"""
    bl_idname = "camera.lichtfeld_export"
    bl_label = "Export Lichtfeld Path"
    filename_ext = ".json"

    def execute(self, context):
        cam = context.active_object
        scene = context.scene
        props = cam.lfs_props
        
        fps = scene.render.fps / scene.render.fps_base
        frame_start = scene.frame_start
        frame_end   = scene.frame_end

        # Build the base frame list from the step range
        base_frames = list(range(frame_start, frame_end + 1, props.step))

        # When step > 1, inject start+1 and end-1 if not already present
        extra = set()
        if props.step > 1:
            near_start = frame_start + 1
            near_end   = frame_end - 1
            if near_start not in base_frames and near_start <= frame_end:
                extra.add(near_start)
            if near_end not in base_frames and near_end >= frame_start:
                extra.add(near_end)

        frames = sorted(set(base_frames) | extra)

        keyframes = []
        basis, fix = get_matrices(props.up_axis, props.pitch_off, props.yaw_off, props.roll_off)
        orig_frame = scene.frame_current
        
        try:
            for f in frames:
                scene.frame_set(f)
                world_mat = cam.matrix_world.copy()
                target_mat = basis @ (world_mat @ fix)
                pos = target_mat.to_translation()
                rot = target_mat.to_quaternion()
                
                keyframes.append({
                    "easing": int(props.easing),
                    "focal_length_mm": cam.data.lens,
                    "position": [pos.x, pos.y, pos.z],
                    "rotation": [rot.w, rot.x, rot.y, rot.z],
                    "time": (f - frame_start) / fps
                })
        finally:
            scene.frame_set(orig_frame)

        with open(self.filepath, 'w', encoding='utf-8') as f_out:
            json.dump({"keyframes": keyframes, "version": 3}, f_out, indent=2)
            
        self.report({'INFO'}, f"Exported {len(keyframes)} frames.")
        return {'FINISHED'}

# --- UI PROPERTIES ---

class LFS_CameraProps(bpy.types.PropertyGroup):
    step: IntProperty(name="Frame Step", default=60, min=1)
    
    up_axis: EnumProperty(
        name="Up Axis",
        items=[('PLUS_Y', "+Y Up", ""), ('MINUS_Y', "-Y Up", "")],
        default='PLUS_Y',
        update=update_up_axis
    )

    pitch_off: EnumProperty(
        name="Pitch (X)",
        items=[('0','0°',''),('90','90°',''),('180','180°',''),('270','270°','')],
        default='90'
    )
    yaw_off: EnumProperty(
        name="Yaw (Z)",
        items=[('0','0°',''),('90','90°',''),('180','180°',''),('270','270°','')],
        default='180'
    )
    roll_off: EnumProperty(
        name="Roll (Y)",
        items=[('0','0°',''),('90','90°',''),('180','180°',''),('270','270°','')],
        default='0'
    )
    
    easing: EnumProperty(
        name="Easing",
        items=[
            ('0', "Linear (0)", "Constant speed (Mechanical/Steady)"),
            ('1', "Ease In (1)", "Starts slowly, accelerates forward"),
            ('2', "Ease Out (2)", "Starts fast, slows at keyframe"),
            ('3', "Ease In-Out (3)", "Smooth start/end (Cinematic)"),
        ],
        default='0'
    )

# --- UI PANEL ---

class CAMERA_PT_lichtfeld(bpy.types.Panel):
    bl_label = "Lichtfeld Studio Tools"
    bl_idname = "CAMERA_PT_lichtfeld"
    bl_space_type = 'PROPERTIES'
    bl_region_type = 'WINDOW'
    bl_context = "data"

    @classmethod
    def poll(cls, context):
        return context.active_object and context.active_object.type == 'CAMERA'

    def draw(self, context):
        layout = self.layout
        props = context.active_object.lfs_props

        col = layout.column(align=True)
        col.prop(props, "up_axis")
        col.prop(props, "step")
        col.prop(props, "easing")

        layout.separator()
        layout.label(text="Orientation Offsets (90°):")
        grid = layout.grid_flow(columns=3, align=True)
        grid.prop(props, "pitch_off", text="P")
        grid.prop(props, "yaw_off", text="Y")
        grid.prop(props, "roll_off", text="R")

        layout.separator()
        layout.operator("camera.lichtfeld_export", icon='EXPORT', text="Export JSON")

# --- REGISTRATION ---

classes = (LFS_CameraProps, CAMERA_OT_lichtfeld_export, CAMERA_PT_lichtfeld)

def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.Object.lfs_props = bpy.props.PointerProperty(type=LFS_CameraProps)

def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
    del bpy.types.Object.lfs_props

if __name__ == "__main__":
    register()
