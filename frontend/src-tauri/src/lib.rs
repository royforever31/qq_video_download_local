use std::fs;
use std::path::PathBuf;
use std::sync::Mutex;

use tauri::Manager;
use tauri_plugin_shell::ShellExt;
use tauri_plugin_shell::process::{CommandChild, CommandEvent};

const DEFAULT_PORT: u16 = 9080;

struct SidecarChild(Mutex<Option<CommandChild>>);

fn config_path() -> Option<PathBuf> {
    let home = if cfg!(windows) {
        std::env::var("USERPROFILE").ok()
    } else {
        std::env::var("HOME").ok()
    }?;
    Some(PathBuf::from(home).join(".video_downloader").join("config.json"))
}

#[tauri::command]
fn get_api_port() -> u16 {
    let Some(path) = config_path() else {
        return DEFAULT_PORT;
    };
    let Ok(text) = fs::read_to_string(path) else {
        return DEFAULT_PORT;
    };
    let Ok(value) = serde_json::from_str::<serde_json::Value>(&text) else {
        return DEFAULT_PORT;
    };
    value
        .get("port")
        .and_then(|v| v.as_u64())
        .and_then(|v| u16::try_from(v).ok())
        .filter(|port| *port >= 1)
        .unwrap_or(DEFAULT_PORT)
}

#[tauri::command]
fn focus_main_window(window: tauri::WebviewWindow) {
    let _ = window.set_focus();
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_shell::init())
        .invoke_handler(tauri::generate_handler![get_api_port, focus_main_window])
        .setup(|app| {
            if cfg!(debug_assertions) {
                app.handle().plugin(
                    tauri_plugin_log::Builder::default()
                        .level(log::LevelFilter::Info)
                        .build(),
                )?;
            }

            let sidecar_command = app
                .shell()
                .sidecar("video-api-server")
                .expect("failed to create sidecar command")
                .env("TAURI_PID", std::process::id().to_string());
            let (mut rx, child) = sidecar_command.spawn().expect("Failed to spawn sidecar");
            app.manage(SidecarChild(Mutex::new(Some(child))));

            tauri::async_runtime::spawn(async move {
                while let Some(event) = rx.recv().await {
                    if let CommandEvent::Stdout(line) = event {
                        println!("Sidecar: {}", String::from_utf8_lossy(&line));
                    } else if let CommandEvent::Stderr(line) = event {
                        eprintln!("Sidecar error: {}", String::from_utf8_lossy(&line));
                    }
                }
            });

            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("error while building tauri application")
        .run(|app_handle, event| {
            if let tauri::RunEvent::Exit = event {
                let state = app_handle.state::<SidecarChild>();
                let child = state.0.lock().unwrap().take();
                if let Some(child) = child {
                    let _ = child.kill();
                }
            }
        });
}
