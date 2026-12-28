mod exit_log;
mod globe_link;
mod toolbox_link;
mod voice;

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
  let builder = tauri::Builder::default();
  #[cfg(target_os = "macos")]
  let builder = builder.menu(exit_log::menu);
  builder
    .plugin(tauri_plugin_global_shortcut::Builder::new().build())
    .manage(voice::tts::TtsState::default())
    .manage(voice::ListenerState::default())
    .invoke_handler(tauri::generate_handler![
      voice::tts::voice_speak,
      voice::tts::voice_stop_speaking,
      voice::tts::voice_list_tts_voices,
      voice::enroll::voice_enroll_wakeword,
      voice::enroll::voice_wakeword_status,
      voice::enroll::voice_clear_wakeword,
      voice::enroll::voice_enroll_stopword,
      voice::enroll::voice_stopword_status,
      voice::enroll::voice_clear_stopword,
      voice::enroll::voice_take_count,
      voice::tts::voice_play_take,
      voice::stt::voice_stt_model_status,
      voice::stt::voice_download_stt_model,
      voice::voice_set_enabled,
      voice::voice_is_enabled,
      voice::voice_listen_once,
      voice::voice_cancel_listen_once,
      voice::voice_set_wake_word_muted,
      toolbox_link::toolbox_open,
      globe_link::globe_navigate,
      globe_link::globe_show_view,
      globe_link::globe_window_failed,
    ])
    .on_page_load(globe_link::log_page_load)
    .manage(exit_log::ExitReason::default())
    .on_menu_event(exit_log::on_menu)
    .setup(|app| {
      // Logging is on in release builds too: the voice pipeline can only be
      // diagnosed from what it logs (wake-word scores, recording levels,
      // transcripts), and the installed /Applications copy is a release
      // build. Info-level, file only, at ~/Library/Logs/<bundle-id>/Rigel.log.
      app.handle().plugin(
        tauri_plugin_log::Builder::default()
          .level(log::LevelFilter::Info)
          .targets([
            tauri_plugin_log::Target::new(tauri_plugin_log::TargetKind::LogDir { file_name: None }),
            tauri_plugin_log::Target::new(tauri_plugin_log::TargetKind::Stdout),
          ])
          // Default cap is 40 KB, which the voice listener's status lines
          // fill in a few minutes — and the plugin then throws the whole
          // file away, taking enrollment/detection evidence with it.
          .max_file_size(20_000_000)
          .rotation_strategy(tauri_plugin_log::RotationStrategy::KeepSome(3))
          .build(),
      )?;
      Ok(())
    })
    .build(tauri::generate_context!())
    .expect("error while running tauri application")
    .run(exit_log::on_run_event);
}
