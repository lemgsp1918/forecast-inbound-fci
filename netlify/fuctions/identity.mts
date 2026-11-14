import type { UserLoginEvent, UserSignupEvent, UserValidateEvent } from '@netlify/functions'
import { isAllowedEmail } from '../allowed-domain.ts'

// Bloqueia cadastro e login de qualquer e-mail fora do domínio @seidor.com.
export default {
  userValidate(event: UserValidateEvent) {
    if (!isAllowedEmail(event.user.email)) return event.deny()
  },
  userSignup(event: UserSignupEvent) {
    if (!isAllowedEmail(event.user.email)) return event.deny()
  },
  userLogin(event: UserLoginEvent) {
    if (!isAllowedEmail(event.user.email)) return event.deny()
  },
}
