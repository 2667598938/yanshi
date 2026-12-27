import { http } from '../../../platform/http/client'

// 多标签页共享 refresh Cookie，按顺序轮换，避免同时续期互相作废。
function sessionCookieRequest(request) {
  const locks = globalThis.navigator?.locks
  return locks?.request ? locks.request('yanshi:auth-cookie', request) : request()
}

export const authApi = {
  bindPhoneCode: (phone) => http.post('/users/me/phone/send-code', { phone }),
  bindPhone: (phone, code) => http.put('/users/me/phone', { phone, code }),
  sendCode: (email, scene = 'register') =>
    http.post('/auth/email-code', { email, scene }, { auth: false }),
  emailLogin: (body) =>
    sessionCookieRequest(() => http.post('/auth/email-login', body, { auth: false })),
  oauthAuthorize: (provider, accepted = false) =>
    http.get(`/auth/oauth/${provider}/authorize`, {
      auth: false,
      query: { accepted_terms: accepted },
    }),
  oauthExchange: (ticket) =>
    sessionCookieRequest(() => http.post('/auth/oauth/exchange', { ticket }, { auth: false })),
  confirmChannel: (body) => http.post('/auth/channel-register', body, { auth: false }),
  phoneSendCode: (phone) => http.post('/auth/phone/send-code', { phone }, { auth: false }),
  phoneVerify: (phone, code, accepted = false) =>
    sessionCookieRequest(() =>
      http.post(
        '/auth/phone/verify-code',
        { phone, code, accepted_terms: accepted },
        { auth: false },
      ),
    ),
  register: (body) =>
    sessionCookieRequest(() => http.post('/auth/register', body, { auth: false })),
  login: (email, password, remember = true) =>
    sessionCookieRequest(() =>
      http.post('/auth/login', { email, password, remember }, { auth: false }),
    ),
  refresh: () => sessionCookieRequest(() => http.post('/auth/refresh', {}, { auth: false })),
  logout: () => sessionCookieRequest(() => http.post('/auth/logout', {})),
  resetPassword: (body) => http.post('/auth/reset-password', body, { auth: false }),
  me: () => http.get('/auth/me'),
  updateMe: (body) => http.put('/users/me', body),
  changePassword: (old_password, new_password) =>
    http.put('/users/me/password', { old_password, new_password }),
}
