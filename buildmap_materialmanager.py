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



from dataclasses import replace
import logging
import os
import re
from typing import Optional, Dict

import bpy

from .buildmap_format import MapType, BuildMapBase, Sidedness, AlphaMode
from .texture_importer import TextureImporter, PicnumEntry

log = logging.getLogger(__name__)



class materialManager:
    def __init__(self, bmap: BuildMapBase, picnum_dict, texFolder, userArtTexFolder, reuseExistingMaterials=True, sampleClosestTexel=True, shadeToVertexColors=True, proceduralMaterialEffects=False, cullNeutralGeometry=False):
        log.debug(f"materialManager init with texFolder: {texFolder}")
        log.debug(f"materialManager init with userArtTexFolder: {userArtTexFolder}")
        log.debug(f"materialManager init with reuseExistingMaterials: {reuseExistingMaterials}  sampleClosestTexel: {sampleClosestTexel}  shadeToVertexColors: {shadeToVertexColors}  proceduralMaterialEffects: {proceduralMaterialEffects}  cullNeutralGeometry: {cullNeutralGeometry}")
        self.blversion = bpy.app.version
        self.bmap = bmap
        self.textureEntries = dict(picnum_dict)
        self.textureFolder = None
        self.userArtTextureFolder = None
        self.texFileMap: Dict[str, str] = {}
        self.userArtTexFileMap: Dict[str, str] = {}
        self.materialDict = {}
        self.imageTransparency = {}
        self.materialSources = {}
        self.fallbackImages = {}
        self.existingMats = {}
        self.reuseExistingMaterials = reuseExistingMaterials
        self.sampleClosestTexel = sampleClosestTexel
        self.shadeToVertexColors = shadeToVertexColors
        self.proceduralMaterialEffects = proceduralMaterialEffects
        self.cullNeutralGeometry = cullNeutralGeometry
        
        if self.reuseExistingMaterials:
            for existingMat in bpy.data.materials:
                if not existingMat.use_nodes or existingMat.node_tree is None:
                    log.debug(f"Material '{existingMat.name}' does not use nodes. Not adding to existing materials List.")
                    continue
                self.existingMats[existingMat.name] = existingMat
        
        if (texFolder is not None) and (os.path.exists(texFolder)):
            self.textureFolder = texFolder
            TextureImporter.fillFileMap(self.textureFolder, self.texFileMap)
        if (userArtTexFolder is not None) and (os.path.exists(userArtTexFolder)):
            self.userArtTextureFolder = userArtTexFolder
            TextureImporter.fillFileMap(self.userArtTextureFolder, self.userArtTexFileMap)
    
    def getTextureFileNameDefault(self, picnum):
        return "%04d.png" % picnum
    
    def getMaterialName(self, picnum):
        prefix = ""
        if (self.bmap.map_type is not None) and (self.bmap.map_type == MapType.BUILD):
            prefix = "Build_"
        if (self.bmap.map_type is not None) and (self.bmap.map_type == MapType.BLOOD):
            prefix = "Blood_"
        return f"{prefix}Mat_{picnum:04d}"
    
    def getMaterialNameLegacy(self, picnum):
        return "picnum%04d_%03d-%03d" % (picnum, TextureImporter.getArtFileIndex(picnum), TextureImporter.getArtFileNumber(picnum))
    
    def findPicnumFile(self, picnum, regexDefault, texFileMap, userArtTexFileMap=None):
        imgFilePath = None
        
        ## First search for User Art if in User Art range and available
        if (picnum >= TextureImporter.PICNUM_USER_ART_START) and isinstance(userArtTexFileMap, dict) and (len(userArtTexFileMap) > 0):
            ## Try to get User Art file with default filename
            imgFilePath = TextureImporter.getDictValueByKeyRegex(userArtTexFileMap, regexDefault)
            if imgFilePath is None:
                ## A filename matching this regex does not specify the whole picnum and is only acceptable as fallback for User Art:
                regexUserArtFallback = re.compile(r"^0{0,2}%d-.{3}\.(jpg|png)$" % TextureImporter.getArtFileIndex(picnum), re.IGNORECASE)
                imgFilePath = TextureImporter.getDictValueByKeyRegex(userArtTexFileMap, regexUserArtFallback)
                log.debug("Tried to find User Art for picnum %d using fallback RegEx, resulting in: %s" % (picnum, imgFilePath))
        
        ## If we could not get any User Art file, search the normal file map
        if (imgFilePath is None) and isinstance(texFileMap, dict) and (len(texFileMap) > 0):
            imgFilePath = TextureImporter.getDictValueByKeyRegex(texFileMap, regexDefault)
        
        ## If we could still not get any image file, search the User Art file map again in the full picnum range
        ## Normally the User Art folder should only contain textures in the range: picnum >= 3584
        ## But the user might have put textures outside that range there anyway...
        if (imgFilePath is None) and isinstance(userArtTexFileMap, dict) and (len(userArtTexFileMap) > 0):
            imgFilePath = TextureImporter.getDictValueByKeyRegex(userArtTexFileMap, regexDefault)
            if imgFilePath is not None:
                log.debug("Non User Art texture found in User Art folder: %s" % imgFilePath)
        
        return imgFilePath
    
    def getMaterialVariantName(self, picnum, sidedness, alphaMode, opacity):
        suffix = {Sidedness.EITHER: "", Sidedness.ONE_SIDED: "_OneSided",
                  Sidedness.TWO_SIDED: "_TwoSided"}[sidedness.forMaterial()]
        if alphaMode is AlphaMode.OPAQUE:
            suffix += "_Opaque"
        if opacity != 1.0:
            suffix += f"_Alpha{opacity:.3f}f"
        return self.getMaterialName(picnum) + suffix

    def getBackfaceCulling(self, sidedness):
        return (sidedness is Sidedness.ONE_SIDED or
                (sidedness is Sidedness.EITHER and self.cullNeutralGeometry))

    def getTextureEntry(self, picnum):
        ## Resolve the tile independently of material creation.
        picnum_entry = self.textureEntries.get(picnum)
        if picnum_entry is None:
            regexDefault = re.compile(TextureImporter.getTextureFileNamePattern(picnum), re.IGNORECASE)
            log.debug(f"No picnum_entry for picnum {picnum} found in picnum_dict! Trying with legacy code.")
            img_path_legacy = self.findPicnumFile(picnum, regexDefault, self.texFileMap, self.userArtTexFileMap)
            img_legacy = None
            file_valid = False
            file_size = 0
            if img_path_legacy and os.path.exists(img_path_legacy) and os.path.isfile(img_path_legacy):
                ## Load the image here already, even if we might still be reusing an existing material so this image might not be used.
                ## We should normally not get here anyway if the new texture_importer works correctly and images loaded by the texture_importer might go unused as well in the same way anyway.
                img_legacy = TextureImporter.tryLoadBlenderImage(img_path_legacy, TextureImporter.getImgName(picnum, map_type=self.bmap.map_type, fallback=False))
                if img_legacy is not None:
                    file_valid = True
                    file_size = os.path.getsize(img_path_legacy)
                    log.debug(f"Legacy Code found image! Path: {img_path_legacy}")
                else:
                    img_path_legacy = None  ## Disregard this file path if loading it was unsuccessful.
            ## Generate a PicnumEntry in any case for the following code to work with and to assign to this material, even if no valid file was found.
            picnum_entry = PicnumEntry(
                tile_index = picnum,
                map_type = self.bmap.map_type,
                image = img_legacy,
                has_transparency = TextureImporter.imageHasTransparency(img_legacy),
                file_or_archive_path = img_path_legacy,
                path_is_image_file   = file_valid,
                file_or_entry_length = file_size,
                archive_type         = None,
                art_picanm_available = False
            )
            if img_legacy is not None:
                TextureImporter.write_image_props(img_legacy, picnum_entry)
            self.textureEntries[picnum] = picnum_entry
        return picnum_entry

    def getMaterialKey(self, picnum, sidedness, alphaMode, opacity, entry):
        ## Only distinguish opaque rendering when ignoring texture alpha matters
        ## (or when the actual alpha content is unknown).
        if entry.has_transparency is False:
            alphaMode = AlphaMode.MASKED
        return (picnum, sidedness.forMaterial(), alphaMode, opacity)

    @staticmethod
    def matchesName(matName, name):
        return matName == name or (matName.startswith(name + ".") and matName[len(name)+1:].isdigit())

    def getMaterialSource(self, picnum, sidedness=Sidedness.EITHER, alphaMode=AlphaMode.MASKED, opacity=1.0):
        request = (picnum, sidedness.forMaterial(), alphaMode, opacity)
        if request not in self.materialSources:
            entry = self.getTextureEntry(picnum)
            key = self.getMaterialKey(*request, entry)
            source = (None, entry, key)
            baseName = self.getMaterialName(picnum)
            names = (self.getMaterialVariantName(*request),
                     self.getMaterialVariantName(picnum, request[1], AlphaMode.MASKED, opacity),
                     baseName, self.getMaterialNameLegacy(picnum))
            ## Prefer the requested material, then the base/legacy material,
            ## then other variants of this tile. Include Blender's numeric suffixes.
            candidates = {}
            for name in dict.fromkeys(names):
                if name in self.existingMats:
                    candidates[name] = self.existingMats[name]
                for matName, mat in self.existingMats.items():
                    if self.matchesName(matName, name):
                        candidates[matName] = mat
            for matName, mat in self.existingMats.items():
                if matName.startswith(baseName + "_"):
                    candidates[matName] = mat
            for mat in candidates.values():
                candidateEntry = self.getMaterialTextureEntry(picnum, mat, entry)
                candidateKey = self.getMaterialKey(*request, candidateEntry)
                if self.canReuseMaterial(mat, *candidateKey):
                    source = (mat, candidateEntry, candidateKey)
                    break
                if source[0] is None:
                    source = (mat, candidateEntry, candidateKey)
            self.materialSources[request] = source
        return self.materialSources[request]

    @staticmethod
    def hasMaterialAlpha(mat, alphaMode, opacity):
        ## Legacy materials used texture alpha at full opacity.
        return (mat.get("build_alpha_mode", AlphaMode.MASKED.value) == alphaMode.value
                and mat.get("build_opacity", 1.0) == opacity)

    def canReuseMaterial(self, mat, picnum, sidedness, alphaMode, opacity):
        name = self.getMaterialVariantName(picnum, sidedness, alphaMode, opacity)
        namedVariant = self.matchesName(mat.name, name)
        if sidedness is Sidedness.EITHER and alphaMode is AlphaMode.MASKED and opacity == 1.0:
            namedVariant = namedVariant or self.matchesName(mat.name, self.getMaterialNameLegacy(picnum))
        return (namedVariant and mat.use_backface_culling == self.getBackfaceCulling(sidedness)
                and mat.get("build_sidedness", sidedness.value) == sidedness.value
                and self.hasMaterialAlpha(mat, alphaMode, opacity))

    def getMaterialTextureEntry(self, picnum, existingMat, picnum_entry):
        regexDefault = re.compile(TextureImporter.getTextureFileNamePattern(picnum), re.IGNORECASE)
        ## Recover texture dimensions and metadata from a reused material.
        ## Must allow for materials even without image and materials that the user created without restrictions
        if existingMat is not None:
            existing_img = None
            recovered_picnum_entry = None
            reused_picnum_entry = picnum_entry
            
            ## Try to find an image node in the existing material containing a picnum_entry
            for node in existingMat.node_tree.nodes:
                img = getattr(node, "image", None)
                if (node.type == 'TEX_IMAGE') and (img is not None):
                    recovered_picnum_entry = TextureImporter.get_picnum_entry_from_image(img)
                    if recovered_picnum_entry is not None and recovered_picnum_entry.tile_index == picnum:
                        existing_img = img
                        log.debug(f"Image Node with image name {img.name} found in existing material {existingMat.name} by picnum_entry. (picnum:{recovered_picnum_entry.tile_index} center_offset_x:{recovered_picnum_entry.center_offset_x} center_offset_y:{recovered_picnum_entry.center_offset_y} path_with_entry:{recovered_picnum_entry.path_with_entry})")
                        break
                    recovered_picnum_entry = None
            
            if recovered_picnum_entry is None:
                ## Get a list of possible names to check
                image_names_to_check = [TextureImporter.getImgName(picnum, map_type=self.bmap.map_type, fallback=False), TextureImporter.getImgName(picnum, map_type=None, fallback=False), self.getTextureFileNameDefault(picnum)]
                if picnum_entry.image_file_path is not None:
                    image_names_to_check.append(os.path.basename(picnum_entry.image_file_path))
                if picnum_entry.image is not None:
                    image_names_to_check.append(picnum_entry.image.name)
                    if picnum_entry.image.filepath:
                        image_names_to_check.append(os.path.basename(picnum_entry.image.filepath))
                log.debug(f"Checking in existing material {existingMat.name} for names: {image_names_to_check}")
                
                ## Try to find an image node in the existing material with matching image file path or name to get the dimensions and PicnumEntry properties from.
                for node in existingMat.node_tree.nodes:
                    img = getattr(node, "image", None)
                    if (node.type == 'TEX_IMAGE') and (img is not None):
                        img_file_name = os.path.basename(img.filepath) if img.filepath else None
                        if ((img_file_name is not None) and (img_file_name in image_names_to_check)) or (img.name in image_names_to_check):
                            existing_img = img
                            log.debug(f"Image Node with image name {img.name} found in existing material {existingMat.name} by name.")
                            break
                        if ((img_file_name is not None) and regexDefault.match(img_file_name)) or regexDefault.match(img.name):
                            existing_img = img
                            log.debug(f"Image Node with image name {img.name} found in existing material {existingMat.name} using regex.")
                            break
            
            if existing_img is not None:
                if recovered_picnum_entry is None:
                    recovered_picnum_entry = TextureImporter.get_picnum_entry_from_image(existing_img)
                if recovered_picnum_entry is not None and recovered_picnum_entry.tile_index == picnum:
                    reused_picnum_entry = recovered_picnum_entry
                else:
                    reused_picnum_entry = replace(picnum_entry, image=existing_img)
                    reused_picnum_entry.file_or_entry_length = None
                    existing_img_path = existing_img.filepath
                    if existing_img_path is not None:
                        reused_picnum_entry.file_or_archive_path = existing_img_path
                        reused_picnum_entry.path_is_image_file   = True
                ## A reused image may have been edited since its metadata was written.
                if existing_img not in self.imageTransparency:
                    self.imageTransparency[existing_img] = TextureImporter.imageHasTransparency(existing_img)
                reused_picnum_entry.has_transparency = self.imageTransparency[existing_img]
            else:
                log.debug(f"Found existing material \"{existingMat.name}\" but no matching image node! file_or_archive_path: {picnum_entry.file_or_archive_path}")
            
            return reused_picnum_entry
        return picnum_entry

    @staticmethod
    def setMaterialAlpha(mat, nodePbr, nodeImg, alphaMode, opacity):
        ## One common alpha pipeline for all geometry types. Do not change image RGB.
        tree = mat.node_tree
        alpha = nodePbr.inputs["Alpha"]
        for link in list(alpha.links):
            node = link.from_node
            tree.links.remove(link)
            if (node.type == 'MATH' and node.operation == 'MULTIPLY'
                    and node.name == "Build Opacity" and not node.outputs[0].is_linked):
                tree.nodes.remove(node)
        alpha.default_value = opacity
        if alphaMode is AlphaMode.MASKED:
            source = nodeImg.outputs["Alpha"]
            if opacity != 1.0:
                multiply = tree.nodes.new(type='ShaderNodeMath')
                multiply.name = "Build Opacity"
                multiply.label = "Opacity"
                multiply.operation = 'MULTIPLY'
                multiply.location = (nodePbr.location.x - 200, nodePbr.location.y - 180)
                multiply.inputs[1].default_value = opacity
                tree.links.new(source, multiply.inputs[0])
                source = multiply.outputs[0]
            tree.links.new(source, alpha)
        ## Dithered transparency supports overlapping surfaces in Eevee without
        ## relying on per-object transparent sorting (Blender 4.2+).
        mat.surface_render_method = 'DITHERED'

    @staticmethod
    def getAlphaNodes(mat, image):
        ## Only adapt recognizable surface/alpha graphs on copies of existing
        ## materials; an arbitrary custom shader cannot safely be made opaque.
        outputs = [node for node in mat.node_tree.nodes
                   if node.type == 'OUTPUT_MATERIAL' and node.is_active_output]
        if len(outputs) != 1:
            return None
        links = outputs[0].inputs["Surface"].links
        if len(links) != 1 or links[0].from_node.type != 'BSDF_PRINCIPLED':
            return None
        pbr = links[0].from_node
        images = [node for node in mat.node_tree.nodes if node.type == 'TEX_IMAGE' and node.image == image]
        if len(images) != 1:
            return None
        img = images[0]
        alphaLinks = pbr.inputs["Alpha"].links
        if alphaLinks:
            link = alphaLinks[0]
            if link.from_node.name == "Build Opacity" and link.from_node.type == 'MATH' and link.from_node.operation == 'MULTIPLY':
                links = link.from_node.inputs[0].links
                if len(links) != 1:
                    return None
                link = links[0]
            if link.from_node != img or link.from_socket != img.outputs["Alpha"]:
                return None
        return pbr, img

    def setMaterialProperties(self, mat, sidedness, alphaMode, opacity):
        mat.use_backface_culling = self.getBackfaceCulling(sidedness)
        mat["build_sidedness"] = sidedness.value
        mat["build_alpha_mode"] = alphaMode.value
        mat["build_opacity"] = opacity

    def __createMaterial(self, key, existingMat, picnum_entry):
        picnum, sidedness, alphaMode, opacity = key
        matName = self.getMaterialVariantName(*key)
        if existingMat is not None:
            if self.canReuseMaterial(existingMat, *key):
                return existingMat
            ## Keep user shaders when possible, and never modify the original.
            sameAlpha = self.hasMaterialAlpha(existingMat, alphaMode, opacity)
            if sameAlpha or self.getAlphaNodes(existingMat, picnum_entry.image) is not None:
                newMat = existingMat.copy()
                newMat.name = matName
                if not sameAlpha:
                    self.setMaterialAlpha(newMat, *self.getAlphaNodes(newMat, picnum_entry.image), alphaMode, opacity)
                self.setMaterialProperties(newMat, sidedness, alphaMode, opacity)
                return newMat
            log.warning(f"Material '{existingMat.name}' has a custom alpha/surface graph; creating '{matName}' with the standard shader instead of changing it.")

        ## Share the placeholder image across all variants of a missing tile.
        if picnum_entry.image is None:
            if picnum not in self.fallbackImages:
                self.fallbackImages[picnum] = bpy.data.images.new(
                    name=TextureImporter.getImgName(picnum, map_type=self.bmap.map_type, fallback=True),
                    width=TextureImporter.DEFAULT_TILE_DIM[0],
                    height=TextureImporter.DEFAULT_TILE_DIM[1], alpha=True)
            picnum_entry = replace(picnum_entry, image=self.fallbackImages[picnum])

        ## Create new material
        newMat = bpy.data.materials.new(name=matName)
        newMat.use_nodes = True
        self.setMaterialProperties(newMat, sidedness, alphaMode, opacity)
        
        ## Remove all nodes in the materials node tree
        newMat.node_tree.nodes.clear()

        ## Create and connect basic nodes
        nodePbr = newMat.node_tree.nodes.new(type='ShaderNodeBsdfPrincipled')
        nodePbr.location = (0, 325)
        nodeMatOut = newMat.node_tree.nodes.new(type='ShaderNodeOutputMaterial')
        nodeMatOut.location = (300, 325)
        newMat.node_tree.links.new(nodePbr.outputs["BSDF"], nodeMatOut.inputs["Surface"])
        
        nodeImg = newMat.node_tree.nodes.new(type='ShaderNodeTexImage')
        nodeImg.image = picnum_entry.image
        nodeImg.location = (-400, 325)
        nodeImg.interpolation = 'Closest' if self.sampleClosestTexel else 'Smart'
        newMat.node_tree.links.new(nodeImg.outputs["Color"], nodePbr.inputs["Base Color"])
        self.setMaterialAlpha(newMat, nodePbr, nodeImg, alphaMode, opacity)
        
        ## Adding Color Attribute node for shade values
        if self.shadeToVertexColors:
            nodeAttribute = newMat.node_tree.nodes.new(type='ShaderNodeVertexColor')
            nodeAttribute.layer_name = "Shade"
            nodeAttribute.location = (-600, 925)
            
            nodeAttrMix = newMat.node_tree.nodes.new(type='ShaderNodeMixRGB')
            nodeAttrMix.blend_type = 'MULTIPLY'
            nodeAttrMix.inputs["Fac"].default_value = 1
            nodeAttrMix.location = (-200, 925)
                
            newMat.node_tree.links.new(nodeAttribute.outputs["Color"], nodeAttrMix.inputs["Color2"])
            newMat.node_tree.links.new(nodeImg.outputs["Color"], nodeAttrMix.inputs["Color1"])
            newMat.node_tree.links.new(nodeAttrMix.outputs["Color"], nodePbr.inputs["Base Color"])
        
        ## Adding nodes for procedural details
        if self.proceduralMaterialEffects:
            nodeBevel = newMat.node_tree.nodes.new(type='ShaderNodeBevel')
            nodeBevel.samples = 16
            nodeBevel.inputs["Radius"].default_value = 0.03
            
            nodeBump1 = newMat.node_tree.nodes.new(type='ShaderNodeBump')
            nodeBump1.inputs["Strength"].default_value = 0.08
            
            nodeBump2 = newMat.node_tree.nodes.new(type='ShaderNodeBump')
            nodeBump2.inputs["Strength"].default_value = 0.1
            
            if self.blversion[0] < 4 or (self.blversion[0] == 4 and self.blversion[1] < 1):  ## Blender Versions older than 4.1 had a dedicated Musgrave Node
                nodeMusgrave = newMat.node_tree.nodes.new(type='ShaderNodeTexMusgrave')
                nodeMusgrave.inputs["Scale"].default_value = 0.5
                nodeMusgrave.inputs["Detail"].default_value = 15
                nodeMusgrave.inputs["Dimension"].default_value = 1
                nodeMusgrave.inputs["Lacunarity"].default_value = 3
            else:
                nodeMusgrave = newMat.node_tree.nodes.new(type='ShaderNodeTexNoise')
                nodeMusgrave.normalize = False
                nodeMusgrave.inputs["Scale"].default_value = 0.5
                nodeMusgrave.inputs["Detail"].default_value = 14
                nodeMusgrave.inputs["Roughness"].default_value = 0.333333
                nodeMusgrave.inputs["Lacunarity"].default_value = 3
            
            nodeTexCoord = newMat.node_tree.nodes.new(type='ShaderNodeTexCoord')
            
            nodeAO = newMat.node_tree.nodes.new(type='ShaderNodeAmbientOcclusion')
            nodeAO.inputs["Distance"].default_value = 0.8
            nodeMix = newMat.node_tree.nodes.new(type='ShaderNodeMixRGB')
            nodeMix.blend_type = 'MULTIPLY'
            nodeMix.inputs["Fac"].default_value = 0.8
            
            nodeImg.location = (-900, 325)
            nodeBevel.location = (-200, -300)
            nodeBump1.location = (-400, -300)
            nodeBump2.location = (-600, -100)
            nodeMusgrave.location = (-600, -300)
            nodeTexCoord.location = (-800, -300)
            nodeAO.location = (-800, 625)
            nodeMix.location = (-400, 625)
            
            newMat.node_tree.links.new(nodeBevel.outputs["Normal"], nodePbr.inputs["Normal"])
            newMat.node_tree.links.new(nodeBump1.outputs["Normal"], nodeBevel.inputs["Normal"])
            newMat.node_tree.links.new(nodeMusgrave.outputs["Fac"], nodeBump1.inputs["Height"])
            newMat.node_tree.links.new(nodeBump2.outputs["Normal"], nodeBump1.inputs["Normal"])
            newMat.node_tree.links.new(nodeImg.outputs["Color"], nodeBump2.inputs["Height"])
            newMat.node_tree.links.new(nodeTexCoord.outputs["Object"], nodeMusgrave.inputs["Vector"])
            
            newMat.node_tree.links.new(nodeAO.outputs["Color"], nodeMix.inputs["Color2"])
            if self.shadeToVertexColors:
                newMat.node_tree.links.new(nodeAttrMix.outputs["Color"], nodeMix.inputs["Color1"])
            else:
                newMat.node_tree.links.new(nodeImg.outputs["Color"], nodeMix.inputs["Color1"])
            newMat.node_tree.links.new(nodeMix.outputs["Color"], nodePbr.inputs["Base Color"])
        
        return newMat

    def getMaterial(self, picnum, sidedness=Sidedness.EITHER, alphaMode=AlphaMode.MASKED, opacity=1.0):
        existingMat, entry, key = self.getMaterialSource(picnum, sidedness, alphaMode, opacity)
        ## Different reused images may have different dimensions/content even
        ## for the same tile. Do not merge those materials.
        cacheKey = (*key, entry.image)
        if cacheKey not in self.materialDict:
            self.materialDict[cacheKey] = self.__createMaterial(key, existingMat, entry)
        return self.materialDict[cacheKey]

    def getPicnumEntry(self, *materialArgs) -> Optional[PicnumEntry]:
        return self.getMaterialSource(*materialArgs)[1]

    def hasTexture(self, *materialArgs) -> bool:
        return self.getPicnumEntry(*materialArgs).image is not None

    def getDimensions(self, *materialArgs):
        entry = self.getPicnumEntry(*materialArgs)
        return entry.image.size if entry.image is not None else TextureImporter.DEFAULT_TILE_DIM
