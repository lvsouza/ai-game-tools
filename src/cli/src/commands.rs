//! Command tree: CLI group/action to `tools.json` tool id.

pub struct CommandSpec {
    pub group: &'static str,
    pub action: &'static str,
    pub tool: &'static str,
    pub aliases: &'static [&'static str],
}

pub const GROUPS: &[&str] = &["audio", "image", "model3d", "mesh", "rig", "animation", "vegetation"];

pub const COMMANDS: &[CommandSpec] = &[
    CommandSpec {
        group: "audio",
        action: "speak",
        tool: "audio.speak",
        aliases: &["say", "tts"],
    },
    CommandSpec {
        group: "audio",
        action: "music",
        tool: "audio.music",
        aliases: &["ttm", "text-to-music"],
    },
    CommandSpec {
        group: "audio",
        action: "effect",
        tool: "audio.effect",
        aliases: &["sfx", "sound-effect"],
    },
    CommandSpec {
        group: "audio",
        action: "editor",
        tool: "audio.editor",
        aliases: &["edit", "trim"],
    },
    CommandSpec {
        group: "image",
        action: "create",
        tool: "image.create",
        aliases: &["generate", "gen", "t2i"],
    },
    CommandSpec {
        group: "image",
        action: "edit",
        tool: "image.edit",
        aliases: &["i2i", "inpaint"],
    },
    CommandSpec {
        group: "model3d",
        action: "create",
        tool: "model3d.create",
        aliases: &["generate", "gen"],
    },
    CommandSpec {
        group: "model3d",
        action: "shape",
        tool: "model3d.shape",
        aliases: &[],
    },
    CommandSpec {
        group: "model3d",
        action: "texture",
        tool: "model3d.texture",
        aliases: &[],
    },
    CommandSpec {
        group: "model3d",
        action: "background",
        tool: "model3d.background",
        aliases: &["cutout"],
    },
    CommandSpec {
        group: "mesh",
        action: "cleanup",
        tool: "mesh.cleanup",
        aliases: &["clean", "watertight"],
    },
    CommandSpec {
        group: "mesh",
        action: "retopo",
        tool: "mesh.retopo",
        aliases: &["remesh", "quad"],
    },
    CommandSpec {
        group: "mesh",
        action: "postprocess",
        tool: "mesh.postprocess",
        aliases: &["repair"],
    },
    CommandSpec {
        group: "mesh",
        action: "inspect",
        tool: "mesh.inspect",
        aliases: &["info", "report"],
    },
    CommandSpec {
        group: "mesh",
        action: "lod",
        tool: "mesh.lod",
        aliases: &["levels"],
    },
    CommandSpec {
        group: "mesh",
        action: "reattach",
        tool: "mesh.reattach",
        aliases: &["transfer", "rebind"],
    },
    CommandSpec {
        group: "rig",
        action: "create",
        tool: "rig.create",
        aliases: &["generate", "gen", "run", "auto"],
    },
    CommandSpec {
        group: "animation",
        action: "create",
        tool: "animation.retarget",
        aliases: &["retarget", "anim"],
    },
    CommandSpec {
        group: "animation",
        action: "ardy",
        tool: "animation.ardy",
        aliases: &["motion", "t2m"],
    },
    CommandSpec {
        group: "vegetation",
        action: "create",
        tool: "vegetation.create",
        aliases: &["tree", "asset", "nature", "plant"],
    },
    CommandSpec {
        group: "vegetation",
        action: "ground",
        tool: "vegetation.ground",
        aliases: &["grass", "tile", "grass-tile"],
    },
];

pub fn specs_for_group(group: &str) -> Vec<&'static CommandSpec> {
    COMMANDS.iter().filter(|spec| spec.group == group).collect()
}

pub fn resolve(group: &str, action: &str) -> Option<&'static CommandSpec> {
    specs_for_group(group)
        .into_iter()
        .find(|spec| spec.action == action || spec.aliases.contains(&action))
}

pub fn tool_ids_for_group(group: &str) -> Vec<&'static str> {
    specs_for_group(group)
        .into_iter()
        .map(|spec| spec.tool)
        .collect()
}
