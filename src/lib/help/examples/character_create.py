import aigametools

aigametools.deps.ensure("character")

catalog = aigametools.character.catalog()
print("GNM", catalog["gnm_version"], "variants:", ", ".join(catalog["variants"]))
print("Presets:", ", ".join(item["id"] for item in aigametools.character.presets()))

job = aigametools.character.create(
    preset="athletic",
    seed=7,
    height=1.82,
    build=1.35,
    face=1.0,
    expression="happy",
    skin_tone="olive",
    eye_color="brown",
    exports=["glb"],
)
print(job.status, [(a.name, a.capabilities) for a in job.artifacts])

primary = next(a for a in job.artifacts if a.primary)
print("primary:", primary.name, primary.path, primary.capabilities)

head = aigametools.character.create(
    variant="head",
    seed=11,
    gender="female",
    ethnicity="asian",
    expression="smile_wide",
    skin_tone="light",
    eye_color="brown",
    exports=["glb"],
)
print(head.status, [a.name for a in head.artifacts])
