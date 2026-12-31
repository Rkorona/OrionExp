//! Safe, marker-file-based Root module listing and state management.
//! Never executes module scripts and never touches /system.

use serde_json::{json, Value};
use std::{collections::HashMap, fs, path::Path};

fn parse_prop(text: &str) -> HashMap<&str, &str> {
    text.lines()
        .filter_map(|line| {
            let trimmed = line.trim();
            if trimmed.is_empty() || trimmed.starts_with('#') {
                return None;
            }
            let (k, v) = trimmed.split_once('=')?;
            Some((k.trim(), v.trim()))
        })
        .collect()
}

pub fn valid_id(id: &str) -> bool {
    !id.is_empty()
        && id.len() <= 128
        && !id.contains("..")
        && id
            .bytes()
            .all(|b| b.is_ascii_alphanumeric() || matches!(b, b'_' | b'-' | b'.'))
}

pub fn list(dir: &Path) -> Value {
    let Ok(entries) = fs::read_dir(dir) else {
        return json!({ "modules": [] });
    };
    let mut modules: Vec<Value> = entries
        .flatten()
        .filter_map(|entry| {
            let path = entry.path();
            if !path.is_dir() {
                return None;
            }
            let text = fs::read_to_string(path.join("module.prop")).ok()?;
            let prop = parse_prop(&text);
            let id = prop.get("id")?.to_string();
            let disabled = path.join("disable").exists();
            let pending_remove = path.join("remove").exists();
            Some(json!({
                "id": id,
                "name": prop.get("name").copied(),
                "version": prop.get("version").copied(),
                "versionCode": prop.get("versionCode").copied(),
                "author": prop.get("author").copied(),
                "description": prop.get("description").copied(),
                "enabled": !disabled && !pending_remove,
                "disabled": disabled,
                "pendingRemove": pending_remove,
            }))
        })
        .collect();
    modules.sort_by_key(|m| m["id"].as_str().unwrap_or("").to_string());
    json!({ "modules": modules })
}

pub fn set_state(dir: &Path, id: &str, action: &str) -> Result<Value, String> {
    if !valid_id(id) {
        return Err("invalid module id".into());
    }
    let path = dir.join(id);
    if !path.is_dir() || !path.join("module.prop").is_file() {
        return Err(format!("module not found: {id}"));
    }
    let disable_flag = path.join("disable");
    let remove_flag = path.join("remove");
    match action {
        "disable" => {
            fs::write(&disable_flag, "").map_err(|e| format!("cannot write disable flag: {e}"))?;
        }
        "enable" => {
            if disable_flag.exists() {
                fs::remove_file(&disable_flag)
                    .map_err(|e| format!("cannot remove disable flag: {e}"))?;
            }
        }
        "remove" => {
            fs::write(&remove_flag, "").map_err(|e| format!("cannot write remove flag: {e}"))?;
        }
        "rollback" => {
            if remove_flag.exists() {
                fs::remove_file(&remove_flag)
                    .map_err(|e| format!("cannot remove pending removal flag: {e}"))?;
            }
            if disable_flag.exists() {
                fs::remove_file(&disable_flag)
                    .map_err(|e| format!("cannot remove disable flag: {e}"))?;
            }
        }
        _ => return Err(format!("unknown action: {action}")),
    }
    let disabled = disable_flag.exists();
    let pending_remove = remove_flag.exists();
    Ok(json!({
        "id": id,
        "action": action,
        "enabled": !disabled && !pending_remove,
        "disabled": disabled,
        "pendingRemove": pending_remove,
        "requiresReboot": true,
    }))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn validates_module_ids() {
        assert!(valid_id("orion_expansion"));
        assert!(valid_id("my-mod.v2"));
        for bad in ["", "../evil", "a/b", "a b", ".hidden..bad"] {
            assert!(!valid_id(bad), "expected invalid: {bad}");
        }
    }

    #[test]
    fn lists_and_transitions_module_state_via_flags() {
        let dir = crate::tests::temp("modules");
        let mod_dir = dir.join("demo_mod");
        fs::create_dir_all(&mod_dir).unwrap();
        fs::write(
            mod_dir.join("module.prop"),
            "# comment\nid=demo_mod\nname=Demo\nversion=1.0\n",
        )
        .unwrap();

        let listed = list(&dir);
        assert_eq!(listed["modules"].as_array().unwrap().len(), 1);
        assert_eq!(listed["modules"][0]["enabled"], true);

        let dis = set_state(&dir, "demo_mod", "disable").unwrap();
        assert_eq!(dis["disabled"], true);
        assert_eq!(dis["enabled"], false);
        assert_eq!(dis["requiresReboot"], true);

        let rem = set_state(&dir, "demo_mod", "remove").unwrap();
        assert_eq!(rem["pendingRemove"], true);

        let rb = set_state(&dir, "demo_mod", "rollback").unwrap();
        assert_eq!(rb["pendingRemove"], false);
        assert_eq!(rb["disabled"], false);
        assert_eq!(rb["enabled"], true);

        assert!(set_state(&dir, "../etc", "disable").is_err());
        assert!(set_state(&dir, "missing_mod", "enable").is_err());

        let _ = fs::remove_dir_all(&dir);
    }
}
