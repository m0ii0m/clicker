export const COMBO_CONFIG = {
  MAX_MULTIPLIER: 5.0,
  INCREMENT_STEP: 1.0,
  PROGRESS_ON_CLICK: 10, // 10% per click -> 10 clicks for a 0.5 step
  DECAY_RATE: 4.0,       // Percentage lost every 100ms (decay speed)
  DECAY_INTERVAL: 100    // Interval in ms
}

export const SAVE_CONFIG = {
  AUTOSAVE_INTERVAL: 10000, // Periodic save (ms)
  CLICK_SAVE_DELAY: 2000,   // Delayed save after the last click (ms)
  LOAD_RETRY_DELAY: 5000    // Retry if the first load fails (ms)
}

export const OFFLINE_CONFIG = {
  MAX_SECONDS: 8 * 3600,   // Offline production capped at 8h
  EFFICIENCY: 1.0,         // Share of production kept offline (1.0 = 100%)
  NOTIFY_MIN_SECONDS: 60   // No message for a shorter absence
}

export const VISUAL_CONFIG = {
  MAX_SPRITES_PER_ZONE: 25 // 5 grid rows (5 columns)
}
