"""Generate trees with TreeGen Studio and export multiple operations."""
import aigametools

aigametools.deps.ensure("treegen", parts="runtime")

species = aigametools.vegetation.catalog(query="oak", kind="tree")[:2]
print("species:", [item["name"] for item in species])
controls = aigametools.vegetation.schema("English Oak")
print("lod defaults:", controls["lod"]["defaults"])

job = aigametools.vegetation.tree(
    species="English Oak",
    seed=42,
    height=12,
    variant="old",
    growth={"age": 80, "soil": "loam", "wind": 40},
    exports=["glb", "lods", "engine", "maps", "leaves"],
    options={
        "lod": {"profile": "game", "count": 3, "collision": "branches"},
        "engine": {"collision": "branches", "wind": {"strength": 0.8}},
    },
    quiet=True,
)
print("job:", job.status, [(artifact.name, artifact.path) for artifact in job.artifacts])

rig = aigametools.vegetation.rig(
    job=job,
    max_bones=32,
    profile="game",
    wind_clip=True,
    wind={"strength": 0.2, "speed": 0.5, "direction": 30},
    quiet=True,
)
print("rig:", rig.status, [(artifact.name, artifact.type) for artifact in rig.artifacts])
