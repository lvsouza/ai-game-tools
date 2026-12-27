//! The tool contract (`tools.json`) schema used by the help renderer.

use std::collections::BTreeMap;

use anyhow::Result;
use serde::Deserialize;
use serde_json::Value;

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
}

#[derive(Deserialize, Clone, Debug, Default)]
pub struct PipelineStep {
    #[serde(default)]
    pub exec: Option<ExecConfig>,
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
    pub python: Option<String>,
    #[serde(default)]
    pub advanced: Option<String>,
}

impl ToolConfig {
    pub fn is_client_side(&self) -> bool {
        self.ui.as_ref().and_then(|ui| ui.client).unwrap_or(false)
            && !self.server_executable.unwrap_or(false)
    }
}

pub fn load() -> Result<ToolsConfig> {
    serde_json::from_str(TOOLS_JSON).map_err(Into::into)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn tools_contract_examples_are_python_only() {
        let raw: Value = serde_json::from_str(TOOLS_JSON).unwrap();
        for (id, tool) in raw["tools"].as_object().unwrap() {
            let docs = tool.get("docs").and_then(Value::as_object);
            let Some(examples) = docs.and_then(|docs| docs.get("examples")).and_then(Value::as_array)
            else {
                continue;
            };
            for example in examples {
                assert!(
                    example.get("cli").is_none(),
                    "CLI example still present for {id}"
                );
            }
        }
    }
}
