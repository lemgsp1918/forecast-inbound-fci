export const ALLOWED_DOMAIN = 'seidor.com'

export const isAllowedEmail = (email?: string | null) =>
  typeof email === 'string' && email.trim().toLowerCase().endsWith(`@${ALLOWED_DOMAIN}`)
