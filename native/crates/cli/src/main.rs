mod catalog;
mod diagnostics;
mod download;
mod modules;
mod store;

use serde_json::{json, Value};
use std::{
    env,
    fs::{self, OpenOptions},
    io::{Read, Write},
    path::PathBuf,
    process::ExitCode,
    time::{Duration, SystemTime, UNIX_EPOCH},
};

const USAGE: &str = "usage: orionctl <diagnostics|version|status|sync|search [--hex] QUERY|download APP_ID ASSET_ID|modules|module-<sync|search --hex QUERY|prepare ID|install ID SHA256>|module-<disable|enable|remove|rollback> ID|logs|clean>";
const LOG_LIMIT: u64 = 64 * 1024;

/// The environment overrides exist for testing without root.
fn dir(var: &str, default: &str) -> PathBuf {
    env::var_os(var).map_or_else(|| default.into(), PathBuf::from)
}

fn agent() -> ureq::Agent {
    ureq::AgentBuilder::new()
        .https_only(true)
        .timeout_connect(Duration::from_secs(20))
        .timeout_read(Duration::from_secs(60))
        .user_agent(concat!("orionctl/", env!("CARGO_PKG_VERSION")))
        .build()
}

fn network_error(error: ureq::Error) -> String {
    match error {
        ureq::Error::Status(code, _) => format!("server returned HTTP {code}"),
        ureq::Error::Transport(t) => format!("network error: {}", t.kind()),
    }
}

fn sync(data: &PathBuf) -> Result<Value, String> {
    let response = agent().get(catalog::URL).call().map_err(network_error)?;
    let mut bytes = Vec::new();
    response
        .into_reader()
        .take(catalog::MAX_BYTES + 1)
        .read_to_end(&mut bytes)
        .map_err(|e| format!("network error: {e}"))?;
    if bytes.len() as u64 > catalog::MAX_BYTES {
        return Err("catalog is too large".into());
    }
    catalog::store(data, &bytes)
}

fn module_sync(data: &PathBuf) -> Result<Value, String> {
    let response = agent().get(store::URL).call().map_err(network_error)?;
    let mut bytes = Vec::new();
    response
        .into_reader()
        .take(catalog::MAX_BYTES + 1)
        .read_to_end(&mut bytes)
        .map_err(|e| format!("network error: {e}"))?;
    if bytes.len() as u64 > catalog::MAX_BYTES {
        return Err("module catalog is too large".into());
    }
    store::store(data, &bytes)
}

fn module_prepare(data: &PathBuf, id: &str) -> Result<Value, String> {
    let asset = store::asset(&store::load(data)?, id)?;
    let saved = download::save(&store::cache(data), &asset, |offset| {
        let mut request = agent().get(&asset.url);
        if offset > 0 {
            request = request.set("Range", &format!("bytes={offset}-"));
        }
        let response = request.call().map_err(network_error)?;
        let resumed = response.status() == 206;
        Ok((response.into_reader(), resumed))
    })?;
    let inspection = store::inspect(&store::cache(data).join(&asset.name), id)?;
    Ok(json!({"id": id, "sha256": saved["sha256"], "size": saved["size"], "inspection": inspection}))
}

fn download(data: &PathBuf, app_id: &str, asset_id: &str) -> Result<Value, String> {
    let asset = download::find(&catalog::load(data)?, app_id, asset_id)?;
    let dir = dir("ORIONCTL_DOWNLOADS", "/sdcard/Download/OrionExpansion");
    download::save(&dir, &asset, |offset| {
        let mut request = agent().get(&asset.url);
        if offset > 0 {
            request = request.set("Range", &format!("bytes={offset}-"));
        }
        let response = request.call().map_err(network_error)?;
        let resumed = response.status() == 206;
        Ok((response.into_reader(), resumed))
    })
}

/// The WebUI sends the query as hex so user text never reaches the shell.
fn unhex(text: &str) -> Result<String, String> {
    let bytes: Option<Vec<u8>> = (text.len() % 2 == 0 && text.is_ascii())
        .then(|| (0..text.len()).step_by(2).map(|i| u8::from_str_radix(&text[i..i + 2], 16).ok()).collect())
        .flatten();
    bytes.and_then(|b| String::from_utf8(b).ok()).ok_or_else(|| "invalid query encoding".into())
}

/// Records what ran and how it ended. Search text is never logged.
fn log(data: &PathBuf, line: &str) {
    let path = data.join("orionctl.log");
    if fs::metadata(&path).is_ok_and(|m| m.len() > LOG_LIMIT) {
        let _ = fs::rename(&path, data.join("orionctl.log.1"));
    }
    let now = SystemTime::now().duration_since(UNIX_EPOCH).map_or(0, |d| d.as_secs());
    if let Ok(mut file) = OpenOptions::new().create(true).append(true).open(path) {
        let _ = writeln!(file, "{now} {line}");
    }
}

fn run(args: &[&str]) -> Option<Result<Value, String>> {
    let data = dir("ORIONCTL_DATA", "/data/adb/orion_expansion");
    let modules_dir = dir("ORIONCTL_MODULES", "/data/adb/modules");
    if let Err(error) = fs::create_dir_all(&data) {
        return Some(Err(format!("cannot open data directory: {}", error.kind())));
    }
    let result = match args {
        ["status"] => Ok(match catalog::load(&data) {
            Ok(c) => json!({"catalog": catalog::summary(&c)}),
            Err(reason) => json!({"catalog": null, "reason": reason}),
        }),
        ["sync"] => sync(&data),
        ["search", query] => catalog::load(&data).map(|c| catalog::search(&c, query, 30)),
        ["search", "--hex", query] => {
            unhex(query).and_then(|q| Ok(catalog::search(&catalog::load(&data)?, &q, 30)))
        }
        ["download", app_id, asset_id] => download(&data, app_id, asset_id),
        ["modules"] => Ok(modules::list(&modules_dir)),
        ["module-sync"] => module_sync(&data),
        ["module-search", "--hex", query] => {
            unhex(query).and_then(|q| Ok(store::search(&store::load(&data)?, &q, 30)))
        }
        ["module-prepare", id] => module_prepare(&data, id),
        ["module-install", id, sha256] => {
            store::install(&data, id, sha256, &dir("ORIONCTL_KSUD", "/data/adb/ksud"))
        }
        ["module-disable", id] => modules::set_state(&modules_dir, id, "disable"),
        ["module-enable", id] => modules::set_state(&modules_dir, id, "enable"),
        ["module-remove", id] => modules::set_state(&modules_dir, id, "remove"),
        ["module-rollback", id] => modules::set_state(&modules_dir, id, "rollback"),
        ["logs"] => Ok(json!({
            "lines": fs::read_to_string(data.join("orionctl.log")).unwrap_or_default()
                .lines().rev().take(100).collect::<Vec<_>>(),
        })),
        ["clean"] => {
            for name in ["catalog.json", "catalog.json.part", "modules.json", "modules.json.part", "orionctl.log", "orionctl.log.1"] {
                let _ = fs::remove_file(data.join(name));
            }
            let _ = fs::remove_dir_all(store::cache(&data));
            return Some(Ok(json!({"cleaned": true})));
        }
        _ => return None,
    };
    if matches!(
        args[0],
        "sync" | "download" | "module-sync" | "module-prepare" | "module-install" | "module-disable" | "module-enable" | "module-remove" | "module-rollback"
    ) {
        let outcome = result.as_ref().err().map_or("ok", String::as_str);
        log(&data, &format!("{} {outcome}", args.join(" ")));
    }
    Some(result)
}

fn main() -> ExitCode {
    let args: Vec<String> = env::args().skip(1).collect();
    let args: Vec<&str> = args.iter().map(String::as_str).collect();
    let result = match args[..] {
        ["diagnostics"] => Some(Ok(diagnostics::collect())),
        ["version"] => {
            println!("{}", env!("CARGO_PKG_VERSION"));
            return ExitCode::SUCCESS;
        }
        _ => run(&args),
    };
    match result {
        Some(Ok(value)) => {
            println!("{value:#}");
            ExitCode::SUCCESS
        }
        Some(Err(error)) => {
            println!("{}", json!({"error": error}));
            ExitCode::FAILURE
        }
        None => {
            eprintln!("{USAGE}");
            ExitCode::from(2)
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    pub fn temp(name: &str) -> PathBuf {
        let dir = env::temp_dir().join(format!("orionctl-{name}-{}", std::process::id()));
        fs::create_dir_all(&dir).unwrap();
        dir
    }

    #[test]
    fn decodes_hex_queries_only() {
        assert_eq!(unhex("e697a5").unwrap(), "日");
        for bad in ["a", "zz", "ff", "日本"] {
            assert!(unhex(bad).is_err());
        }
    }
}
