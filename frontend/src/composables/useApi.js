import { ref } from 'vue'

const API_BASE = '/api'

// Persistent user ID
const userId = ref(localStorage.getItem('pixel_city_user_id'))

// Random 128-bit ID. getRandomValues (unlike randomUUID) is still available
// without HTTPS, e.g. when the game is opened through a LAN IP
function generateUserId() {
  const bytes = crypto.getRandomValues(new Uint8Array(16))
  return 'user_' + Array.from(bytes, b => b.toString(16).padStart(2, '0')).join('')
}

if (!userId.value) {
  userId.value = generateUserId()
  localStorage.setItem('pixel_city_user_id', userId.value)
}

function getHeaders() {
  return {
    'Content-Type': 'application/json',
    'X-User-ID': userId.value
  }
}

export function useApi() {
  const fetchState = async () => {
    const response = await fetch(`${API_BASE}/state`, {
      method: 'GET',
      headers: getHeaders()
    })
    if (!response.ok) throw new Error('Erreur API')
    return response.json()
  }

  // keepalive: lets the request complete even if the page closes
  const saveState = async (state, { keepalive = false } = {}) => {
    const response = await fetch(`${API_BASE}/save`, {
      method: 'POST',
      headers: getHeaders(),
      body: JSON.stringify(state),
      keepalive
    })
    if (!response.ok) throw new Error('Erreur API')
  }

  const resetState = async () => {
    const response = await fetch(`${API_BASE}/reset`, {
      method: 'DELETE',
      headers: getHeaders()
    })
    if (!response.ok) throw new Error('Erreur API')
    return response.json()
  }

  const copyDebugId = () => {
    navigator.clipboard.writeText(userId.value)
    alert('ID copié : ' + userId.value)
  }

  return {
    userId,
    fetchState,
    saveState,
    resetState,
    copyDebugId
  }
}
