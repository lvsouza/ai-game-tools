//! The tool contract (`tools.json`) and the CLI-to-API argument translation.

use std::collections::{BTreeMap, HashSet};

use anyhow::{bail, Result};
use serde::Deserialize;
use serde_json::{Map, Value};

pub const TOOLS_JSON: &str =
    include_str!(concat!(env!("CARGO_MANIFEST_DIR"), "/../lib/tools.json"));

#[derive(Deserialize, Clone, Debug)]
pub struct ToolsConfig {
    #[serde(default)]
    pub tools: BTreeMap<String, ToolConfig>,
}

#[derive(Deserialize, Clone, Debug, Default)]
pub struct ToolConfig {
    #[serde(default)]
    pub label: Option<String>,
    #[serde(default)]
    pub description: Option<String>,
    #[serde(default)]
    pub category: Option<String>,
    #[serde(default)]
    pub stage: Option<String>,
    #[serde(default)]
    pub advanced: Option<bool>,
    #[serde(default)]
    pub server_executable: Option<bool>,
    #[serde(default)]
    pub fields: Vec<Field>,
    #[serde(default)]
    pub output: Option<OutputConfig>,
    #[serde(default)]
    pub ui: Option<UiConfig>,
    #[serde(default)]
    pub exec: Option<ExecConfig>,
    #[serde(default)]
    pub pipeline: Option<Vec<PipelineStep>>,
    #[serde(default)]
    pub artifacts: Option<Vec<ArtifactConfig>>,
    #[serde(default)]
    pub docs: Option<DocsConfig>,
}

#[derive(Deserialize, Clone, Debug)]
pub struct Field {
    pub name: String,
    #[serde(rename = "type", default = "default_kind")]
    pub kind: String,
    #[serde(default)]
    pub arg: Option<String>,
    #[serde(default)]
    pub positional: Option<bool>,
    #[serde(default)]
    pub required: Option<bool>,
    #[serde(default)]
    pub label: Option<String>,
    #[serde(default)]
    pub repeat: Option<bool>,
    #[serde(default)]
    pub help: Option<String>,
    #[serde(default)]
    pub tooltip: Option<String>,
    #[serde(default)]
    pub placeholder: Option<String>,
    #[serde(default)]
    pub default: Option<Value>,
    #[serde(default)]
    pub min: Option<Value>,
    #[serde(default)]
    pub max: Option<Value>,
    #[serde(default)]
    pub step: Option<Value>,
    #[serde(default)]
    pub options: Option<Vec<Value>>,
    #[serde(default, rename = "optionLabels")]
    pub option_labels: BTreeMap<String, String>,
    #[serde(default)]
    pub datalist: Vec<String>,
    #[serde(default)]
    pub accept: Option<String>,
    #[serde(default)]
    pub requires_capabilities: Vec<String>,
    #[serde(default)]
    pub group: Option<String>,
    #[serde(default)]
    pub hidden: Option<bool>,
    #[serde(default)]
    pub value_prefix: Option<String>,
    #[serde(default)]
    pub false_arg: Option<String>,
    #[serde(default)]
    pub omit_true: Option<bool>,
}

fn default_kind() -> String {
    "text".to_string()
}

#[derive(Deserialize, Clone, Debug, Default)]
pub struct OutputConfig {
    #[serde(default)]
    pub arg: Option<String>,
    #[serde(default)]
    pub ext: Option<String>,
    #[serde(default)]
    pub glob: Option<String>,
    #[serde(default)]
    pub globs: Vec<String>,
    #[serde(default)]
    pub ext_field: Option<String>,
    #[serde(default)]
    pub none: Option<bool>,
}

#[derive(Deserialize, Clone, Debug, Default)]
pub struct UiConfig {
    #[serde(default)]
    pub client: Option<bool>,
    #[serde(default)]
    pub tagline: Option<String>,
    #[serde(default)]
    pub source: Option<SourceConfig>,
}

#[derive(Deserialize, Clone, Debug, Default)]
pub struct SourceConfig {
    #[serde(default)]
    pub label: Option<String>,
    #[serde(default)]
    pub url: Option<String>,
}

#[derive(Deserialize, Clone, Debug, Default)]
pub struct ExecConfig {
    #[serde(default)]
    pub tool: Option<String>,
    #[serde(default)]
    pub args: Option<Vec<String>>,
}

#[derive(Deserialize, Clone, Debug, Default)]
pub struct PipelineStep {
    #[serde(default)]
    pub when: Option<Value>,
    #[serde(default)]
    pub when_in: Option<Value>,
    #[serde(default)]
    pub when_file: Option<String>,
    #[serde(default)]
    pub when_false: Option<String>,
    #[serde(default)]
    pub exec: Option<ExecConfig>,
    #[serde(default)]
    pub output: Option<OutputConfig>,
}

#[derive(Deserialize, Clone, Debug, Default)]
pub struct ArtifactConfig {
    #[serde(rename = "type", default)]
    pub kind: Option<String>,
    #[serde(default)]
    pub glob: Option<String>,
    #[serde(default)]
    pub internal: Option<bool>,
    #[serde(default)]
    pub role: Option<String>,
}

#[derive(Deserialize, Clone, Debug, Default)]
pub struct DocsConfig {
    #[serde(default)]
    pub notes: Vec<String>,
    #[serde(default)]
    pub examples: Vec<ToolExample>,
    #[serde(default)]
    pub see_also: Vec<String>,
}

#[derive(Deserialize, Clone, Debug, Default)]
pub struct ToolExample {
    #[serde(default)]
    pub title: String,
    #[serde(default)]
    pub cli: Option<String>,
    #[serde(default)]
    pub python: Option<String>,
    #[serde(default)]
    pub advanced: Option<String>,
}

impl ToolConfig {
    pub fn is_client_side(&self) -> bool {
        self.ui.as_ref().and_then(|ui| ui.client).unwrap_or(false)
            && !self.server_executable.unwrap_or(false)
    }

    pub fn output_flags(&self) -> HashSet<String> {
        let mut flags = HashSet::new();
        let arg = self
            .output
            .as_ref()
            .and_then(|output| output.arg.clone())
            .unwrap_or_else(|| "-o".to_string());
        for flag in [arg, "--output".to_string(), "--output-file".to_string()] {
            flags.insert(flag);
        }
        flags
    }
}

pub fn load() -> Result<ToolsConfig> {
    serde_json::from_str(TOOLS_JSON).map_err(Into::into)
}

#[derive(Debug, Default)]
pub struct Parsed {
    pub values: Map<String, Value>,
    pub advanced: Vec<String>,
    pub output: Option<String>,
    pub extras: Vec<String>,
}

fn coerce(field: &Field, raw: &str) -> Value {
    match field.kind.as_str() {
        "integer" => raw
            .parse::<i64>()
            .map(Value::from)
            .unwrap_or_else(|_| Value::String(raw.to_string())),
        "number" => raw
            .parse::<f64>()
            .map(Value::from)
            .unwrap_or_else(|_| Value::String(raw.to_string())),
        "checkbox" => Value::Bool(true),
        _ => Value::String(raw.to_string()),
    }
}

fn insert_value(values: &mut Map<String, Value>, name: &str, value: Value) {
    match values.get_mut(name) {
        Some(Value::Array(items)) => items.push(value),
        Some(existing) => {
            let first = existing.take();
            *existing = Value::Array(vec![first, value]);
        }
        None => {
            values.insert(name.to_string(), value);
        }
    }
}

/// Parses the tool arguments (the action token already removed).
pub fn parse(tool: &ToolConfig, args: &[String]) -> Result<Parsed> {
    let by_arg: BTreeMap<&str, &Field> = tool
        .fields
        .iter()
        .filter_map(|field| field.arg.as_deref().map(|arg| (arg, field)))
        .collect();
    let output_flags = tool.output_flags();
    let mut parsed = Parsed::default();
    let mut positional: Vec<String> = Vec::new();
    let mut index = 0;
    while index < args.len() {
        let token = args[index].clone();
        if token == "--" {
            positional.extend(args[index + 1..].iter().cloned());
            break;
        }
        if token.starts_with('-') && token != "-" {
            let (flag, inline) = match token.split_once('=') {
                Some((flag, value)) => (flag, Some(value.to_string())),
                None => (token.as_str(), None),
            };
            if let Some(field) = by_arg.get(flag) {
                let name = field.name.clone();
                if field.kind == "checkbox" {
                    parsed.values.insert(name, Value::Bool(true));
                } else if let Some(value) = inline {
                    insert_value(&mut parsed.values, &name, coerce(field, &value));
                } else if index + 1 < args.len() {
                    index += 1;
                    let value = args[index].clone();
                    insert_value(&mut parsed.values, &name, coerce(field, &value));
                } else {
                    bail!("missing value for {flag}");
                }
            } else if output_flags.contains(flag) {
                if let Some(value) = inline {
                    parsed.output = Some(value);
                } else if index + 1 < args.len() {
                    index += 1;
                    parsed.output = Some(args[index].clone());
                } else {
                    bail!("missing value for {flag}");
                }
            } else {
                parsed.advanced.push(token);
                if inline.is_none() && index + 1 < args.len() && !args[index + 1].starts_with('-') {
                    index += 1;
                    parsed.advanced.push(args[index].clone());
                }
            }
            index += 1;
            continue;
        }
        positional.push(token);
        index += 1;
    }

    let positional_fields: Vec<&Field> = tool
        .fields
        .iter()
        .filter(|field| field.positional.unwrap_or(false))
        .collect();
    for (field, raw) in positional_fields.iter().zip(positional.iter()) {
        insert_value(&mut parsed.values, &field.name, coerce(field, raw));
    }
    if positional.len() > positional_fields.len() {
        parsed.extras = positional[positional_fields.len()..].to_vec();
    }

    for field in &tool.fields {
        if field.required.unwrap_or(false) && !parsed.values.contains_key(&field.name) {
            bail!("missing required field: {}", field.name);
        }
    }
    Ok(parsed)
}

pub fn type_label(field: &Field) -> &'static str {
    match field.kind.as_str() {
        "file" => "FILE",
        "job" => "JOB",
        "number" => "NUMBER",
        "integer" => "N",
        "checkbox" => "",
        "select" => "VALUE",
        "textarea" => "TEXT",
        _ => "TEXT",
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn tool(id: &str) -> ToolConfig {
        load().unwrap().tools.remove(id).unwrap()
    }

    fn parse_str(tool_id: &str, args: &[&str]) -> Parsed {
        let args: Vec<String> = args.iter().map(|arg| arg.to_string()).collect();
        parse(&tool(tool_id), &args).unwrap()
    }

    #[test]
    fn parses_flags_and_positional_files() {
        let parsed = parse_str(
            "image.create",
            &["--prompt", "a fox", "--steps", "4", "-o", "fox.png"],
        );
        assert_eq!(parsed.values.get("prompt").unwrap(), "a fox");
        assert_eq!(parsed.values.get("steps").unwrap(), 4);
        assert_eq!(parsed.output.as_deref(), Some("fox.png"));

        let parsed = parse_str("model3d.create", &["photo.png", "--pipeline", "512"]);
        assert_eq!(parsed.values.get("image").unwrap(), "photo.png");
        assert_eq!(parsed.values.get("pipeline").unwrap(), "512");
    }

    #[test]
    fn unknown_flags_are_forwarded_as_advanced() {
        let parsed = parse_str(
            "image.create",
            &["--prompt", "x", "--custom", "7", "--other"],
        );
        assert_eq!(parsed.advanced, vec!["--custom", "7", "--other"]);
    }

    #[test]
    fn checkbox_and_inline_values() {
        let parsed = parse_str("image.create", &["--prompt=x", "--vae-tiling"]);
        assert_eq!(parsed.values.get("prompt").unwrap(), "x");
        assert_eq!(parsed.values.get("vae_tiling").unwrap(), true);
    }

    #[test]
    fn repeatable_animation_flags_accumulate() {
        let parsed = parse_str(
            "animation.ardy",
            &[
                "hero.glb",
                "--animation",
                "Idle=A person stands.",
                "--animation",
                "Walk=A person walks.|A person turns.",
            ],
        );
        let values = parsed.values.get("animation").unwrap().as_array().unwrap();
        assert_eq!(values.len(), 2);
        assert_eq!(values[0], "Idle=A person stands.");
        assert_eq!(values[1], "Walk=A person walks.|A person turns.");
    }

    #[test]
    fn missing_required_field_is_reported() {
        let result = parse(&tool("image.create"), &[]);
        assert!(result.is_err());
    }

    #[test]
    fn tools_json_covers_every_command() {
        let config = load().unwrap();
        for spec in crate::commands::COMMANDS {
            let tool = config.tools.get(spec.tool).expect(spec.tool);
            assert!(!tool.fields.is_empty(), "{} has no fields", spec.tool);
        }
    }
}
