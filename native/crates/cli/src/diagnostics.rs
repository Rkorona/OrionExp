//! Read-only device report. Unknown values are `null`; nothing is guessed.
//! No serial numbers, accounts or other identifiers are collected.

use serde_json::{json, Map, Value};
use std::{collections::HashMap, fs, path::Path, process::Command};

/// Runs a fixed program with fixed arguments and returns trimmed stdout on success.
pub fn run(program: &str, args: &[&str]) -> Option<String> {
    let out = Command::new(program).args(args).output().ok()?;
    let text = String::from_utf8_lossy(&out.stdout).trim().to_string();
    (out.status.success() && !text.is_empty()).then_some(text)
}

fn parse_prop(text: &str) -> HashMap<&str, &str> {
    text.lines()
        .filter_map(|line| line.split_once('='))
        .map(|(k, v)| (k.trim(), v.trim()))
        .collect()
}

/// Installed Zygisk / LSPosed modules, matched by id or name.
pub fn framework_modules(dir: &Path) -> Vec<Value> {
    let Ok(entries) = fs::read_dir(dir) else {
        return Vec::new();
    };
    let mut found: Vec<Value> = entries
        .flatten()
        .filter_map(|entry| {
            let path = entry.path();
            let text = fs::read_to_string(path.join("module.prop")).ok()?;
            let prop = parse_prop(&text);
            let key = format!("{} {}", prop.get("id")?, prop.get("name").unwrap_or(&"")).to_lowercase();
            if !["zygisk", "lsposed"].iter().any(|word| key.contains(word)) {
                return None;
            }
            Some(json!({
                "id": prop.get("id"),
                "name": prop.get("name"),
                "version": prop.get("version"),
                "versionCode": prop.get("versionCode"),
                "enabled": !path.join("disable").exists() && !path.join("remove").exists(),
            }))
        })
        .collect();
    found.sort_by_key(|m| m["id"].as_str().unwrap_or("").to_string());
    found
}

/// Parses the data line of `df -k <path>` into (total, available) KiB.
fn parse_df(text: &str) -> Option<(u64, u64)> {
    let fields: Vec<&str> = text.lines().skip(1).flat_map(str::split_whitespace).collect();
    Some((fields.get(1)?.parse().ok()?, fields.get(3)?.parse().ok()?))
}

fn effective_uid() -> Option<u32> {
    let status = fs::read_to_string("/proc/self/status").ok()?;
    let line = status.lines().find_map(|l| l.strip_prefix("Uid:"))?;
    line.split_whitespace().nth(1)?.parse().ok()
}

pub fn collect() -> Value {
    let prop = |name: &str| run("getprop", &[name]);
    let mut android = Map::new();
    for (key, name) in [
        ("apiLevel", "ro.build.version.sdk"),
        ("release", "ro.build.version.release"),
        ("securityPatch", "ro.build.version.security_patch"),
        ("model", "ro.product.model"),
        ("abiList", "ro.product.cpu.abilist"),
    ] {
        android.insert(key.into(), json!(prop(name)));
    }
    let uid = effective_uid();
    let ksud = |args: &[&str]| run("/data/adb/ksud", args);
    let storage = run("df", &["-k", "/data"]).and_then(|t| parse_df(&t));
    json!({
        "schemaVersion": 1,
        "orionctlVersion": env!("CARGO_PKG_VERSION"),
        "isRoot": uid == Some(0),
        "android": android,
        "kernel": fs::read_to_string("/proc/sys/kernel/osrelease").ok().map(|s| s.trim().to_string()),
        "selinux": run("getenforce", &[]),
        "kernelsu": {
            "ksudVersion": ksud(&["-V"]),
            "kernelVersion": ksud(&["debug", "version"]),
        },
        "frameworkModules": framework_modules(Path::new("/data/adb/modules")),
        "dataStorageKiB": storage.map(|(total, available)| json!({"total": total, "available": available})),
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parses_df() {
        let text = "Filesystem 1K-blocks Used Available Use% Mounted on\n/dev/block/dm-9 1000 400 600 40% /data";
        assert_eq!(parse_df(text), Some((1000, 600)));
        assert_eq!(parse_df("garbage"), None);
    }

    #[test]
    fn lists_only_framework_modules_with_state() {
        let dir = std::env::temp_dir().join(format!("orionctl-test-{}", std::process::id()));
        for (name, prop) in [
            ("zygisksu", "id=zygisksu\nname=Zygisk Next\nversion=1.5"),
            ("other", "id=other\nname=Other"),
        ] {
            fs::create_dir_all(dir.join(name)).unwrap();
            fs::write(dir.join(name).join("module.prop"), prop).unwrap();
        }
        fs::write(dir.join("zygisksu/disable"), "").unwrap();
        let found = framework_modules(&dir);
        fs::remove_dir_all(&dir).unwrap();
        assert_eq!(found.len(), 1);
        assert_eq!(found[0]["version"], "1.5");
        assert_eq!(found[0]["enabled"], false);
    }
}
