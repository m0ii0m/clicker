import { ref, computed, onMounted, onUnmounted } from 'vue'
import { useApi } from './useApi'
import { UPGRADES, getUpgradeCost } from '../config/upgrades'
import { BONUSES } from '../config/bonuses'
import { COMBO_CONFIG, SAVE_CONFIG, OFFLINE_CONFIG } from '../config/gameConfig'

export function useGameState() {
  const { fetchState, saveState, resetState } = useApi()

  // Reactive state
  const population = ref(0)
  const upgradeCounts = ref({})
  const acquiredBonuses = ref([])

  // Nothing is saved until the server state is loaded
  // (otherwise an empty state could overwrite the existing save)
  const isLoaded = ref(false)
  let loadRetryTimer = null

  // Gains earned while the player was away ({ seconds, amount } or null)
  const offlineGain = ref(null)

  // Save queue: each request starts after the previous one,
  // so an older state can't overwrite a newer one
  let saveQueue = Promise.resolve()
  let clickSaveTimer = null

  // Combo system
  const comboMultiplier = ref(1.0)
  const comboProgress = ref(0)

  // Combo settings computed from the bonuses
  const maxMultiplier = computed(() => {
    let add = 0
    BONUSES.filter(b => b.type === 'combo_max' && acquiredBonuses.value.includes(b.id)).forEach(b => add += b.value)
    return COMBO_CONFIG.MAX_MULTIPLIER + add
  })
  
  const progressOnClick = computed(() => {
    let mult = 1
    BONUSES.filter(b => b.type === 'combo_growth' && acquiredBonuses.value.includes(b.id)).forEach(b => mult *= b.value)
    return COMBO_CONFIG.PROGRESS_ON_CLICK * mult
  })
  
  const decayRate = computed(() => {
    let mult = 1
    BONUSES.filter(b => b.type === 'combo_decay' && acquiredBonuses.value.includes(b.id)).forEach(b => mult *= b.value)
    return COMBO_CONFIG.DECAY_RATE * mult
  })

  const clickMultiplierBonuses = computed(() => {
    let mult = 1
    BONUSES.filter(b => b.type === 'click_multiplier' && acquiredBonuses.value.includes(b.id)).forEach(b => mult *= b.value)
    return mult
  })

  // Base click power from the upgrades
  const baseClickPower = computed(() => {
    let power = 1
    UPGRADES.filter(u => u.type === 'click').forEach(u => {
      const count = upgradeCounts.value[u.id] || 0
      power += count * u.clickBonus
    })
    return power * clickMultiplierBonuses.value
  })

  // Total click power (base * combo multiplier)
  const clickPower = computed(() => {
    return Math.floor(baseClickPower.value * comboMultiplier.value)
  })

  // Population produced per second (fully reactive)
  const growthRate = computed(() => {
    let rate = 0
    UPGRADES.filter(u => u.type === 'passive').forEach(u => {
      const count = upgradeCounts.value[u.id] || 0
      let mult = 1
      // Zone-specific multipliers from the bonuses
      BONUSES.filter(b => b.type === 'zone_multiplier' && b.target === u.id && acquiredBonuses.value.includes(b.id))
             .forEach(b => mult *= b.value)
      
      rate += count * (u.rateBonus || 0) * mult
    })
    return rate
  })

  // City rank
  const cityRank = computed(() => {
    if (population.value < 50) return 'Campement'
    if (population.value < 500) return 'Village'
    if (population.value < 2000) return 'Bourgade'
    if (population.value < 10000) return 'Ville'
    return 'Métropole'
  })

  // Upgrades list with their current cost
  const upgradesList = computed(() => {
    return UPGRADES.map(upgrade => ({
      ...upgrade,
      count: upgradeCounts.value[upgrade.id] || 0,
      currentCost: getUpgradeCost(upgrade, upgradeCounts.value[upgrade.id] || 0),
      canAfford: population.value >= getUpgradeCost(upgrade, upgradeCounts.value[upgrade.id] || 0)
    }))
  })

  // --- Actions ---

  const buildHouse = () => {
    population.value += clickPower.value

    // Handle the combo increase
    comboProgress.value += progressOnClick.value
    if (comboProgress.value >= 100) {
      if (comboMultiplier.value < maxMultiplier.value) {
        comboMultiplier.value += COMBO_CONFIG.INCREMENT_STEP
        comboProgress.value -= 100 // Keep the remainder
      } else {
        comboProgress.value = 100 // Cap at max
      }
    }

    scheduleSave()
  }

  const buyUpgrade = (upgradeId) => {
    const upgrade = UPGRADES.find(u => u.id === upgradeId)
    if (!upgrade) return

    const count = upgradeCounts.value[upgradeId] || 0
    const cost = getUpgradeCost(upgrade, count)

    if (population.value >= cost) {
      population.value -= cost
      upgradeCounts.value[upgradeId] = count + 1
      saveGame()
    }
  }

  const buyBonus = (bonusId) => {
    const bonus = BONUSES.find(b => b.id === bonusId)
    if (!bonus || acquiredBonuses.value.includes(bonusId)) return

    if (population.value >= bonus.cost) {
      population.value -= bonus.cost
      acquiredBonuses.value.push(bonusId)
      saveGame()
    }
  }

  const resetGame = async () => {
    if (!confirm('ATTENTION : Cela va effacer définitivement votre ville. Continuer ?')) return
    try {
      // The reset also goes through the queue so that a pending save
      // doesn't recreate the old game right after
      clearTimeout(clickSaveTimer)
      const reset = saveQueue.then(resetState)
      saveQueue = reset.catch(() => {})
      await reset
      population.value = 0
      comboMultiplier.value = 1.0
      comboProgress.value = 0
      upgradeCounts.value = {}
      acquiredBonuses.value = []
    } catch (e) {
      console.error('Erreur Reset', e)
    }
  }

  // --- Persistence ---

  // The state is read when the request is sent, so it is always the latest
  const buildSnapshot = () => ({
    trombones: population.value,
    upgrades: upgradeCounts.value,
    bonuses: acquiredBonuses.value
  })

  const saveGame = () => {
    if (!isLoaded.value) return saveQueue
    clearTimeout(clickSaveTimer)
    saveQueue = saveQueue.then(async () => {
      try {
        await saveState(buildSnapshot())
      } catch (e) {
        console.error('Erreur Save', e)
      }
    })
    return saveQueue
  }

  // Clicks are frequent: save shortly after the last one
  const scheduleSave = () => {
    if (!isLoaded.value) return
    clearTimeout(clickSaveTimer)
    clickSaveTimer = setTimeout(saveGame, SAVE_CONFIG.CLICK_SAVE_DELAY)
  }

  // Sent directly (outside the queue) when the page is hidden or closed:
  // it may be gone before a pending save completes
  const flushSave = () => {
    if (!isLoaded.value) return
    clearTimeout(clickSaveTimer)
    saveState(buildSnapshot(), { keepalive: true })
      .catch(e => console.error('Erreur Save', e))
  }

  const loadGame = async () => {
    try {
      const data = await fetchState()
      if (data) {
        population.value = data.trombones || 0
        upgradeCounts.value = data.upgrades || {}
        acquiredBonuses.value = data.bonuses || []
        applyOfflineGain(data.offline_seconds || 0)
      }
      isLoaded.value = true
      console.log('Jeu rechargé depuis le serveur !')
    } catch (e) {
      console.error('Erreur Load', e)
      // First load failed: retry later
      if (!isLoaded.value) {
        clearTimeout(loadRetryTimer)
        loadRetryTimer = setTimeout(loadGame, SAVE_CONFIG.LOAD_RETRY_DELAY)
      }
    }
  }

  // Production while away, computed from the last server save
  const applyOfflineGain = (offlineSeconds) => {
    const seconds = Math.min(offlineSeconds, OFFLINE_CONFIG.MAX_SECONDS)
    const amount = growthRate.value * seconds * OFFLINE_CONFIG.EFFICIENCY
    if (amount <= 0) return

    population.value += amount
    if (seconds >= OFFLINE_CONFIG.NOTIFY_MIN_SECONDS) {
      offlineGain.value = { seconds, amount: Math.floor(amount) }
    }
  }

  const onVisibilityChange = () => {
    if (document.visibilityState === 'hidden') flushSave()
  }

  // --- Lifecycle ---

  onMounted(() => {
    loadGame()

    // Production tick based on the real elapsed time: browsers
    // throttle timers in background tabs
    let lastTick = Date.now()
    setInterval(() => {
      const now = Date.now()
      const elapsed = Math.min((now - lastTick) / 1000, OFFLINE_CONFIG.MAX_SECONDS)
      lastTick = now
      if (growthRate.value > 0) {
        population.value += growthRate.value * elapsed
      }
    }, 1000)

    // Combo tick (decay)
    setInterval(() => {
      if (comboProgress.value > 0 || comboMultiplier.value > 1.0) {
        // Steady combo drain when the player clicks little or not at all
        comboProgress.value -= decayRate.value

        if (comboProgress.value <= 0) {
          if (comboMultiplier.value > 1.0) {
            comboMultiplier.value -= COMBO_CONFIG.INCREMENT_STEP
            // Can drop several levels in a row
            comboProgress.value += 100
          } else {
            comboProgress.value = 0
          }
        }
      }
    }, COMBO_CONFIG.DECAY_INTERVAL)

    // Periodic autosave
    setInterval(saveGame, SAVE_CONFIG.AUTOSAVE_INTERVAL)

    // Save when the tab is hidden (tab switch, close, mobile sleep)
    document.addEventListener('visibilitychange', onVisibilityChange)
  })

  onUnmounted(() => {
    document.removeEventListener('visibilitychange', onVisibilityChange)
  })

  return {
    population,
    growthRate,
    clickPower,
    comboMultiplier,
    comboProgress,
    maxMultiplier,
    cityRank,
    upgradesList,
    upgradeCounts,
    acquiredBonuses,
    offlineGain,
    buildHouse,
    buyUpgrade,
    buyBonus,
    resetGame,
    loadGame,
    saveGame
  }
}
