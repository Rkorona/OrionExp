mod diagnostics;

use std::process::ExitCode;

const USAGE: &str = "usage: orionctl <diagnostics|version>";

fn main() -> ExitCode {
    let args: Vec<String> = std::env::args().skip(1).collect();
    match args.iter().map(String::as_str).collect::<Vec<_>>()[..] {
        ["diagnostics"] => {
            println!("{:#}", diagnostics::collect());
            ExitCode::SUCCESS
        }
        ["version"] => {
            println!("{}", env!("CARGO_PKG_VERSION"));
            ExitCode::SUCCESS
        }
        _ => {
            eprintln!("{USAGE}");
            ExitCode::from(2)
        }
    }
}
