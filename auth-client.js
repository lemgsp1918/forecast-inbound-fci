// A biblioteca do Supabase vem do próprio repositório (vendor/supabase.js),
// carregada por <script> antes deste módulo. Não depende de CDN externo.
const SUPABASE_URL = 'https://acswsuffuemuylnqjbkj.supabase.co'
const SUPABASE_ANON_KEY = 'sb_publishable_q4y2OVWRipih5rpaAUEuPQ_D5HjWvbv'

if (!window.supabase?.createClient) {
  throw new Error('vendor/supabase.js não foi carregado.')
}

// A sessão fica só em sessionStorage: some ao fechar a aba ou o navegador, e quem
// voltar ao portal precisa entrar de novo. Recarregar a página mantém a sessão.
// Sessões antigas gravadas em localStorage (versão anterior) são apagadas aqui,
// para não pularem a tela de login.
try {
  Object.keys(localStorage)
    .filter((k) => /^sb-.+-auth-token(-code-verifier)?$/.test(k))
    .forEach((k) => localStorage.removeItem(k))
} catch {}

export const supabase = window.supabase.createClient(SUPABASE_URL, SUPABASE_ANON_KEY, {
  auth: {
    storage: window.sessionStorage,
    persistSession: true,
    autoRefreshToken: true,
    detectSessionInUrl: true,
  },
})

export async function login(email, password) {
  const { data, error } = await supabase.auth.signInWithPassword({ email, password })
  if (error) throw error
  return data.user
}

export async function signup(email, password, metadata = {}) {
  const { data, error } = await supabase.auth.signUp({
    email,
    password,
    options: {
      data: metadata,
      emailRedirectTo: location.href.split(/[?#]/)[0],
    },
  })
  if (error) throw error
  return data.user
}

export async function logout() {
  const { error } = await supabase.auth.signOut()
  if (error) throw error
}

export async function getUser() {
  const { data, error } = await supabase.auth.getUser()
  if (error) throw error
  return data.user
}

export async function refreshSession() {
  const { data, error } = await supabase.auth.refreshSession()
  if (error) throw error
  return data.session
}

export async function requestPasswordRecovery(email) {
  const { error } = await supabase.auth.resetPasswordForEmail(email, {
    redirectTo: location.href.split(/[?#]/)[0],
  })
  if (error) throw error
}

export async function updateUser(attributes) {
  const { data, error } = await supabase.auth.updateUser(attributes)
  if (error) throw error
  return data.user
}
