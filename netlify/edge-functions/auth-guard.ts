import { getUser } from '@netlify/identity'
import type { Config, Context } from '@netlify/edge-functions'
import { isAllowedEmail } from '../allowed-domain.ts'

// Só entrega as páginas protegidas para usuários autenticados com e-mail @seidor.com.
export default async (req: Request, context: Context) => {
  const user = await getUser()
  if (user && isAllowedEmail(user.email)) return context.next()

  const url = new URL(req.url)
  const login = new URL('/login', url)
  if (user) login.searchParams.set('erro', 'dominio')
  return Response.redirect(login, 302)
}

export const config: Config = {
  path: '/*',
  excludedPath: ['/login', '/login.html', '/.netlify/*'],
}
