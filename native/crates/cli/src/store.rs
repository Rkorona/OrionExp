//! Online module catalog: sync, search, download with verification, inspect, then install.
//! Installing is delegated to `ksud module install` after the user confirmed the exact ZIP.

use crate::{catalog::hex, download, modules};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::{
    fs::{self, File},
    io::Read,
    path::{Path, PathBuf},
    process::Command,
};

pub const URL: &str = "https://rkorona.github.io/OrionExp/catalog/modules.json";
const MAX_ZIP: u64 = 64 * 1024 * 1024;
const MAX_ENTRIES: usize = 2000;
const SCRIPTS: [&str; 7] = [
    "customize.sh", "post-fs-data.sh", "service.sh", "boot-completed.sh", "action.sh",
    "uninstall.sh", "META-INF/com/google/android/update-binary",
];

pub fn parse(bytes: &[u8]) -> Result<Value, String> {
    let catalog: Value = serde_json::from_slice(bytes).map_err(|_| "module catalog is not valid JSON")?;
    if catalog["schemaVersion"] != 1 || !catalog["modules"].is_array() {
        return Err("unsupported module catalog schema".into());
    }
    let content = json!({"modules": catalog["modules"]}).to_string();
    if catalog["manifest"]["sha256"].as_str() != Some(hex(&Sha256::digest(content.as_bytes())).as_str()) {
        return Err("module catalog checksum mismatch".into());
    }
    Ok(catalog)
}

pub fn load(data: &Path) -> Result<Value, String> {
    let bytes = fs::read(data.join("modules.json")).map_err(|_| "no module catalog, run module-sync first")?;
    parse(&bytes)
}

pub fn store(data: &Path, bytes: &[u8]) -> Result<Value, String> {
    let catalog = parse(bytes)?;
    let part = data.join("modules.json.part");
    fs::write(&part, bytes)
        .and_then(|()| fs::rename(&part, data.join("modules.json")))
        .map_err(|e| format!("cannot write module catalog: {e}"))?;
    Ok(json!({
        "generatedAt": catalog["generatedAt"],
        "moduleCount": catalog["modules"].as_array().map_or(0, Vec::len),
    }))
}

pub fn search(catalog: &Value, query: &str, limit: usize) -> Value {
    let needle = query.trim().to_lowercase();
    let found: Vec<&Value> = catalog["modules"]
        .as_array()
        .into_iter()
        .flatten()
        .filter(|m| {
            ["id", "name", "description", "repository"]
                .iter()
                .any(|k| m[k].as_str().is_some_and(|s| s.to_lowercase().contains(&needle)))
        })
        .collect();
    let total = found.len();
    json!({"total": total, "items": found.into_iter().take(limit).collect::<Vec<_>>()})
}

fn entry<'a>(catalog: &'a Value, id: &str) -> Result<&'a Value, String> {
    if !modules::valid_id(id) {
        return Err("invalid module id".into());
    }
    catalog["modules"]
        .as_array()
        .and_then(|list| list.iter().find(|m| m["id"] == id))
        .ok_or_else(|| "module not found in the catalog".into())
}

/// The catalog entry as a download; a module without URL, size or digest is refused.
pub fn asset(catalog: &Value, id: &str) -> Result<download::Asset, String> {
    let asset = &entry(catalog, id)?["asset"];
    let url = asset["url"].as_str().filter(|u| u.starts_with("https://github.com/"));
    let size = asset["size"].as_u64().filter(|s| (1..=MAX_ZIP).contains(s));
    let sha256 = asset["sha256"].as_str().filter(|s| s.len() == 64);
    match (url, size, sha256) {
        (Some(url), Some(size), Some(sha256)) => Ok(download::Asset {
            url: url.into(),
            name: format!("{id}.zip"),
            size,
            sha256: Some(sha256.to_lowercase()),
        }),
        _ => Err("catalog entry is incomplete".into()),
    }
}

/// Lists what the ZIP would change. Nothing is extracted or executed.
pub fn inspect(path: &Path, id: &str) -> Result<Value, String> {
    let bad = |_| "not a readable ZIP".to_string();
    let file = File::open(path).map_err(|_| "ZIP is missing, run module-prepare first")?;
    let mut zip = zip::ZipArchive::new(file).map_err(bad)?;
    if zip.len() > MAX_ENTRIES {
        return Err("ZIP has too many entries".into());
    }
    let (mut scripts, mut system, mut abis) = (Vec::new(), Vec::new(), Vec::new());
    let (mut sepolicy, mut early_boot, mut zygisk) = (false, false, false);
    let mut prop = String::new();
    for index in 0..zip.len() {
        let mut item = zip.by_index(index).map_err(bad)?;
        let name = item.name().to_string();
        if name.starts_with('/') || name.contains('\\') || name.split('/').any(|p| p == "..") {
            return Err("ZIP contains unsafe paths".into());
        }
        if item.is_dir() {
            continue;
        }
        if name == "module.prop" {
            (&mut item).take(64 * 1024).read_to_string(&mut prop).map_err(|_| "cannot read module.prop")?;
        }
        if SCRIPTS.contains(&name.as_str()) {
            scripts.push(name.clone());
        }
        if name.starts_with("system/") {
            system.push(name.clone());
        }
        sepolicy |= name.ends_with("sepolicy.rule");
        early_boot |= name.starts_with("initrc/") || name.starts_with("preinit/");
        if let Some(lib) = name.strip_prefix("zygisk/") {
            zygisk = true;
            abis.extend(lib.strip_suffix(".so").map(str::to_string));
        }
    }
    let declared = prop.lines().filter_map(|l| l.split_once('=')).find(|(k, _)| k.trim() == "id");
    if declared.map(|(_, v)| v.trim()) != Some(id) {
        return Err("module.prop id does not match the catalog".into());
    }
    if zygisk && !abis.iter().any(|a| a == "arm64-v8a") {
        return Err("module has no arm64 Zygisk library".into());
    }
    let system_count = system.len();
    system.truncate(100);
    Ok(json!({
        "installScripts": scripts,
        "systemFileCount": system_count,
        "systemFiles": system,
        "sepolicyChanges": sepolicy,
        "earlyBootInjection": early_boot,
        "usesZygisk": zygisk,
    }))
}

/// Root-only cache, so another app cannot swap the ZIP between review and install.
pub fn cache(data: &Path) -> PathBuf {
    data.join("module-cache")
}

pub fn install(data: &Path, id: &str, confirmed: &str, ksud: &Path) -> Result<Value, String> {
    let wanted = asset(&load(data)?, id)?;
    let sha256 = wanted.sha256.unwrap_or_default();
    if confirmed != sha256 {
        return Err("confirmation does not match the reviewed ZIP, review it again".into());
    }
    let path = cache(data).join(&wanted.name);
    if download::sha256_file(&path).ok() != Some(sha256) {
        return Err("cached ZIP is missing or changed, review it again".into());
    }
    inspect(&path, id)?;
    let out = Command::new(ksud)
        .args(["module", "install"])
        .arg(&path)
        .output()
        .map_err(|e| format!("cannot run ksud: {e}"))?;
    let text = format!("{}{}", String::from_utf8_lossy(&out.stdout), String::from_utf8_lossy(&out.stderr));
    let lines: Vec<&str> = text.lines().collect();
    let tail = lines[lines.len().saturating_sub(40)..].join("\n");
    if !out.status.success() {
        return Err(format!("ksud refused the module:\n{tail}"));
    }
    let _ = fs::remove_file(&path);
    Ok(json!({"id": id, "installed": true, "requiresReboot": true, "output": tail}))
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::Write;

    fn zip_at(path: &Path, files: &[(&str, &str)]) {
        let mut zip = zip::ZipWriter::new(File::create(path).unwrap());
        for (name, text) in files {
            zip.start_file(*name, zip::write::SimpleFileOptions::default()).unwrap();
            zip.write_all(text.as_bytes()).unwrap();
        }
        zip.finish().unwrap();
    }

    /// Written by the indexer's digest() for the same content.
    #[test]
    fn matches_the_indexer_digest() {
        let sample = include_str!("../testdata/modules.json");
        assert!(parse(sample.as_bytes()).is_ok());
        assert!(parse(sample.replace("demo", "dem0").as_bytes()).is_err());
    }

    #[test]
    fn inspects_and_rejects() {
        let dir = crate::tests::temp("store-zip");
        let path = dir.join("a.zip");
        zip_at(&path, &[("module.prop", "id=a\n"), ("service.sh", ""), ("system/etc/x", "")]);
        let found = inspect(&path, "a").unwrap();
        assert_eq!(found["installScripts"][0], "service.sh");
        assert_eq!(found["systemFileCount"], 1);
        assert!(inspect(&path, "b").unwrap_err().contains("does not match"));
        zip_at(&path, &[("module.prop", "id=a\n"), ("../x", "")]);
        assert!(inspect(&path, "a").is_err());
        fs::remove_dir_all(&dir).unwrap();
    }

    #[test]
    fn installs_only_the_confirmed_zip() {
        let dir = crate::tests::temp("store-install");
        fs::create_dir_all(cache(&dir)).unwrap();
        let path = cache(&dir).join("a.zip");
        zip_at(&path, &[("module.prop", "id=a\n")]);
        let sha = download::sha256_file(&path).unwrap();
        let modules = json!([{"id": "a", "asset": {"url": "https://github.com/o/a.zip",
            "size": fs::metadata(&path).unwrap().len(), "sha256": sha}}]);
        let digest = hex(&Sha256::digest(json!({"modules": modules}).to_string().as_bytes()));
        let catalog = json!({"schemaVersion": 1, "modules": modules, "manifest": {"sha256": digest}});
        store(&dir, catalog.to_string().as_bytes()).unwrap();
        assert!(install(&dir, "a", "0", Path::new("true")).is_err());
        assert!(install(&dir, "a", &sha, Path::new("false")).is_err());
        assert_eq!(install(&dir, "a", &sha, Path::new("true")).unwrap()["installed"], true);
        assert!(install(&dir, "a", &sha, Path::new("true")).is_err());
        fs::remove_dir_all(&dir).unwrap();
    }
}
