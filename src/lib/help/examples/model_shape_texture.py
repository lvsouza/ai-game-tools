"""Shape -> texture using source_job -> cleanup."""
import aigametools

shape = aigametools.model3d.shape(
    image="input.png",
    mode="shape",
    steps=8,
    quiet=True,
)
textured = aigametools.model3d.texture(
    source_job=shape.id,
    seed=42,
    steps=8,
    quiet=True,
)
clean = aigametools.mesh.cleanup(mesh=textured.artifacts[0].path, quiet=True)
print("shape:", shape.status, shape.artifacts[0].name)
print("texture:", textured.status, textured.artifacts[0].name)
print("clean:", clean.status, clean.artifacts[0].name)
