//! Says in Rigel.log why the app ended, and keeps Cmd+Q in the globe window from ending it.
//!
//! macOS quits an app cleanly and silently, so before this a stop looked like a crash with no trace. A log that ends
//! without an "exiting" line now means the process was killed or crashed.
//!
//! The globe window shares the app's menu, so Cmd+Q meant for the globe used to quit Rigel.

use std::sync::Mutex;
use tauri::{AppHandle, Emitter, Manager, RunEvent, Runtime, WindowEvent};

const GLOBE_WINDOW: &str = "gods-eye";
const ORB_WINDOW: &str = "globe-orb";
const QUIT: &str = "rigel-quit";

#[derive(Default)]
pub struct ExitReason(Mutex<Option<String>>);

impl ExitReason {
  /// The first reason is the cause; later ones only follow from it.
  fn set(&self, reason: &str) {
    self.0.lock().unwrap().get_or_insert_with(|| reason.to_string());
  }

  fn text(&self) -> String {
    self.0.lock().unwrap().clone().unwrap_or_else(|| {
      "asked to quit from outside its own menu (another program, the Dock, or logging out)".into()
    })
  }
}

/// The standard menu, with Quit replaced by one that Rigel handles itself.
#[cfg(target_os = "macos")]
pub fn menu<R: Runtime>(app: &AppHandle<R>) -> tauri::Result<tauri::menu::Menu<R>> {
  use tauri::menu::{Menu, MenuItem};
  let menu = Menu::default(app)?;
  if let Some(first) = menu.items()?.first().and_then(|item| item.as_submenu().cloned()) {
    if let Some(last) = first.items()?.len().checked_sub(1) {
      first.remove_at(last)?;
    }
    first.append(&MenuItem::with_id(app, QUIT, "Quit Rigel", true, Some("Cmd+Q"))?)?;
  }
  Ok(menu)
}

pub fn on_menu<R: Runtime>(app: &AppHandle<R>, event: tauri::menu::MenuEvent) {
  if event.id().as_ref() != QUIT {
    return;
  }
  if let Some(globe) = app.get_webview_window(GLOBE_WINDOW) {
    if globe.is_focused().unwrap_or(false) {
      log::info!("Quit chosen with the globe window in front: closing only the globe");
      if let Err(e) = globe.close() {
        log::error!("couldn't close the globe window: {e}");
      }
      return;
    }
  }
  app.state::<ExitReason>().set("Quit chosen in Rigel's menu, or Cmd+Q");
  app.exit(0);
}

pub fn on_run_event<R: Runtime>(app: &AppHandle<R>, event: RunEvent) {
  match event {
    RunEvent::Ready => log::info!("Rigel started, pid {}", std::process::id()),
    RunEvent::WindowEvent { label, event: WindowEvent::CloseRequested { .. }, .. } => {
      log::info!("window \"{label}\" was asked to close");
    }
    RunEvent::WindowEvent { label, event: WindowEvent::Destroyed, .. } => {
      log::info!("window \"{label}\" closed");
      // Its orb is a separate window that would stay open, unseen, and keep Rigel running.
      if label == GLOBE_WINDOW {
        if let Some(orb) = app.get_webview_window(ORB_WINDOW) {
          let _ = orb.destroy();
        }
        let _ = app.emit("rigel://globe-front", false);
      }
    }
    RunEvent::ExitRequested { code, .. } => {
      let reason = code.map_or("its last window closed".into(), |code| format!("the app asked to exit, code {code}"));
      app.state::<ExitReason>().set(&reason);
    }
    RunEvent::Exit => {
      log::info!("Rigel exiting: {}", app.state::<ExitReason>().text());
      log::logger().flush();
    }
    _ => {}
  }
}

#[cfg(test)]
mod tests {
  use super::ExitReason;

  #[test]
  fn the_first_reason_is_kept() {
    let reason = ExitReason::default();
    assert!(reason.text().contains("outside its own menu"));
    reason.set("Quit chosen");
    reason.set("the app asked to exit, code 0");
    assert_eq!(reason.text(), "Quit chosen");
  }
}
