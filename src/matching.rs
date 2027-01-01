//! Argument comparison rules. Mirrors `sdk/flowreplay/matching.py`;
//! both are tested against `tests/matching_cases.json`.

use std::collections::{BTreeSet, HashMap};
use std::path::Path;

use anyhow::{Context, Result, bail};
use serde_json::Value;

#[derive(Default)]
pub struct Config {
    pub fuzzy: bool,
    tools: HashMap<String, Rules>,
}

#[derive(Default)]
struct Rules {
    required: Vec<String>,
    ignore: Vec<String>,
}

impl Config {
    /// A missing file means the defaults: strict, compare everything.
    pub fn load(path: &Path) -> Result<Self> {
        if !path.exists() {
            return Ok(Self::default());
        }
        let text = std::fs::read_to_string(path)?;
        let value: toml::Value =
            toml::from_str(&text).with_context(|| format!("invalid {}", path.display()))?;
        Self::from_json(&serde_json::to_value(value)?)
    }

    pub fn from_json(value: &Value) -> Result<Self> {
        let matching = &value["matching"];
        let fuzzy = match matching["mode"].as_str().unwrap_or("strict") {
            "strict" => false,
            "fuzzy" => true,
            other => bail!("unknown matching mode: {other}"),
        };
        let mut tools = HashMap::new();
        if let Some(table) = matching["tools"].as_object() {
            for (tool, table) in table {
                let mut rules = Rules::default();
                let Some(table) = table.as_object() else {
                    bail!("{tool}: rules must be a table");
                };
                for (key, value) in table {
                    let fields = value
                        .as_array()
                        .and_then(|a| a.iter().map(|f| f.as_str().map(String::from)).collect())
                        .with_context(|| format!("{tool}.{key} must be a list of field names"))?;
                    match key.as_str() {
                        "required" => rules.required = fields,
                        "ignore" => rules.ignore = fields,
                        _ => bail!("{tool}: unknown rule '{key}'"),
                    }
                }
                tools.insert(tool.clone(), rules);
            }
        }
        Ok(Self { fuzzy, tools })
    }

    /// Arguments (or required paths) that differ between two calls to `tool`.
    pub fn differing_fields(&self, tool: &str, a: &Value, b: &Value) -> Vec<String> {
        let rules = self.tools.get(tool);
        let ignore: &[String] = rules.map_or(&[], |r| &r.ignore);
        let keys: BTreeSet<&String> = match rules {
            Some(r) if self.fuzzy && !r.required.is_empty() => r.required.iter().collect(),
            _ => [a, b]
                .iter()
                .filter_map(|v| v.as_object())
                .flat_map(|o| o.keys())
                .filter(|k| !ignore.contains(k))
                .collect(),
        };
        keys.into_iter()
            .filter(|k| match (lookup(a, k), lookup(b, k)) {
                (Some(x), Some(y)) => {
                    let below = format!("{k}.");
                    !same(
                        &without(x, ignore, &below),
                        &without(y, ignore, &below),
                        self.fuzzy,
                    )
                }
                (None, None) => false,
                _ => true,
            })
            .cloned()
            .collect()
    }
}

/// `value` minus the object keys whose full path is in `ignore`. Arrays are not traversed.
fn without(value: &Value, ignore: &[String], prefix: &str) -> Value {
    let Some(object) = value.as_object() else {
        return value.clone();
    };
    object
        .iter()
        .filter_map(|(key, item)| {
            let path = format!("{prefix}{key}");
            (!ignore.contains(&path))
                .then(|| (key.clone(), without(item, ignore, &format!("{path}."))))
        })
        .collect::<serde_json::Map<_, _>>()
        .into()
}

/// Follows a dotted path. A key that literally contains the dots wins.
pub fn lookup<'a>(value: &'a Value, path: &str) -> Option<&'a Value> {
    value
        .get(path)
        .or_else(|| path.split('.').try_fold(value, |v, part| v.get(part)))
}

pub fn same(a: &Value, b: &Value, fuzzy: bool) -> bool {
    match (a, b) {
        (Value::Number(x), Value::Number(y)) => {
            x == y || ((x.is_f64() || y.is_f64()) && x.as_f64() == y.as_f64())
        }
        (Value::String(x), Value::String(y)) if fuzzy => normalize(x) == normalize(y),
        (Value::Array(x), Value::Array(y)) => {
            x.len() == y.len() && x.iter().zip(y).all(|(x, y)| same(x, y, fuzzy))
        }
        (Value::Object(x), Value::Object(y)) => {
            x.len() == y.len()
                && x.iter()
                    .all(|(k, v)| y.get(k).is_some_and(|w| same(v, w, fuzzy)))
        }
        _ => a == b,
    }
}

fn normalize(text: &str) -> String {
    text.split_whitespace()
        .collect::<Vec<_>>()
        .join(" ")
        .to_lowercase()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn shared_cases() {
        let cases: Value =
            serde_json::from_str(include_str!("../tests/matching_cases.json")).unwrap();
        for case in cases.as_array().unwrap() {
            let config = Config::from_json(&case["config"]).unwrap();
            let fields = config.differing_fields("t", &case["a"], &case["b"]);
            assert_eq!(fields.is_empty(), case["match"], "{}", case["name"]);
        }
    }

    #[test]
    fn rejects_invalid_rules() {
        for rules in [r#"{"required": "query"}"#, r#"{"ignored": ["note"]}"#] {
            let text = format!(r#"{{"matching": {{"tools": {{"t": {rules}}}}}}}"#);
            assert!(Config::from_json(&serde_json::from_str(&text).unwrap()).is_err());
        }
    }
}
