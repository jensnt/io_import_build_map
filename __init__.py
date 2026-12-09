# Blender Import BUILD Map format Add-on
# Copyright (C) 2023 Jens Neitzel

# ##### BEGIN GPL LICENSE BLOCK #####
#
#  This program is free software: you can redistribute it and/or
#  modify it under the terms of the GNU General Public License
#  as published by the Free Software Foundation, either version 3
#  of the License, or (at your option) any later version.
#
#  This program is distributed in the hope that it will be useful,
#  but WITHOUT ANY WARRANTY; without even the implied warranty of
#  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#  GNU General Public License for more details.
#
#  You should have received a copy of the GNU General Public License
#  along with this program. If not, see <https://www.gnu.org/licenses/>. 
#
# ##### END GPL LICENSE BLOCK #####

bl_info = {
    "name": "Import BUILD Map format",
    "author": "Jens Neitzel",
    "version": (1, 4, 1),
    "blender": (2, 93, 0),
    "location": "File > Import > BUILD Map (.map)",
    "description": "Import geometry and materials from a BUILD Map file.",
    "doc_url": "https://github.com/jensnt/io_import_build_map",
    "category": "Import-Export",
}


# To support reload properly, try to access a package var,
# if it's there, reload everything
if "bpy" in locals():
    import importlib
    if "buildmap_format" in locals():
        importlib.reload(buildmap_format)
    if "buildmap_importer" in locals():
        importlib.reload(buildmap_importer)
    if "buildmap_materialmanager" in locals():
        importlib.reload(buildmap_materialmanager)

import io
import logging
import os
import textwrap
import time

import bpy
from bpy.app import version as blender_version
from bpy_extras.io_utils import ImportHelper
from typing import Optional

from .buildmap_format import BuildMapFactory as BuildMap
from . import buildmap_importer
from . import buildmap_materialmanager
from . import texture_importer

log = logging.getLogger(__package__)



class ImportBuildMapPreferences(bpy.types.AddonPreferences):
    bl_idname = __package__

    textureFolderInvalidText = "The selected texture folder is not a valid folder"
    
    def getTextureFolder_legacy(self):
        return bpy.path.abspath(self.get("textureFolder", ''))
    
    def setTextureFolder_legacy(self, value):
        if os.path.isdir(value):
            self["textureFolder"] = value
        else:
            log.error(self.textureFolderInvalidText)
            self["textureFolder"] = self.textureFolderInvalidText
    
    def getUaTextureFolder_legacy(self):
        return bpy.path.abspath(self.get("userArtTextureFolder", ''))
    
    def setUaTextureFolder_legacy(self, value):
        if os.path.isdir(value):
            self["userArtTextureFolder"] = value
        else:
            log.error(self.textureFolderInvalidText)
            self["userArtTextureFolder"] = self.textureFolderInvalidText
    
    def getBloodTextureFolder_legacy(self):
        return bpy.path.abspath(self.get("bloodTextureFolder", ''))
    
    def setBloodTextureFolder_legacy(self, value):
        if os.path.isdir(value):
            self["bloodTextureFolder"] = value
        else:
            log.error(self.textureFolderInvalidText)
            self["bloodTextureFolder"] = self.textureFolderInvalidText
    
    def getBloodUaTextureFolder_legacy(self):
        return bpy.path.abspath(self.get("bloodUserArtTextureFolder", ''))
    
    def setBloodUaTextureFolder_legacy(self, value):
        if os.path.isdir(value):
            self["bloodUserArtTextureFolder"] = value
        else:
            log.error(self.textureFolderInvalidText)
            self["bloodUserArtTextureFolder"] = self.textureFolderInvalidText

    # --- Blender >= 5.0: transforming Getter/Setter ---
    # https://developer.blender.org/docs/release_notes/5.0/python_api/#new-get_transform-and-set_transform-bpyprops-accessors
    # get_transform(self, current_stored_value, is_set) -> edited_value
    # set_transform(self, user_value, current_stored_value, is_set) -> final_stored_value
    def getTextureFolder_transform(self, current_value, is_set):
        return bpy.path.abspath(current_value or "")

    def setTextureFolder_transform(self, user_value, current_value, is_set):
        path = bpy.path.abspath(user_value or "")
        if (path and os.path.isdir(path)):
            return path
        else:
            log.error(self.textureFolderInvalidText)
            return self.textureFolderInvalidText
    
    folder_tex_name =         "Game/Texture folder"
    folder_tex_description = ("Select a folder that contains your game or texture files.\n"
                              "Native game files like .ART, .GRP and PALETTE.DAT will be parsed as well as .png and .jpg")
    
    folder_tex_prio_name =         "Priority/Mod Texture folder"
    folder_tex_prio_description = ("Select an optional folder for Custom/Mod game or texture files.\n"
                                   "This folder will take priority over the normal Game/Texture folder")
    
    folder_tex_blood_name =         "Blood - Game/Texture folder"
    folder_tex_blood_description = ("Select a folder that contains your Blood game or texture files.\n"
                                    "Native game files like .ART, .RFF and BLOOD.PAL will be parsed as well as .png and .jpg.\n"
                                    "If left empty, the other folders will be used for Blood maps")
    
    folder_tex_blood_prio_name =         "Blood - Priority/Mod Texture folder"
    folder_tex_blood_prio_description = ("Select an optional folder for Custom/Mod Blood game or texture files.\n"
                                         "This folder will take priority over the normal Blood - Game/Texture folder")
    
    if blender_version >= (5, 0, 0):
        textureFolder : bpy.props.StringProperty(
            name = folder_tex_name,
            default = "",
            description = folder_tex_description,
            subtype = 'DIR_PATH',
            get_transform = getTextureFolder_transform,
            set_transform = setTextureFolder_transform)
        
        userArtTextureFolder : bpy.props.StringProperty(
            name = folder_tex_prio_name,
            default = "",
            description = folder_tex_prio_description,
            subtype = 'DIR_PATH',
            get_transform = getTextureFolder_transform,
            set_transform = setTextureFolder_transform)
        
        bloodTextureFolder : bpy.props.StringProperty(
            name = folder_tex_blood_name,
            default = "",
            description = folder_tex_blood_description,
            subtype = 'DIR_PATH',
            get_transform = getTextureFolder_transform,
            set_transform = setTextureFolder_transform)
        
        bloodUserArtTextureFolder : bpy.props.StringProperty(
            name = folder_tex_blood_prio_name,
            default = "",
            description = folder_tex_blood_prio_description,
            subtype = 'DIR_PATH',
            get_transform = getTextureFolder_transform,
            set_transform = setTextureFolder_transform)
    else:
        textureFolder : bpy.props.StringProperty(
            name = folder_tex_name,
            default = "",
            description = folder_tex_description,
            subtype = 'DIR_PATH',
            get = getTextureFolder_legacy,
            set = setTextureFolder_legacy)
        
        userArtTextureFolder : bpy.props.StringProperty(
            name = folder_tex_prio_name,
            default = "",
            description = folder_tex_prio_description,
            subtype = 'DIR_PATH',
            get = getUaTextureFolder_legacy,
            set = setUaTextureFolder_legacy)
        
        bloodTextureFolder : bpy.props.StringProperty(
            name = folder_tex_blood_name,
            default = "",
            description = folder_tex_blood_description,
            subtype = 'DIR_PATH',
            get = getBloodTextureFolder_legacy,
            set = setBloodTextureFolder_legacy)
        
        bloodUserArtTextureFolder : bpy.props.StringProperty(
            name = folder_tex_blood_prio_name,
            default = "",
            description = folder_tex_blood_prio_description,
            subtype = 'DIR_PATH',
            get = getBloodUaTextureFolder_legacy,
            set = setBloodUaTextureFolder_legacy)
        
    def draw(self, context):
        layout = self.layout
        layout.prop(self, "textureFolder")
        layout.prop(self, "userArtTextureFolder")
        layout.prop(self, "bloodTextureFolder")
        layout.prop(self, "bloodUserArtTextureFolder")
        layout.separator()
        op = layout.operator(
            "wm.url_open",
            text="Get an example map and textures from the latest GitHub Release",
            icon='URL')
        op.url = "https://github.com/jensnt/io_import_build_map/releases/latest"



class ImportBuildMap(bpy.types.Operator, ImportHelper):
    bl_idname = "import_build.map"
    bl_label = "Import BUILD Map"
    bl_description = "Import a BUILD Map"
    bl_options = {'UNDO'}
    
    filename_ext = ".map"
    
    filepath: bpy.props.StringProperty(subtype='FILE_PATH')
    filter_glob: bpy.props.StringProperty(default="*.map", options={'HIDDEN'})
    
    objectPrefix : bpy.props.StringProperty(
        name="Object Prefix",
        description = ("This option specifies a prefix that will be used in the name of every imported object"),
        default = "")
    splitSectors : bpy.props.BoolProperty(
        name="Split Sectors",
        description = ("If enabled, the floor and ceiling of every sector will be split off into separate objects.\n"
                       "This is necessary to import custom properties from BUILD-Map structures for sectors"),
        default = False)
    splitWalls : bpy.props.BoolProperty(
        name="Split Walls",
        description = ("If enabled, walls will be split off into separate objects.\n"
                       "This is necessary to import custom properties from BUILD-Map structures for walls"),
        default = False)
    splitSky : bpy.props.BoolProperty(
        name="Split Sky",
        description = ("If enabled, floors and ceilings with parallaxing enabled and associated walls will be split off into separate objects and sorted into the \"Sky\" collection"),
        default = True)
    scaleSpritesLikeInGame : bpy.props.BoolProperty(
        name="Scale Sprites as in Game",
        description = ("Some special sprites (e.g. weapons and ammo) can have a different scale in game compared to map editors.\n"
                       "If this option is enabled, the importer will try to scale them as they appear in game"),
        default = True)
    wallSpriteOffset : bpy.props.FloatProperty(
        name="Wall Sprite Offset",
        description = ("Separate wall sprites from walls as specified by this offset.\n"
                       "This is useful to avoid Z-fighting.\n"
                       "A small offset like 0.01 m is enough in many cases"),
        default = 0,
        unit = 'LENGTH')
    backfaceCulling : bpy.props.EnumProperty(
        name="Backface Culling",
        items = [
            ('AUTO', "Automatic", "Respect BUILD sidedness; leave neutral geometry double-sided"),
            ('NEUTRAL', "Cull Neutral Geometry", "Also cull back faces of neutral geometry; preserve explicit sidedness"),
        ],
        default = 'AUTO')
    useUserArt : bpy.props.BoolProperty(
        name="Use Priority/Mod Folder",
        description = ("If a Priority/Mod texture folder is specified in the Add-on preferences you can use this option to enable or disable the usage of Priority/Mod textures.\n"
                       "These textures will take priority over the normal Texture folder"),
        default = True)
    loadPngJpgFirst : bpy.props.BoolProperty(
        name="Prioritize .png/.jpg files",
        description = ("If enabled, the Add-on will first search for .png and .jpg files, prioritizing them over native game .art files.\n"
                       "This is not encouraged because native game .art files offer additional meta information used e.g. for correct sprite offsets"),
        default = False)
    reuseExistingMaterials : bpy.props.BoolProperty(
        name="Reuse Materials",
        description = ("If enabled, compatible existing materials with the expected names will be reused. Different rendering requirements may create material variants; existing materials are never modified.\n"
                       "If disabled, new materials will be created with a suffix"),
        default = True)
    shadeToVertexColors : bpy.props.BoolProperty(
        name="Shade to Vertex Colors",
        description = ("Save Ceiling, Floor, Wall and Sprite Shade values as Vertex Color Attributes and use those in created Materials"),
        default = True)
    sampleClosestTexel : bpy.props.BoolProperty(
        name="Pixel Shading",
        description = ("If enabled, textures will render with hard pixel edges instead of interpolation"),
        default = True)
    proceduralMaterialEffects : bpy.props.BoolProperty(
        name="Procedural Material Effects",
        description = ("If enabled, additional shader nodes will be created in materials to add procedural details.\n"
                       "This works best with \"Pixel Shading\" disabled"),
        default = False)
    heuristicWallSearch : bpy.props.BoolProperty(
        name="Heuristic Wall Search",
        description = ("Try to find neighboring walls between sectors based on their position.\n"
                       "This might fix errors in the map but can also introduce errors"),
        default = False)
    ignoreErrors : bpy.props.BoolProperty(
        name="Skip Invalid Geometry",
        description = ("Attempt to import maps with structural errors by skipping invalid geometry.\n"
                       "Parts of the map may be missing in the imported result.\n"
                       "Successful import is not guaranteed."),
        default = False)
    
    selectedTextureFolder = None
    selectedUserArtTextureFolder = None
    
    def _get_texture_folder(self, prefs_textureFolder: str, folder_name: str = "") -> Optional[str]:
        if len(folder_name) > 0:
            folder_name += " "
        if (prefs_textureFolder is None) or (prefs_textureFolder == ""):
            log.debug(f"The {folder_name}texture folder is not set in preferences.")
            return None
        if prefs_textureFolder == ImportBuildMapPreferences.textureFolderInvalidText:
            log.debug(f"The {folder_name}texture folder is set invalid in preferences.")
            return None
        log.debug(f"The {folder_name}texture folder is set to: %s" % prefs_textureFolder)
        return prefs_textureFolder
    
    def execute(self, context):
        startTime = time.perf_counter()
        result = {'FAILED'}
        details = []
        diagnostics = {"Errors": [], "Warnings": [], "Review notices": []}

        def collectDiagnostic(record):
            if record.levelno >= logging.ERROR:
                diagnostics["Errors"].append(record.getMessage())
            elif record.levelno >= logging.WARNING:
                diagnostics["Warnings"].append(record.getMessage())
            elif getattr(record, "import_review", False):
                diagnostics["Review notices"].append(record.getMessage())
            return True

        with io.StringIO() as log_buffer:
            handler = logging.StreamHandler(log_buffer)
            handler.setLevel(logging.DEBUG)
            handler.addFilter(collectDiagnostic)
            handler.setFormatter(logging.Formatter(
                '%(asctime)s %(levelname)8s %(name)s %(message)s'))
            previous_level = log.level
            console_handler = None
            if not log.hasHandlers():
                console_handler = logging.StreamHandler()
                console_handler.setLevel(logging.INFO)
                console_handler.setFormatter(handler.formatter)
                log.addHandler(console_handler)
            log.addHandler(handler)
            log.setLevel(logging.DEBUG)
            try:
                log.info("Importing map: %s", self.filepath)
                log.info("Skip Invalid Geometry: %s; Heuristic Wall Search: %s",
                         self.ignoreErrors, self.heuristicWallSearch)
                result = self._execute_import(context, details)
                log.info("Import result: %s", ", ".join(sorted(result)))
                return result
            except Exception:
                log.exception("Import failed with an unexpected exception")
                raise
            finally:
                log.removeHandler(handler)
                log.setLevel(previous_level)
                handler.close()
                if console_handler is not None:
                    log.removeHandler(console_handler)
                    console_handler.close()
                logName = "Not available"
                try:
                    text = bpy.data.texts.new(f"{os.path.basename(self.filepath)}_Import_Log")
                    text.use_fake_user = True
                    text.write(log_buffer.getvalue())
                    text.cursor_set(0)
                    logName = text.name
                except Exception:
                    log.exception("Could not save import log to a Text datablock")
                try:
                    self._write_import_summary(result, details, diagnostics, logName,
                                               time.perf_counter() - startTime)
                except Exception:
                    log.exception("Could not save import summary to a Text datablock")

    def _write_import_summary(self, result, details, diagnostics, logName, elapsed):
        lines = ["BUILD Map Importer - Import Summary", "=" * 35, "",
                 f"Map: {os.path.basename(self.filepath)}",
                 f"Status: {', '.join(sorted(result))}",
                 f"Duration: {elapsed:.2f} s",
                 f"Detailed log: {logName}", "",
                 "Attention", "---------"]
        for category, messages in diagnostics.items():
            lines.append(f"{category}: {len(messages)}")
        if 'FINISHED' in result and diagnostics["Errors"]:
            lines.append("Import finished despite logged errors. Check for missing geometry or data.")
        lines.extend(["", "Import options", "--------------",
                      f"Skip Invalid Geometry: {self.ignoreErrors}",
                      f"Heuristic Wall Search: {self.heuristicWallSearch}",
                      "Backface Culling: " + ("Cull Neutral Geometry" if self.backfaceCulling == 'NEUTRAL' else "Automatic"),
                      f"Split Sectors: {self.splitSectors}; Split Walls: {self.splitWalls}; Split Sky: {self.splitSky}",
                      "", "Import details", "--------------"])
        lines.extend(details or ["No map statistics available."])
        for category, messages in diagnostics.items():
            if not messages:
                continue
            lines.extend(["", category, "-" * len(category)])
            ## Keep repeated errors and warnings short; retain all review locations.
            limit = len(messages) if category == "Review notices" else 5
            for message in messages[:limit]:
                lines.append(textwrap.fill(message, width=100, initial_indent="- ",
                                           subsequent_indent="  ", break_long_words=False,
                                           break_on_hyphens=False))
            if len(messages) > limit:
                lines.append(f"... {len(messages) - limit} more; see detailed log.")
        lines.extend(["", "Object names and face indices refer to the imported scene before editing."])
        text = bpy.data.texts.new(f"{os.path.basename(self.filepath)}_Import_Summary")
        text.use_fake_user = True
        text.write("\n".join(lines) + "\n")
        text.cursor_set(0)

    def _execute_import(self, context, details):
        wm = context.window_manager
        wm.progress_begin(0, 1)
        wm.progress_update(0)
        addon_prefs = context.preferences.addons[__package__].preferences
        
        try:
            bmap = BuildMap(self.filepath, self.heuristicWallSearch, self.ignoreErrors)
        except ValueError as e:
            log.error("Parsing file failed! %s", e)
            self.report({'ERROR'}, 'Parsing file failed! %s'%str(e))
            return {'CANCELLED'}
        except Exception as e:
            log.error("Parsing file failed!", exc_info=True)
            self.report({'ERROR'}, f"Parsing file failed! Exception: {e}")
            return {'CANCELLED'}
        else:
            version = str(bmap.data.mapversion_major)
            if bmap.data.mapversion_minor is not None:
                version += f".{bmap.data.mapversion_minor}"
            details.extend([f"Map format: {bmap.map_type.name} {version}",
                            f"Valid sectors: {len(bmap.getSectors())} / {bmap.data.numsectors}",
                            f"Usable wall records: {len(bmap.getWalls())} / {bmap.data.numwalls}",
                            f"Source sprites: {bmap.data.numsprites}"])
            if bmap.is_blood_map:
                log.debug("Using Blood Texture Folders.")
                self.selectedTextureFolder = self._get_texture_folder(addon_prefs.bloodTextureFolder, "Blood")
                if self.useUserArt:
                    self.selectedUserArtTextureFolder = self._get_texture_folder(addon_prefs.bloodUserArtTextureFolder, "Blood Priority/Mod")
            if not bmap.is_blood_map or ((self.selectedTextureFolder is None) and (self.selectedUserArtTextureFolder is None)):  ## Get folders for normal map type or fallback for Blood
                log.debug("Using Normal Texture Folders.")
                self.selectedTextureFolder = self._get_texture_folder(addon_prefs.textureFolder, "")
                if self.useUserArt:
                    self.selectedUserArtTextureFolder = self._get_texture_folder(addon_prefs.userArtTextureFolder, "Priority/Mod")
        
            if (self.selectedTextureFolder is None) and (self.selectedUserArtTextureFolder is None):
                log.warning("No Texture Folder specified for this map type. Materials will be black. Specify in: Edit > Preferences > Add-ons > Import-Export: Import BUILD Map format")
                self.report({'WARNING'}, "No Texture Folder specified for this map type. Materials will be black. Specify in: Edit > Preferences > Add-ons > Import-Export: Import BUILD Map format")
                
            required_picnums = bmap.get_required_picnums()
            required_picnums_count = len(required_picnums)
            log.debug(f"required_picnums ({required_picnums_count}): {required_picnums}")
            tex_importer = texture_importer.TextureImporter(bmap, folders=[self.selectedUserArtTextureFolder, self.selectedTextureFolder], parse_png_jpg_first=self.loadPngJpgFirst)
            picnum_dict, remaining_picnums = tex_importer.run(required_picnums)
            log.debug(f"remaining_picnums ({len(remaining_picnums)}): {remaining_picnums}")
            log.debug(f"picnum_dict {len(picnum_dict)}: {picnum_dict}")
            log.info(f"Found {len(picnum_dict)} textures of {required_picnums_count} required by {os.path.basename(self.filepath)}. Remaining: {len(remaining_picnums)}")
            
            details.append(f"Textures found: {len(picnum_dict)} / {required_picnums_count}")
            if remaining_picnums:
                details.append(f"Missing texture tiles: {len(remaining_picnums)}")
                details.append("Missing tile numbers: " + ", ".join(map(str, sorted(remaining_picnums))))

            mapCollection = bpy.data.collections.new(os.path.basename(self.filepath))
            context.collection.children.link(mapCollection)
            details.append(f"Map collection: {mapCollection.name}")
            matManager = buildmap_materialmanager.materialManager(
                bmap,
                picnum_dict,
                self.selectedTextureFolder,
                self.selectedUserArtTextureFolder,
                self.reuseExistingMaterials,
                self.sampleClosestTexel,
                self.shadeToVertexColors,
                self.proceduralMaterialEffects,
                self.backfaceCulling == 'NEUTRAL'
            )
            prefix = f"{self.objectPrefix}_" if self.objectPrefix else ""
            importer = buildmap_importer.BuildMapImporter(bmap, matManager, context, mapCollection, prefix)
            importer.addSpawn()
            importer.addSprites(self.wallSpriteOffset, self.scaleSpritesLikeInGame, self.shadeToVertexColors)
            importer.addMapGeometry(self.splitSectors, self.splitWalls, self.splitSky, self.shadeToVertexColors)
            log.debug("Number of Materials: %s" % len(matManager.materialDict))
            objects = list(mapCollection.all_objects)
            details.extend([f"Created objects: {len(objects)}",
                            f"Mesh faces (including instances): {sum(len(obj.data.polygons) for obj in objects if obj.type == 'MESH')}",
                            f"Material entries: {len(matManager.materialDict)}",
                            f"Legacy NPOT phase corrections: {importer.npotPhaseCorrections}"])
            wm.progress_update(1)
            return {'FINISHED'}
        finally:
            wm.progress_end()

    def invoke(self, context, event):
        wm = context.window_manager
        wm.fileselect_add(self)
        return {'RUNNING_MODAL'}


def menu_import(self, context):
    self.layout.operator(ImportBuildMap.bl_idname, text="BUILD Map (.map)")

def register():
    bpy.utils.register_class(ImportBuildMap)
    bpy.types.TOPBAR_MT_file_import.append(menu_import)
    bpy.utils.register_class(ImportBuildMapPreferences)

def unregister():
    bpy.utils.unregister_class(ImportBuildMapPreferences)
    bpy.types.TOPBAR_MT_file_import.remove(menu_import)
    bpy.utils.unregister_class(ImportBuildMap)
