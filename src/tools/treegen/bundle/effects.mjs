import * as T from 'three'
import { assetCatalog } from './.upstream/v2.22.0/src/catalog.js'
import { isRigid } from './.upstream/v2.22.0/src/nature/catalog.js'
import { effectMaterials } from './.upstream/v2.22.0/editor/effect-material.js'
import { effectParticles } from './.upstream/v2.22.0/editor/effect-particles.js'

// Each capture owns its clocks, particle buffers and material variants.
export function effectLayer() {
  const groups = Array.from({ length: 3 }, () => ({ value: new T.Vector4(0, 0, 0, 0) }))
  const uniforms = {
    fxSeason: groups[0],
    fxAir: groups[1],
    fxHarm: groups[2],
    fxPlant: { value: new T.Vector4() },
    fxWoody: { value: 0 },
    fxExtent: { value: 1 },
    fxRoot: { value: new T.Vector3() },
    fxHeight: { value: 1 },
    fxStride: { value: 0 },
    fxTime: { value: 2 },
    fxCycle: { value: new T.Vector2() },
  }
  const materials = effectMaterials(uniforms)
  let geometry, particles
  function bind(tree, model) {
    const crown = tree.children[1].geometry
    if (geometry !== crown) {
      geometry = crown
      particles?.dispose()
      particles = effectParticles(tree, uniforms)
      const item = assetCatalog.find((s) => s.name === tree.recipe.species)
      const size = tree.bounds.getSize(new T.Vector3())
      uniforms.fxExtent.value = Math.max(0.001, size.x, size.y, size.z)
      uniforms.fxHeight.value = size.y / uniforms.fxExtent.value
      tree.bounds.getCenter(uniforms.fxRoot.value).y = tree.bounds.min.y
      const evergreen =
        item.tags.includes('evergreen') ||
        (item.tags.includes('conifer') && !item.tags.includes('deciduous'))
      uniforms.fxWoody.value = Number(item.isTree || item.kind === 'shrub')
      const hasLeaves = crown.index.count > 0 && !isRigid(tree.recipe)
      uniforms.fxPlant.value.set(
        Number(item.isTree && !evergreen),
        Number(evergreen),
        Number(!isRigid(tree.recipe)),
        Number(hasLeaves),
      )
    }
    // Cards and whole plants share one or more large patches. Use a spatial
    // mask there rather than dropping a complete patch with a single leaf.
    const leaf = model.children[1]?.geometry
    const stride =
      leaf &&
      !tree.recipe.asset &&
      !tree.recipe.planes &&
      (leaf.userData.bladeStride ?? leaf.attributes.position.count / model.stats.leaves)
    uniforms.fxStride.value = Number.isInteger(stride) ? stride : 0
  }
  return {
    groups,
    uniforms,
    materials,
    bind,
    get particles() {
      return particles
    },
    dispose() {
      particles?.dispose()
      particles = null
      geometry = null
      materials.dispose()
    },
  }
}
